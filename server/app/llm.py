"""OpenAI 兼容 LLM 适配层。

MOCK_AI=true 时所有函数直接返回预设结果,保证离线可演示;
MOCK_AI=false 时按 OpenAI Chat Completions 协议真实调用:
- 对 429/5xx/非超时连接错误做一次退避重试(超时不重试,将完整预算交给单次请求);
- 响应结构不符合约定时抛 LLMError,由上层降级或全局处理器兜底;
- AsyncClient 进程内复用,lifespan 关闭时释放(main.py 调 aclose_client)。
"""

import asyncio
import base64
import contextlib
import contextvars
import io
import json
import math
import os
import re
import ssl
import time
import urllib.request
from collections.abc import AsyncIterator
from contextlib import contextmanager
from dataclasses import dataclass

import httpx
from PIL import Image

from app.config import settings
from app.runtime_config import is_direct_host_url

_TIMEOUT_SECONDS = 45.0
_VISION_TIMEOUT_SECONDS = 60.0
_DEFAULT_PROBE_TIMEOUT_SECONDS = 20.0
_PROBE_TIMEOUT_SECONDS = _DEFAULT_PROBE_TIMEOUT_SECONDS
_PROBE_MAX_TOKENS = 512
_RETRY_BACKOFF_SECONDS = 0.5
_MIN_CALL_TIMEOUT_SECONDS = 0.2
_RETRYABLE_STATUS = {429, 500, 502, 503, 504}
_PROXY_FALLBACK_STATUS = {502, 503, 504}
_PROBE_IMAGE_DATA_URL: str | None = None
_PROXY_ENV_KEYS = ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy")
# 记录拒绝 response_format={"type": "json_object"} (HTTP 400/422) 的 (normalized_url, model) 对
_JSON_OBJECT_UNSUPPORTED: set[tuple[str, str]] = set()


def clear_capability_cache() -> None:
    """清空模型能力探测缓存(如不支持 response_format=json_object 的记录)。"""
    _JSON_OBJECT_UNSUPPORTED.clear()


def _default_llm_timeout() -> float:
    raw = getattr(settings, "llm_timeout_seconds", _TIMEOUT_SECONDS)
    try:
        val = float(raw)
    except (TypeError, ValueError):
        return _TIMEOUT_SECONDS
    if not math.isfinite(val):
        return _TIMEOUT_SECONDS
    return max(10.0, min(120.0, val))


class LLMError(RuntimeError):
    """LLM 服务不可用或响应不符合 OpenAI 兼容约定。"""


class LLMTimeoutError(LLMError):
    """LLM 请求超时或耗尽总时间预算。"""


@dataclass(frozen=True)
class _RequestBudget:
    deadline: float
    attempt_timeout: float | None = None


_BUDGET_VAR: contextvars.ContextVar[_RequestBudget | None] = contextvars.ContextVar(
    "llm_request_budget",
    default=None,
)


@contextmanager
def timeout_budget(total_seconds: float, *, attempt_seconds: float | None = None):
    """为当前上下文设定 LLM 总耗时预算与单次请求上限,防止重试叠加导致超时倒挂。

    若外层已存在更早的 deadline,取两者更早者,避免内层意外放宽外层预算。
    """
    new_deadline = time.monotonic() + max(0.0, float(total_seconds))
    parent = _BUDGET_VAR.get()
    if parent is not None:
        deadline = min(parent.deadline, new_deadline)
        if attempt_seconds is None:
            eff_attempt = parent.attempt_timeout
        elif parent.attempt_timeout is None:
            eff_attempt = attempt_seconds
        else:
            eff_attempt = min(parent.attempt_timeout, attempt_seconds)
    else:
        deadline = new_deadline
        eff_attempt = attempt_seconds
    token = _BUDGET_VAR.set(_RequestBudget(deadline=deadline, attempt_timeout=eff_attempt))
    try:
        yield
    finally:
        _BUDGET_VAR.reset(token)


def remaining_budget() -> float | None:
    """返回当前上下文剩余预算秒数;未设置预算时返回 None。"""
    budget = _BUDGET_VAR.get()
    if budget is None:
        return None
    return max(0.0, budget.deadline - time.monotonic())


