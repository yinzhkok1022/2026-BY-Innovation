"""技术详情接口:技术 + 展台 + 专家 + 建议交流问题。"""

from fastapi import APIRouter, HTTPException

from app.data_store import experts_by_booth, get_booth, get_tech, load_library
from app.zones import normalize_booth_zone

router = APIRouter()

_QUESTION_TEMPLATE = [
    "{scenario_head}场景下如何落地?",
    "与传统方案相比核心优势是什么?",
    "已有的落地案例效果如何?",
]


def _first_sentence(text: str) -> str:
    head = (text or "").split("。", 1)[0]
    return head.rstrip(",,、;;: ")


def suggested_questions(tech: dict) -> list:
    scenario_head = _first_sentence(tech.get("scenarios", ""))
    if scenario_head:
        return [
            template.format(scenario_head=scenario_head)
            for template in _QUESTION_TEMPLATE
        ]
    problem_head = _first_sentence(tech.get("problems", ""))[:24]
    q1 = f"如何解决「{problem_head}」这类业务问题?" if problem_head else "这项技术主要解决哪些业务问题?"
    q2 = "目前在各部门的复制与推广情况如何?" if tech.get("promotion") else "这项技术的推荐亮点与核心优势是什么?"
    q3 = "如果要跨部门合作,具体有哪些合作方式?" if tech.get("cooperation_mode") else "如何联系团队推进技术合作与落地?"
    return [q1, q2, q3]


@router.get("/api/techs/{tech_id}")
def tech_detail(tech_id: str):
    lib = load_library()
    tech = get_tech(lib, tech_id)
    if tech is None:
        raise HTTPException(status_code=404, detail="技术成果不存在")
    booth = get_booth(lib, tech["booth_id"])
    if booth is not None:
        booth_techs = [t for t in lib["techs"] if t["booth_id"] == booth["id"]]
        zone, sub_zone = normalize_booth_zone(booth, booth_techs)
        booth = {**booth, "zone": zone, "sub_zone": sub_zone}
    return {
        "tech": tech,
        "booth": booth,
        "experts": experts_by_booth(lib, tech["booth_id"]),
        "suggested_questions": suggested_questions(tech),
    }
