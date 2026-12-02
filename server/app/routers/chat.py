"""AI 连续对话接口。"""

import re
from typing import Literal

from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, field_validator

from app.chat import chat_reply, chat_reply_stream
from app.data_store import load_library

router = APIRouter()

_CONTENT_MAX_LEN = 4000
_TECH_ID_MAX_LEN = 64
# 禁止控制字符与路径分隔符,兼容如 "22"、"T001"、自由编号等合法成果编号
_TECH_ID_FORBIDDEN_RE = re.compile(r"[\x00-\x1f\x7f/\\]")


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    # 单条消息体积上限防 DoS,同时放宽至 4000 字符以容纳真实大模型长回复历史回传(前端截断 <=3800)
    content: str = Field(min_length=1, max_length=_CONTENT_MAX_LEN)


class ChatRequest(BaseModel):
    messages: list[ChatMessage] = Field(min_length=1, max_length=20)
    tech_id: str | None = None

    @field_validator("tech_id")
    @classmethod
    def validate_tech_id(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if _TECH_ID_FORBIDDEN_RE.search(value):
            raise ValueError("非法的 tech_id 格式")
        cleaned = value.strip()
        if not cleaned or len(cleaned) > _TECH_ID_MAX_LEN:
            raise ValueError("非法的 tech_id 格式")
        return cleaned


@router.post("/api/chat")
async def api_chat(body: ChatRequest):
    lib = load_library()
    reply = await chat_reply(
        [message.model_dump() for message in body.messages],
        body.tech_id,
        lib,
    )
    return {"reply": reply}


@router.post("/api/chat/stream")
async def api_chat_stream(body: ChatRequest):
    lib = load_library()
    return StreamingResponse(
        chat_reply_stream(
            [message.model_dump() for message in body.messages],
            body.tech_id,
            lib,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