def _effective_call_timeout(requested_timeout: float | None) -> float:
    budget = _BUDGET_VAR.get()
    if budget is None:
        return requested_timeout if requested_timeout is not None else _default_llm_timeout()
    remaining = budget.deadline - time.monotonic()
    if remaining <= _MIN_CALL_TIMEOUT_SECONDS:
        raise LLMTimeoutError("LLM 请求超时(已达时间上限)")
    cap = remaining
    if budget.attempt_timeout is not None:
        cap = min(cap, budget.attempt_timeout)
    if requested_timeout is not None:
        cap = min(cap, requested_timeout)
    return max(0.05, cap)


_client: httpx.AsyncClient | None = None
_client_verify: bool | None = None
_extra_clients: dict[tuple[bool, bool], httpx.AsyncClient] = {}
_stale_clients: list[httpx.AsyncClient] = []


def _get_client() -> httpx.AsyncClient:
    global _client, _client_verify
    verify = bool(settings.llm_verify_ssl)
    if _client is None or _client.is_closed or _client_verify != verify:
        if _client is not None and not _client.is_closed:
            _stale_clients.append(_client)
        _client = httpx.AsyncClient(timeout=_TIMEOUT_SECONDS, verify=verify)
        _client_verify = verify
    return _client


_DEFAULT_GET_CLIENT = _get_client


def _has_active_proxy() -> bool:
    """检测当前进程是否存在环境变量代理或操作系统级代理(含 Windows 注册表代理)。"""
    if any(os.environ.get(k) for k in _PROXY_ENV_KEYS):
        return True
    try:
        proxies = urllib.request.getproxies()
    except Exception:  # noqa: BLE001
        return False
    return any(proxies.get(k) for k in ("http", "https", "all"))


def _effective_proxy_mode(proxy_mode: str | None = None) -> str:
    mode = (proxy_mode if proxy_mode is not None else settings.llm_proxy_mode) or "auto"
    mode = mode.strip().lower()
    return mode if mode in ("auto", "direct", "system") else "auto"


def _should_use_direct(url: str, proxy_mode: str) -> bool:
    if proxy_mode == "direct":
        return True
    if proxy_mode == "system":
        return False
    # auto: 固定 IP(含私网与企业固定公网 IP)及内网域名默认直连,公网域名跟随系统代理
    return is_direct_host_url(url)


def _select_client(
    url: str,
    *,
    verify_ssl: bool | None = None,
    proxy_mode: str | None = None,
    force_trust_env: bool | None = None,
) -> httpx.AsyncClient:
    """按目标地址、代理策略与 TLS 配置选择复用客户端。

    当单测 monkeypatch 了 _get_client 时直接委托之,避免在开了系统代理的开发机上
    误触发真实网络客户端;生产模式下则严格按 (trust_env, verify) 路由:
    - 固定 IP / 内网域名(或 direct 模式)使用 trust_env=False 绕过 Windows/环境代理直连;
    - 公网域名(或 system 模式)使用 trust_env=True 遵循系统/环境代理。
    """
    if _get_client is not _DEFAULT_GET_CLIENT:
        return _get_client()

    effective_verify = bool(settings.llm_verify_ssl if verify_ssl is None else verify_ssl)
    if force_trust_env is not None:
        trust_env = force_trust_env
    else:
        mode = _effective_proxy_mode(proxy_mode)
        trust_env = not _should_use_direct(url, mode)

    if trust_env and effective_verify == bool(settings.llm_verify_ssl):
        return _get_client()
    key = (trust_env, effective_verify)
    client = _extra_clients.get(key)
    if client is None or client.is_closed:
        client = httpx.AsyncClient(
            timeout=_TIMEOUT_SECONDS,
            trust_env=key[0],
            verify=key[1],
        )
        _extra_clients[key] = client
    return client


async def _post_with_budget(
    client: httpx.AsyncClient,
    url: str,
    post_kwargs: dict,
) -> httpx.Response:
    """按剩余预算钳位单次 HTTP 请求超时,并辅以 asyncio.wait_for 防止底层阻塞穿透预算。"""
    kwargs = dict(post_kwargs)
    rem = remaining_budget()
    if rem is not None:
        if rem <= _MIN_CALL_TIMEOUT_SECONDS:
            raise LLMTimeoutError("LLM 请求超时(已达时间上限)")
        req_timeout = kwargs.get("timeout")
        limit = min(float(req_timeout), rem) if isinstance(req_timeout, (int, float)) else rem
        limit = max(0.05, limit)
        kwargs["timeout"] = limit
        wall_limit = limit + min(0.05, limit * 0.25)
        return await asyncio.wait_for(client.post(url, **kwargs), timeout=wall_limit)
    req_timeout = kwargs.get("timeout")
    if isinstance(req_timeout, (int, float)) and req_timeout > 0:
        wall_limit = float(req_timeout) + 0.05
        return await asyncio.wait_for(client.post(url, **kwargs), timeout=wall_limit)
    return await client.post(url, **kwargs)


