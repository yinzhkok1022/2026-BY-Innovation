"""AI 连续对话接口。"""

from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.chat import chat_reply
from app.data_store import load_library

router = APIRouter()


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1)


class ChatRequest(BaseModel):
    messages: list[ChatMessage] = Field(min_length=1, max_length=20)
    tech_id: str | None = None


@router.post("/api/chat")
async def api_chat(body: ChatRequest):
    lib = load_library()
    reply = await chat_reply(
        [message.model_dump() for message in body.messages],
        body.tech_id,
        lib,
    )
    return {"reply": reply}
