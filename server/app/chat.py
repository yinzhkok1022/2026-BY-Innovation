"""AI 连续对话(简化版):围绕技术话题的多轮问答。

事实边界(方案第 7 节):回答只依据成果库资料;库未覆盖时明确说明,
禁止编造展台编号、专家姓名或性能指标。
"""

import json

from app.config import settings
from app.data_store import experts_by_booth, get_tech
from app.llm import chat_text

_FACT_BOUNDARY = (
    "你是展会技术导览助手,只能依据给定的技术成果库资料回答参观者的问题;"
    "资料中没有的信息要明确说明'该资料未覆盖',"
    "禁止编造展台编号、专家姓名或性能指标。"
)

_GENERIC_MOCK_REPLY = (
    "(演示模式)欢迎咨询展会技术成果!我可以根据成果库介绍技术、"
    "展台与专家信息。接入真实大模型后,回答会更自然流畅。"
)


def _mock_reply(tech) -> str:
    if not tech:
        return _GENERIC_MOCK_REPLY
    scenarios = tech["scenarios"].rstrip("。")
    return (
        f"(演示模式)关于「{tech['name']}」:{tech['summary']}"
        f"适用场景:{scenarios}。"
        "接入真实大模型后,我可以基于已审核资料继续回答。"
    )


def _system_prompt(tech, experts) -> str:
    parts = [_FACT_BOUNDARY]
    if tech:
        parts.append("当前话题的技术资料:\n" + json.dumps(tech, ensure_ascii=False))
        if experts:
            parts.append("该展台可交流的专家:\n" + json.dumps(experts, ensure_ascii=False))
    return "\n\n".join(parts)


async def chat_reply(messages: list[dict], tech_id: str | None, lib: dict) -> str:
    tech = get_tech(lib, tech_id) if tech_id else None
    experts = experts_by_booth(lib, tech["booth_id"]) if tech else []
    if settings.mock_ai:
        return _mock_reply(tech)
    prompt_messages = [{"role": "system", "content": _system_prompt(tech, experts)}] + messages
    return await chat_text(prompt_messages, "")
