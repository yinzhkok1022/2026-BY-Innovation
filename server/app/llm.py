"""OpenAI 兼容 LLM 适配层。

MOCK_AI=true 时所有函数直接返回预设结果,保证离线可演示;
MOCK_AI=false 时按 OpenAI Chat Completions 协议真实调用。
"""

import json

import httpx

from app.config import settings

_TIMEOUT_SECONDS = 30.0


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
        return json.loads(content)
    except (json.JSONDecodeError, TypeError) as exc:
        raise ValueError("LLM 返回非 JSON") from exc


async def chat_text(messages: list[dict], mock: str) -> str:
    """普通对话补全;MOCK 模式原样返回 mock 文本。"""
    if settings.mock_ai:
        return mock
    return await _chat(messages=messages)


async def _chat(messages: list[dict], response_format: dict | None = None) -> str:
    payload: dict = {
        "model": settings.llm_model,
        "messages": messages,
    }
    if response_format is not None:
        payload["response_format"] = response_format
    async with httpx.AsyncClient(timeout=_TIMEOUT_SECONDS) as client:
        resp = await client.post(
            f"{settings.llm_base_url.rstrip('/')}/chat/completions",
            json=payload,
            headers={"Authorization": f"Bearer {settings.llm_api_key}"},
        )
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"]