async def _post_with_proxy_fallback(
    url: str,
    post_kwargs: dict,
    *,
    verify_ssl: bool | None = None,
    proxy_mode: str | None = None,
) -> tuple[httpx.Response, bool]:
    """发 POST 请求;auto 模式下若公网/内网域名经系统代理返回 502/503/504 或代理错误,自动回退直连重试一次。

    返回 (response, used_proxy),便于报错提示判断是否由代理触发。
    """
    mode = _effective_proxy_mode(proxy_mode)
    client = _select_client(url, verify_ssl=verify_ssl, proxy_mode=mode)
    used_proxy = bool(getattr(client, "_trust_env", True)) and _has_active_proxy()
    can_fallback_direct = (
        _get_client is _DEFAULT_GET_CLIENT
        and mode == "auto"
        and used_proxy
    )
    try:
        resp = await _post_with_budget(client, url, post_kwargs)
    except (httpx.ProxyError, httpx.ConnectError):
        if not can_fallback_direct:
            raise
        rem = remaining_budget()
        if rem is not None and rem <= _MIN_CALL_TIMEOUT_SECONDS:
            raise
        direct_client = _select_client(url, verify_ssl=verify_ssl, force_trust_env=False)
        return await _post_with_budget(direct_client, url, post_kwargs), False

    if can_fallback_direct and resp.status_code in _PROXY_FALLBACK_STATUS:
        rem = remaining_budget()
        if rem is not None and rem <= _MIN_CALL_TIMEOUT_SECONDS:
            return resp, True
        direct_client = _select_client(url, verify_ssl=verify_ssl, force_trust_env=False)
        try:
            direct_resp = await _post_with_budget(direct_client, url, post_kwargs)
            return direct_resp, False
        except (httpx.HTTPError, TimeoutError, LLMTimeoutError):
            return resp, True
    return resp, used_proxy


async def aclose_client() -> None:
    global _client, _client_verify
    to_close: list[httpx.AsyncClient] = []
    if _client is not None and not _client.is_closed:
        to_close.append(_client)
    _client = None
    _client_verify = None
    to_close.extend(c for c in _extra_clients.values() if not c.is_closed)
    _extra_clients.clear()
    to_close.extend(c for c in _stale_clients if not c.is_closed)
    _stale_clients.clear()
    for client in to_close:
        await client.aclose()


def _chat_completions_url(base_url: str) -> str:
    base = base_url.strip().rstrip("/")
    if base.endswith("/chat/completions"):
        return base
    return f"{base}/chat/completions"


def _is_ssl_error(exc: BaseException) -> bool:
    seen: set[int] = set()
    cur: BaseException | None = exc
    while cur is not None and id(cur) not in seen:
        seen.add(id(cur))
        if isinstance(cur, ssl.SSLError):
            return True
        cur = cur.__cause__ or cur.__context__
    return False


_THINK_BLOCK_RE = re.compile(r"<think\b[^>]*>.*?</think>", re.IGNORECASE | re.DOTALL)
_UNCLOSED_THINK_RE = re.compile(r"^\s*<think\b[^>]*>.*$", re.IGNORECASE | re.DOTALL)
_CLOSE_THINK_RE = re.compile(r"</think\s*>", re.IGNORECASE)
_CODE_FENCE_RE = re.compile(r"```([a-zA-Z0-9_-]*)\s*(.*?)```", re.DOTALL)


def strip_think_tags(text: str) -> str:
    """剥离推理模型(如 DeepSeek-R1 / glm-5.3-flash)输出的 <think>...</think> 思考块。"""
    cleaned = _THINK_BLOCK_RE.sub("", text)
    cleaned = _UNCLOSED_THINK_RE.sub("", cleaned)
    return cleaned.strip()


