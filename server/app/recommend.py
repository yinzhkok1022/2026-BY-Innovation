"""AI 推荐编排:粗排候选 → LLM 精选(可 MOCK)→ 结构化字段由库重建。

红线(方案第 7 节):LLM 输出只贡献"选哪些技术"与推荐理由文案;
展台编号、部门、专家等结构化事实一律读自 data/ JSON 库。
候选集之外的 tech_id(LLM 幻觉)一律丢弃。
"""

import json

import httpx

from app.config import settings
from app.data_store import get_booth
from app.llm import LLMError, complete_json
from app.metrics import bump_search

_NO_MATCH_MESSAGE = "未找到与该需求匹配的技术成果,可以换个说法描述,或点击热门标签浏览已有成果。"

_SYSTEM_PROMPT = (
    "你是展会技术推荐助手。输入包含:参观者的需求描述,以及一份候选技术列表(JSON 数组,"
    "每项含 id/name/field/tags/summary/problems/scenarios/advantages)。规则:\n"
    "1. 只准从候选列表中选择技术 id,禁止返回列表之外的任何 id;\n"
    "2. 推荐理由只准引用候选列表中的字段事实(problems/scenarios/advantages),"
    "禁止编造性能指标、展台编号或人名;\n"
    "3. 没有合适的技术时 tech_ids 返回空数组;\n"
    "4. 最多推荐 3 项,按匹配程度从高到低排序。\n"
    '输出 JSON:{"tech_ids": ["T001"], "reasons": {"T001": "推荐理由"}}'
)


def _coarse_candidates(query: str, lib: dict, limit: int = 8) -> list[dict]:
    """子串命中与标签重合计分,取分值大于 0 的前 limit 条。"""
    q = query.strip()
    q_lower = q.lower()
    grams = [q_lower[i:i + 2] for i in range(len(q_lower) - 1)] if len(q_lower) >= 2 else []
    scored = []
    for tech in lib["techs"]:
        text = " ".join(
            [tech["name"], tech["field"], " ".join(tech["tags"]),
             tech["summary"], tech["problems"], tech["scenarios"]]
        ).lower()
        score = sum(3 for tag in tech["tags"] if tag and tag in q)
        if tech["name"] in q:
            score += 4
        if q_lower in text:
            score += 2
        gram_hits = sum(1 for g in grams if g in text)
        score += min(gram_hits, 5)
        if score > 0:
            scored.append((score, tech))
    scored.sort(key=lambda item: -item[0])
    return [tech for _, tech in scored[:limit]]


def _build_card(query: str, rank: int, tech: dict, lib: dict, reason: str | None) -> dict:
    booth = get_booth(lib, tech["booth_id"])
    return {
        "rank": rank,
        "tech_id": tech["id"],
        "name": tech["name"],
        "tags": tech["tags"],
        "summary": tech["summary"],
        "reason": reason or f"与「{query}」在{tech['field']}方向相关:{tech['problems'][:40]}",
        "booth_id": tech["booth_id"],
        "booth_name": booth["name"] if booth else "",
        "department": tech["department"],
    }


def _mock_reason(query: str, tech: dict) -> str:
    return f"与「{query}」在{tech['field']}方向相关:{tech['problems'][:40]}"


def _user_prompt(query: str, candidates: list[dict]) -> str:
    brief_fields = ("id", "name", "field", "tags", "summary", "problems", "scenarios", "advantages")
    brief = [{k: tech[k] for k in brief_fields} for tech in candidates]
    return f"参观者需求:{query}\n候选技术列表:\n{json.dumps(brief, ensure_ascii=False)}"


async def recommend(query: str, lib: dict) -> dict:
    # 业务层守卫:空查询(含纯空格)直接拒答,堵住绕过 Pydantic 校验的调用面
    if not query.strip():
        return {"query": query, "message": _NO_MATCH_MESSAGE, "cards": []}

    bump_search()
    candidates = _coarse_candidates(query, lib)
    if not candidates:
        return {"query": query, "message": _NO_MATCH_MESSAGE, "cards": []}

    if settings.mock_ai:
        cards = [
            _build_card(query, rank, tech, lib, _mock_reason(query, tech))
            for rank, tech in enumerate(candidates[:3], start=1)
        ]
        return {"query": query, "message": None, "cards": cards}

    try:
        result = await complete_json(_SYSTEM_PROMPT, _user_prompt(query, candidates), {})
    except (LLMError, ValueError, httpx.HTTPError):
        # 网关抖动/畸形响应时降级为粗排 top3,不让用户拿到 500
        cards = [
            _build_card(query, rank, tech, lib, _mock_reason(query, tech))
            for rank, tech in enumerate(candidates[:3], start=1)
        ]
        return {"query": query, "message": "AI 精选暂时不可用,以下为按相关度的粗排结果", "cards": cards}

    candidate_rank = {tech["id"]: rank for rank, tech in enumerate(candidates)}
    raw_ids = result.get("tech_ids")
    raw_ids = raw_ids if isinstance(raw_ids, list) else []
    # 幻觉防御:候选集之外的 id 一律丢弃;去重后按 LLM 给出的顺序截断 top3
    chosen_ids = [
        tid for tid in dict.fromkeys(
            tid for tid in raw_ids if isinstance(tid, str) and tid in candidate_rank
        )
    ][:3]
    reasons = result.get("reasons")
    reasons = reasons if isinstance(reasons, dict) else {}
    if not chosen_ids:
        return {"query": query, "message": _NO_MATCH_MESSAGE, "cards": []}

    tech_by_id = {tech["id"]: tech for tech in candidates}
    cards = [
        _build_card(query, rank, tech_by_id[tid], lib, _reason_text(reasons, tid))
        for rank, tid in enumerate(chosen_ids, start=1)
    ]
    return {"query": query, "message": None, "cards": cards}


def _reason_text(reasons: dict, tid: str) -> str | None:
    reason = reasons.get(tid)
    return reason if isinstance(reason, str) else None
