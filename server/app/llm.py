"""OpenAI 兼容 LLM 适配层。

MOCK_AI=true 时所有函数直接返回预设结果,保证离线可演示;
MOCK_AI=false 时按 OpenAI Chat Completions 协议真实调用:
- 对 429/5xx/超时/连接错误做一次退避重试;
- 响应结构不符合约定时抛 LLMError,由上层降级或全局处理器兜底;
- AsyncClient 进程内复用,lifespan 关闭时释放(main.py 调 aclose_client)。
"""

import asyncio
import json

import httpx

from app.config import settings

_TIMEOUT_SECONDS = 30.0
_RETRYABLE_STATUS = {429, 500, 502, 503, 504}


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


async def complete_json(system: str, user: str, mock: dict) -> dict:
    """请求 LLM 返回 JSON 对象;MOCK 模式原样返回 mock。"""
    if settings.mock_ai:
        return mock
    content = await _chat(
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        response_format={"type": "json_object"},
    )
    try:
        parsed = json.loads(content)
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


async def _chat_once(messages: list[dict], response_format: dict | None) -> str:
    payload: dict = {
        "model": settings.llm_model,
        "messages": messages,
    }
    if response_format is not None:
        payload["response_format"] = response_format
    resp = await _get_client().post(
        f"{settings.llm_base_url.rstrip('/')}/chat/completions",
        json=payload,
        headers={"Authorization": f"Bearer {settings.llm_api_key}"},
        follow_redirects=False,  # 凭据不随重定向外带
    )
    resp.raise_for_status()
    try:
        return resp.json()["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise LLMError("LLM 响应缺少 choices/message/content") from exc


async def _chat(messages: list[dict], response_format: dict | None = None) -> str:
    last_exc: Exception | None = None
    for attempt in range(2):
        try:
            return await _chat_once(messages, response_format)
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