class _ThinkStripper:
    """流式增量剥离 <think>...</think> 思考块的状态机,兼容跨 chunk 拆分的标签。"""

    def __init__(self) -> None:
        self._in_think = False
        self._buf = ""
        self._emitted_any = False
        self._strip_leading_ws = False

    def _emit(self, text: str) -> str:
        if not text:
            return ""
        if self._strip_leading_ws:
            text = text.lstrip()
            if not text:
                return ""
            self._strip_leading_ws = False
        self._emitted_any = True
        return text

    def feed(self, chunk: str) -> str:
        if not chunk:
            return ""
        self._buf += chunk
        out: list[str] = []

        while self._buf:
            if not self._in_think:
                idx = self._buf.find("<")
                if idx == -1:
                    emitted = self._emit(self._buf)
                    if emitted:
                        out.append(emitted)
                    self._buf = ""
                    break
                if idx > 0:
                    emitted = self._emit(self._buf[:idx])
                    if emitted:
                        out.append(emitted)
                    self._buf = self._buf[idx:]

                lower = self._buf.lower()
                if len(lower) < 6:
                    if "<think".startswith(lower):
                        break
                    emitted = self._emit("<")
                    if emitted:
                        out.append(emitted)
                    self._buf = self._buf[1:]
                    continue

                if not lower.startswith("<think"):
                    emitted = self._emit("<")
                    if emitted:
                        out.append(emitted)
                    self._buf = self._buf[1:]
                    continue

                if len(lower) == 6:
                    break

                ch = lower[6]
                if ch == ">":
                    self._in_think = True
                    self._buf = self._buf[7:]
                    continue
                if ch.isspace():
                    end_gt = self._buf.find(">", 7)
                    if end_gt != -1:
                        self._in_think = True
                        self._buf = self._buf[end_gt + 1:]
                        continue
                    if len(self._buf) <= 256:
                        break
                    emitted = self._emit("<")
                    if emitted:
                        out.append(emitted)
                    self._buf = self._buf[1:]
                    continue

                # 如 <thinking> 等非 <think> 标签,原样放行 '<'
                emitted = self._emit("<")
                if emitted:
                    out.append(emitted)
                self._buf = self._buf[1:]
            else:
                match = _CLOSE_THINK_RE.search(self._buf)
                if match is not None:
                    self._in_think = False
                    self._buf = self._buf[match.end():]
                    if not self._emitted_any:
                        self._strip_leading_ws = True
                    continue

                last_lt = self._buf.rfind("<")
                if last_lt == -1:
                    self._buf = ""
                else:
                    tail = self._buf[last_lt:]
                    lower_tail = tail.lower()
                    if len(tail) <= 32 and (
                        "</think".startswith(lower_tail)
                        or (lower_tail.startswith("</think") and tail[7:].isspace())
                    ):
                        self._buf = tail
                    else:
                        self._buf = ""
                break

        return "".join(out)

    def flush(self) -> str:
        if self._in_think:
            # 未闭合的思考块直接丢弃,不向用户透出思考内容
            self._buf = ""
            return ""
        rem = self._buf
        self._buf = ""
        return self._emit(rem)


def _extract_json_object(text: str) -> str | None:
    """从包含前后说明文字的文本中安全提取首个合法 JSON 对象原文。"""
    decoder = json.JSONDecoder()
    pos = 0
    while True:
        idx = text.find("{", pos)
        if idx == -1:
            return None
        try:
            obj, end = decoder.raw_decode(text, idx)
        except json.JSONDecodeError:
            pos = idx + 1
            continue
        if isinstance(obj, dict):
            return text[idx:end]
        pos = idx + 1


def _strip_json_fence(text: str) -> str:
    """兼容推理模型思考块、```json ... ``` 代码块与前后说明文字,安全提取 JSON。"""
    if not isinstance(text, str):
        return ""
    s = strip_think_tags(text)
    if not s:
        return ""
    try:
        json.loads(s)
        return s
    except json.JSONDecodeError:
        pass

    matches = list(_CODE_FENCE_RE.finditer(s))
    matches.sort(key=lambda m: (0 if m.group(1).lower() == "json" else (1 if not m.group(1) else 2)))
    fallback_json: str | None = None
    for match in matches:
        block = match.group(2).strip()
        if not block:
            continue
        try:
            parsed = json.loads(block)
        except json.JSONDecodeError:
            extracted = _extract_json_object(block)
            if extracted is not None:
                return extracted
            continue
        if isinstance(parsed, dict):
            return block
        if fallback_json is None:
            fallback_json = block

    extracted = _extract_json_object(s)
    if extracted is not None:
        return extracted
    if fallback_json is not None:
        return fallback_json
    return s


def _probe_image_data_url() -> str:
    """生成 32x32 纯白 PNG data URL 用于视觉模型连通性探测(满足常见 VLM 最小尺寸约束)。"""
    global _PROBE_IMAGE_DATA_URL
    if _PROBE_IMAGE_DATA_URL is None:
        buf = io.BytesIO()
        Image.new("RGB", (32, 32), (255, 255, 255)).save(buf, format="PNG")
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")
        _PROBE_IMAGE_DATA_URL = f"data:image/png;base64,{b64}"
    return _PROBE_IMAGE_DATA_URL


