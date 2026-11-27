"""OpenAI 兼容 LLM 适配层。

MOCK_AI=true 时所有函数直接返回预设结果,保证离线可演示;
MOCK_AI=false 时按 OpenAI Chat Completions 协议真实调用:
- 对 429/5xx/超时/连接错误做一次退避重试;
- 响应结构不符合约定时抛 LLMError,由上层降级或全局处理器兜底;
- AsyncClient 进程内复用,lifespan 关闭时释放(main.py 调 aclose_client)。
"""

import asyncio
import base64
import io
import json
import time

import httpx
from PIL import Image

from app.config import settings

_TIMEOUT_SECONDS = 30.0
_VISION_TIMEOUT_SECONDS = 60.0
_PROBE_TIMEOUT_SECONDS = 20.0
_PROBE_MAX_TOKENS = 512
_RETRYABLE_STATUS = {429, 500, 502, 503, 504}
_PROBE_IMAGE_DATA_URL: str | None = None


class LLMError(RuntimeError):
    """LLM 服务不可用或响应不符合 OpenAI 兼容约定。"""


_client: httpx.AsyncClient | None = None


def _get_client() -> httpx.AsyncClient:
    global _client
    if _client is None or _client.is_closed:
        _client = httpx.AsyncClient(timeout=_TIMEOUT_SECONDS)
    return _client


async def aclose_client() -> None:
    global _client
    if _client is not None and not _client.is_closed:
        await _client.aclose()
    _client = None


def _strip_json_fence(text: str) -> str:
    """兼容部分模型在 JSON 外层包裹 ```json ... ``` 代码块。"""
    s = text.strip()
    if s.startswith("```"):
        lines = s.splitlines()
        if len(lines) >= 2 and lines[-1].strip() == "```":
            return "\n".join(lines[1:-1]).strip()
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
        _VISION_TIMEOUT_SECONDS if is_multimodal else None
    )
    try:
        content = await _chat(
            messages=messages,
            response_format={"type": "json_object"},
            base_url=base_url,
            api_key=api_key,
            model=model,
            timeout=effective_timeout,
        )
    except LLMError:
        # 部分视觉模型不支持在多模态请求上强制 response_format=json_object,退回普通模式再试一次
        if not is_multimodal:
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
    except (json.JSONDecodeError, TypeError) as exc:
        raise ValueError("LLM 返回非 JSON") from exc
    if not isinstance(parsed, dict):
        raise LLMError("LLM 返回的不是 JSON 对象")
    return parsed


async def chat_text(messages: list[dict], mock: str) -> str:
    """普通对话补全;MOCK 模式原样返回 mock 文本。"""
    if settings.mock_ai:
        return mock
    return await _chat(messages=messages)


async def _chat_once(
    messages: list[dict],
    response_format: dict | None,
    *,
    base_url: str | None = None,
    api_key: str | None = None,
    model: str | None = None,
    timeout: float | None = None,
) -> str:
    target_base = (base_url if base_url is not None else settings.llm_base_url).rstrip("/")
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
    if timeout is not None:
        post_kwargs["timeout"] = timeout
    resp = await _get_client().post(f"{target_base}/chat/completions", **post_kwargs)
    resp.raise_for_status()
    try:
        return resp.json()["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise LLMError("LLM 响应缺少 choices/message/content") from exc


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
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            if status not in _RETRYABLE_STATUS:
                raise LLMError(f"LLM 服务返回 HTTP {status}") from exc
            last_exc = exc
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            last_exc = exc
        if attempt == 0:
            await asyncio.sleep(0.5)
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
    if isinstance(content, str) and content.strip():
        return " ".join(content.split())[:80]
    reasoning = message.get("reasoning_content") or message.get("reasoning")
    if isinstance(reasoning, str) and reasoning.strip():
        # 推理模型在思考阶段即达 max_tokens 时 content 可能缺失或为空
        return "(推理模型已连通,思考阶段未输出正文)"
    if isinstance(content, str):
        return ""
    raise TypeError("message 缺少有效的 content/reasoning_content")


async def probe_connection(
    base_url: str,
    api_key: str,
    model: str,
    *,
    with_image: bool = False,
) -> dict:
    """管理后台一键连通性测试:用指定参数发简短探测请求,不改写全局 settings。"""
    start = time.perf_counter()
    url = f"{base_url.rstrip('/')}/chat/completions"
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
    try:
        resp = await _get_client().post(
            url,
            json=payload,
            headers={"Authorization": f"Bearer {api_key}"},
            follow_redirects=False,
            timeout=_PROBE_TIMEOUT_SECONDS,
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
        else:
            detail = f"上游服务返回 HTTP {status}"
        if hint:
            detail = f"{detail}: {hint}"
        return {"ok": False, "latency_ms": elapsed, "detail": detail}
    except httpx.TimeoutException:
        elapsed = round((time.perf_counter() - start) * 1000)
        return {"ok": False, "latency_ms": elapsed, "detail": f"连接超时({int(_PROBE_TIMEOUT_SECONDS)}s),请检查接口地址与网络连通性"}
    except httpx.TransportError:
        elapsed = round((time.perf_counter() - start) * 1000)
        return {"ok": False, "latency_ms": elapsed, "detail": "无法连接到目标地址,请检查域名、端口或网络连通性"}
    except (ValueError, KeyError, IndexError, TypeError):
        elapsed = round((time.perf_counter() - start) * 1000)
        return {"ok": False, "latency_ms": elapsed, "detail": "接口有响应,但返回格式不符合 OpenAI Chat Completions 约定"}

    elapsed = round((time.perf_counter() - start) * 1000)
    return {"ok": True, "latency_ms": elapsed, "reply": reply}