def _capability_key(base_url: str | None, model: str | None) -> tuple[str, str]:
    target_url = _chat_completions_url(
        base_url if base_url is not None else settings.llm_base_url
    ).lower()
    target_model = (model if model is not None else settings.llm_model).strip().lower()
    return (target_url, target_model)


async def complete_json(
    system: str,
    user: str | list[dict],
    mock: dict,
    *,
    base_url: str | None = None,
    api_key: str | None = None,
    model: str | None = None,
    timeout: float | None = None,
) -> dict:
    """请求 LLM 返回 JSON 对象;支持纯文本或多模态 content 数组;MOCK 模式原样返回 mock。"""
    if settings.mock_ai:
        return mock
    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]
    is_multimodal = isinstance(user, list)
    effective_timeout = timeout if timeout is not None else (
        max(_VISION_TIMEOUT_SECONDS, _default_llm_timeout()) if is_multimodal else None
    )
    cap_key = _capability_key(base_url, model)
    if cap_key in _JSON_OBJECT_UNSUPPORTED:
        content = await _chat(
            messages=messages,
            response_format=None,
            base_url=base_url,
            api_key=api_key,
            model=model,
            timeout=effective_timeout,
        )
    else:
        try:
            content = await _chat(
                messages=messages,
                response_format={"type": "json_object"},
                base_url=base_url,
                api_key=api_key,
                model=model,
                timeout=effective_timeout,
            )
        except LLMTimeoutError:
            # 超时/预算耗尽时不再退回普通模式重复等待,直接交给上层降级
            raise
        except LLMError as exc:
            # 部分自部署模型/视觉模型不支持 response_format=json_object(常返回 HTTP 400/422),
            # 缓存结果避免后续浪费往返,并在仍有剩余预算时自动退回普通模式再试一次
            msg = str(exc)
            rejected_json_format = ("HTTP 400" in msg) or ("HTTP 422" in msg)
            if rejected_json_format:
                _JSON_OBJECT_UNSUPPORTED.add(cap_key)
            can_fallback = is_multimodal or rejected_json_format
            rem = remaining_budget()
            if not can_fallback or (rem is not None and rem <= _MIN_CALL_TIMEOUT_SECONDS):
                raise
            content = await _chat(
                messages=messages,
                response_format=None,
                base_url=base_url,
                api_key=api_key,
                model=model,
                timeout=effective_timeout,
            )
    try:
        parsed = json.loads(_strip_json_fence(content))
    except (json.JSONDecodeError, TypeError, AttributeError) as exc:
        raise ValueError("LLM 返回非 JSON") from exc
    if not isinstance(parsed, dict):
        raise LLMError("LLM 返回的不是 JSON 对象")
    return parsed


async def chat_text(messages: list[dict], mock: str) -> str:
    """普通对话补全;MOCK 模式原样返回 mock 文本。"""
    if settings.mock_ai:
        return mock
    return await _chat(messages=messages)


async def _open_stream_with_budget(
    client: httpx.AsyncClient,
    url: str,
    stream_kwargs: dict,
    fallback_timeout: float,
):
    rem = remaining_budget()
    if rem is not None:
        if rem <= _MIN_CALL_TIMEOUT_SECONDS:
            raise LLMTimeoutError("LLM 请求超时(已达时间上限)")
        wall_limit = rem + min(0.05, rem * 0.25)
    else:
        wall_limit = fallback_timeout + 0.05
    cm = client.stream("POST", url, **stream_kwargs)
    resp = await asyncio.wait_for(cm.__aenter__(), timeout=wall_limit)
    return cm, resp


async def chat_text_stream(
    messages: list[dict],
    mock: str,
    *,
    base_url: str | None = None,
    api_key: str | None = None,
    model: str | None = None,
    timeout: float | None = None,
) -> AsyncIterator[str]:
    """流式对话补全(SSE);MOCK 模式直接产出 mock,真实模式实时剥离 <think> 块并流式输出可见文本。"""
    if settings.mock_ai:
        yield mock
        return

    target_url = _chat_completions_url(base_url if base_url is not None else settings.llm_base_url)
    target_key = api_key if api_key is not None else settings.llm_api_key
    target_model = model if model is not None else settings.llm_model
    effective_timeout = _effective_call_timeout(timeout)
    stream_timeout = httpx.Timeout(
        connect=min(10.0, effective_timeout),
        read=effective_timeout,
        write=min(10.0, effective_timeout),
        pool=min(10.0, effective_timeout),
    )
    payload: dict = {
        "model": target_model,
        "messages": messages,
        "stream": True,
    }
    stream_kwargs: dict = {
        "json": payload,
        "headers": {
            "Authorization": f"Bearer {target_key}",
            "Accept": "text/event-stream",
        },
        "follow_redirects": False,  # 凭据不随重定向外带
        "timeout": stream_timeout,
    }

    mode = _effective_proxy_mode()
    client = _select_client(target_url, proxy_mode=mode)
    used_proxy = bool(getattr(client, "_trust_env", True)) and _has_active_proxy()
    can_fallback_direct = (
        _get_client is _DEFAULT_GET_CLIENT
        and mode == "auto"
        and used_proxy
    )

    cm = None
    resp = None
    try:
        try:
            cm, resp = await _open_stream_with_budget(
                client, target_url, stream_kwargs, effective_timeout
            )
        except (httpx.ProxyError, httpx.ConnectError):
            if not can_fallback_direct:
                raise
            rem = remaining_budget()
            if rem is not None and rem <= _MIN_CALL_TIMEOUT_SECONDS:
                raise
            direct_client = _select_client(target_url, force_trust_env=False)
            cm, resp = await _open_stream_with_budget(
                direct_client, target_url, stream_kwargs, effective_timeout
            )
        else:
            if can_fallback_direct and resp.status_code in _PROXY_FALLBACK_STATUS:
                rem = remaining_budget()
                if rem is None or rem > _MIN_CALL_TIMEOUT_SECONDS:
                    direct_client = _select_client(target_url, force_trust_env=False)
                    try:
                        direct_cm, direct_resp = await _open_stream_with_budget(
                            direct_client, target_url, stream_kwargs, effective_timeout
                        )
                    except (httpx.HTTPError, TimeoutError, LLMTimeoutError):
                        pass
                    else:
                        await cm.__aexit__(None, None, None)
                        cm, resp = direct_cm, direct_resp

        resp.raise_for_status()

        stripper = _ThinkStripper()
        emitted_non_ws = False
        lines_iter = resp.aiter_lines()
        while True:
            rem = remaining_budget()
            if rem is not None:
                if rem <= 0:
                    raise LLMTimeoutError("LLM 流式响应超时(已达时间上限)")
                line_timeout = rem
            else:
                line_timeout = effective_timeout
            try:
                line = await asyncio.wait_for(anext(lines_iter), timeout=line_timeout)
            except StopAsyncIteration:
                break
            if not line or line.startswith(":"):
                continue
            if not line.startswith("data:"):
                continue
            data_str = line[5:].strip()
            if not data_str:
                continue
            if data_str == "[DONE]":
                break
            try:
                chunk = json.loads(data_str)
            except ValueError:
                continue
            if not isinstance(chunk, dict):
                continue
            choices = chunk.get("choices")
            if not isinstance(choices, list) or not choices:
                continue
            first = choices[0]
            if not isinstance(first, dict):
                continue
            delta = first.get("delta")
            if not isinstance(delta, dict):
                continue
            piece = delta.get("content")
            if not isinstance(piece, str) or not piece:
                continue
            visible = stripper.feed(piece)
            if visible:
                if visible.strip():
                    emitted_non_ws = True
                yield visible

        tail = stripper.flush()
        if tail:
            if tail.strip():
                emitted_non_ws = True
            yield tail
        if not emitted_non_ws:
            raise LLMError("LLM 流式响应内容为空")
    except httpx.HTTPStatusError as exc:
        raise LLMError(f"LLM 服务返回 HTTP {exc.response.status_code}") from exc
    except (httpx.TimeoutException, TimeoutError, LLMTimeoutError) as exc:
        if isinstance(exc, LLMTimeoutError):
            raise
        raise LLMTimeoutError("LLM 流式响应超时") from exc
    except httpx.TransportError as exc:
        raise LLMError("LLM 流式连接失败") from exc
    finally:
        if cm is not None:
            with contextlib.suppress(BaseException):
                await cm.__aexit__(None, None, None)


async def _chat_once(
    messages: list[dict],
    response_format: dict | None,
    *,
    base_url: str | None = None,
    api_key: str | None = None,
    model: str | None = None,
    timeout: float | None = None,
) -> str:
    target_url = _chat_completions_url(base_url if base_url is not None else settings.llm_base_url)
    target_key = api_key if api_key is not None else settings.llm_api_key
    target_model = model if model is not None else settings.llm_model
    payload: dict = {
        "model": target_model,
        "messages": messages,
    }
    if response_format is not None:
        payload["response_format"] = response_format
    post_kwargs: dict = {
        "json": payload,
        "headers": {"Authorization": f"Bearer {target_key}"},
        "follow_redirects": False,  # 凭据不随重定向外带
    }
    effective_timeout = _effective_call_timeout(timeout)
    if effective_timeout is not None:
        post_kwargs["timeout"] = effective_timeout
    resp, _ = await _post_with_proxy_fallback(target_url, post_kwargs)
    resp.raise_for_status()
    try:
        data = resp.json()
        raw_content = data["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise LLMError("LLM 响应缺少 choices/message/content") from exc
    if not isinstance(raw_content, str):
        raise LLMError("LLM 响应 content 为空或非字符串")
    cleaned = strip_think_tags(raw_content)
    if not cleaned:
        raise LLMError("LLM 响应 content 为空")
    return cleaned


def _is_timeout_exception(exc: BaseException | None) -> bool:
    return isinstance(exc, (httpx.TimeoutException, TimeoutError, LLMTimeoutError))


async def _chat(
    messages: list[dict],
    response_format: dict | None = None,
    *,
    base_url: str | None = None,
    api_key: str | None = None,
    model: str | None = None,
    timeout: float | None = None,
) -> str:
    last_exc: Exception | None = None
    for attempt in range(2):
        try:
            return await _chat_once(
                messages,
                response_format,
                base_url=base_url,
                api_key=api_key,
                model=model,
                timeout=timeout,
            )
        except (httpx.TimeoutException, TimeoutError, LLMTimeoutError) as exc:
            # 超时不重试:将完整超时预算留给单次请求(适配慢推理模型如 MiniMax-M2.7)
            if isinstance(exc, LLMTimeoutError):
                raise
            raise LLMTimeoutError("LLM 服务响应超时") from exc
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            if status not in _RETRYABLE_STATUS:
                raise LLMError(f"LLM 服务返回 HTTP {status}") from exc
            last_exc = exc
        except httpx.TransportError as exc:
            last_exc = exc
        if attempt == 0:
            rem = remaining_budget()
            if rem is not None and rem <= _RETRY_BACKOFF_SECONDS + _MIN_CALL_TIMEOUT_SECONDS:
                break
            await asyncio.sleep(_RETRY_BACKOFF_SECONDS)
    raise LLMError("LLM 服务暂时不可用(已重试)") from last_exc


def _upstream_error_hint(response: httpx.Response) -> str:
    """从 OpenAI 兼容错误体中提取简短报错摘要(不透出凭据/超长 HTML)。"""
    try:
        body = response.json()
    except ValueError:
        return ""
    if not isinstance(body, dict):
        return ""
    err = body.get("error")
    msg = err.get("message") if isinstance(err, dict) else body.get("message")
    if isinstance(msg, str) and msg.strip():
        text = " ".join(msg.split())
        return text[:120] + ("…" if len(text) > 120 else "")
    return ""


def _extract_probe_reply(data: dict) -> str:
    """从 Chat Completions 响应中提取可读回复,兼容推理模型(reasoning_content)。"""
    choices = data.get("choices")
    if not isinstance(choices, list) or not choices:
        raise KeyError("choices")
    message = choices[0].get("message")
    if not isinstance(message, dict):
        raise TypeError("message 非对象")
    content = message.get("content")
    if isinstance(content, str):
        cleaned = strip_think_tags(content)
        if cleaned:
            return " ".join(cleaned.split())[:80]
        if content.strip():
            # 推理模型仅输出 <think> 思考块未输出正文
            return "(推理模型已连通,思考阶段未输出正文)"
    reasoning = message.get("reasoning_content") or message.get("reasoning")
    if isinstance(reasoning, str) and reasoning.strip():
        # 推理模型在思考阶段即达 max_tokens 时 content 可能缺失或为空
        return "(推理模型已连通,思考阶段未输出正文)"
    if isinstance(content, str):
        return ""
    raise TypeError("message 缺少有效的 content/reasoning_content")


def _resolve_probe_timeout(timeout: float | None = None) -> float:
    """解析连通性探测超时:优先表单覆写,其次兼容单测 monkeypatch,默认读取 settings.llm_timeout_seconds。"""
    if timeout is not None:
        try:
            val = float(timeout)
        except (TypeError, ValueError):
            val = _default_llm_timeout()
        if math.isfinite(val) and val > 0:
            return max(0.05, min(120.0, val))
    if _PROBE_TIMEOUT_SECONDS != _DEFAULT_PROBE_TIMEOUT_SECONDS:
        return max(0.05, float(_PROBE_TIMEOUT_SECONDS))
    return _default_llm_timeout()


async def probe_connection(
    base_url: str,
    api_key: str,
    model: str,
    *,
    with_image: bool = False,
    verify_ssl: bool | None = None,
    proxy_mode: str | None = None,
    timeout: float | None = None,
) -> dict:
    """管理后台一键连通性测试:用指定参数发简短探测请求,不改写全局 settings。"""
    start = time.perf_counter()
    probe_timeout = _resolve_probe_timeout(timeout)
    url = _chat_completions_url(base_url)
    user_content: str | list[dict] = (
        [
            {"type": "text", "text": "请回复 OK"},
            {"type": "image_url", "image_url": {"url": _probe_image_data_url()}},
        ]
        if with_image
        else "请回复 OK"
    )
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": user_content}],
        # 推理模型(如 glm-5.3-flash / DeepSeek-R1)的思考链会计入 max_tokens,
        # 过小(如 16)会在思考中截断导致缺失 content
        "max_tokens": _PROBE_MAX_TOKENS,
    }
    used_proxy = False
    try:
        with timeout_budget(probe_timeout, attempt_seconds=probe_timeout):
            resp, used_proxy = await _post_with_proxy_fallback(
                url,
                {
                    "json": payload,
                    "headers": {"Authorization": f"Bearer {api_key}"},
                    "follow_redirects": False,
                    "timeout": probe_timeout,
                },
                verify_ssl=verify_ssl,
                proxy_mode=proxy_mode,
            )
            resp.raise_for_status()
            data = resp.json()
            if not isinstance(data, dict):
                raise TypeError("响应非 JSON 对象")
            reply = _extract_probe_reply(data)
    except httpx.HTTPStatusError as exc:
        elapsed = round((time.perf_counter() - start) * 1000)
        status = exc.response.status_code
        hint = _upstream_error_hint(exc.response)
        if status in (401, 403):
            detail = f"鉴权失败(HTTP {status}),请检查 API Key 权限"
        elif status == 404:
            detail = "接口或模型不存在(HTTP 404),请检查接口地址(/v1)与模型名称"
        elif status == 429:
            detail = "触发限流或配额不足(HTTP 429),请稍后重试"
        elif status in (502, 503, 504) and used_proxy:
            detail = f"上游或系统代理返回 HTTP {status},若目标无需代理请将代理策略切换为「直连」"
        else:
            detail = f"上游服务返回 HTTP {status}"
        if hint:
            detail = f"{detail}: {hint}"
        return {"ok": False, "latency_ms": elapsed, "detail": detail}
    except (httpx.TimeoutException, TimeoutError, LLMTimeoutError):
        elapsed = round((time.perf_counter() - start) * 1000)
        return {"ok": False, "latency_ms": elapsed, "detail": f"连接超时({probe_timeout:g}s),请检查接口地址与网络连通性"}
    except httpx.ProxyError:
        elapsed = round((time.perf_counter() - start) * 1000)
        return {"ok": False, "latency_ms": elapsed, "detail": "代理连接失败,请检查服务器代理配置(HTTP_PROXY/NO_PROXY)"}
    except httpx.TransportError as exc:
        elapsed = round((time.perf_counter() - start) * 1000)
        if _is_ssl_error(exc):
            return {
                "ok": False,
                "latency_ms": elapsed,
                "detail": "TLS/SSL 证书校验失败,若为内网自签名 HTTPS 服务请关闭「校验 HTTPS 证书」或改用 HTTP 直连",
            }
        return {"ok": False, "latency_ms": elapsed, "detail": "无法连接到目标地址,请检查 IP/域名、端口、防火墙或网络连通性"}
    except (ValueError, KeyError, IndexError, TypeError):
        elapsed = round((time.perf_counter() - start) * 1000)
        return {"ok": False, "latency_ms": elapsed, "detail": "接口有响应,但返回格式不符合 OpenAI Chat Completions 约定"}

    elapsed = round((time.perf_counter() - start) * 1000)
    return {"ok": True, "latency_ms": elapsed, "reply": reply}
