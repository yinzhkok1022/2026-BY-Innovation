"""PPT 技术导入:每个 .pptx 对应一项技术成果。

抽取策略(混合):先离线规则启发式(封面标题→名称,页标题关键词归桶);
配置了真实 LLM(MOCK_AI=false)时再用 llm.complete_json 归纳字段,
失败自动回落规则结果。LLM 输出仅作表单预填值,管理员确认后才入库,
展台编号/技术编号永不自动生成。
"""

import io

from pptx import Presentation

from app.config import settings
from app.llm import complete_json

# 页标题或正文首段命中即整页归入该字段
_KEYWORD_BUCKETS = (
    (("简介", "概述", "背景"), "summary"),
    (("核心技术", "关键技术", "技术原理"), "core_tech"),
    (("问题", "痛点", "挑战"), "problems"),
    (("应用场景", "场景", "应用"), "scenarios"),
    (("优势", "亮点", "价值"), "advantages"),
    (("案例", "成效", "效果", "落地"), "cases"),
)

TECH_FIELDS = ("id", "name", "department", "field", "summary", "core_tech",
               "problems", "scenarios", "advantages", "cases", "booth_id")

_MAX_LLM_TEXT_CHARS = 8000

_SYSTEM_PROMPT = (
    "你是展会技术成果整理助手。根据幻灯片文本抽取技术卡片字段,只输出 JSON 对象,"
    "字段: name、department、field、summary、core_tech、problems、scenarios、"
    "advantages、cases。值一律来自幻灯片原文,禁止编造;无法确定的字段输出空字符串。"
)


def _is_title_placeholder(shape) -> bool:
    # 注意:slide.shapes.title 每次访问返回新对象,不能做 identity 比较
    return shape.is_placeholder and shape.placeholder_format.idx == 0


def extract_slides(content: bytes) -> list[dict]:
    """逐页读取标题与正文文本;空页/无标题页原样保留。"""
    prs = Presentation(io.BytesIO(content))
    slides = []
    for no, slide in enumerate(prs.slides, start=1):
        title = ""
        texts = []
        for shape in slide.shapes:
            if not shape.has_text_frame:
                continue
            lines = [
                p.text.strip()
                for p in shape.text_frame.paragraphs
                if p.text and p.text.strip()
            ]
            if _is_title_placeholder(shape):
                title = " ".join(lines)
            else:
                texts.extend(lines)
        slides.append({"no": no, "title": title, "texts": texts})
    return slides


def _clean_department(line: str) -> str:
    for label in ("所属部门", "部门", "单位"):
        line = line.replace(label, "")
    return line.strip(" :：-—")


def _join(lines: list[str]) -> str:
    seen, unique = set(), []
    for line in lines:
        if line and line not in seen:
            seen.add(line)
            unique.append(line)
    return "；".join(unique)


def rule_extract(slides: list[dict]) -> dict:
    """离线启发式:封面标题→名称,封面文本找部门,页标题关键词归桶。"""
    fields = {field: "" for field in TECH_FIELDS}
    cover = slides[0] if slides else {"title": "", "texts": []}
    fields["name"] = cover["title"]

    cover_body = []
    for line in cover["texts"]:
        # 部门名常见形态:以「部」结尾(智能制造部)或含 部门/单位 标签
        if not fields["department"] and (
            line.endswith("部") or "部门" in line or "单位" in line
        ):
            fields["department"] = _clean_department(line)
        else:
            cover_body.append(line)

    buckets: dict[str, list[str]] = {field: [] for _, field in _KEYWORD_BUCKETS}
    for slide in slides[1:]:
        probe = " ".join(
            x for x in (slide["title"], *(slide["texts"][:1])) if x
        )
        if not probe:
            continue
        content_lines = slide["texts"] or ([slide["title"]] if slide["title"] else [])
        for keywords, field in _KEYWORD_BUCKETS:
            if any(keyword in probe for keyword in keywords):
                buckets[field].extend(content_lines)
                break
        else:
            buckets["summary"].extend(content_lines)

    for _, field in _KEYWORD_BUCKETS:
        fields[field] = _join(buckets[field])
    if not fields["summary"]:
        fields["summary"] = _join(cover_body)
    return fields


async def llm_extract(slides: list[dict]) -> dict | None:
    """真实 LLM 模式下归纳字段;MOCK 模式或任何失败都返回 None 回落规则结果。"""
    if settings.mock_ai:
        return None
    text = "\n".join(
        f"[第{s['no']}页] {s['title']}" + ("\n" + "\n".join(s["texts"]) if s["texts"] else "")
        for s in slides
    )[:_MAX_LLM_TEXT_CHARS]
    try:
        result = await complete_json(_SYSTEM_PROMPT, text, {})
    except Exception:  # noqa: BLE001 — LLM 不可用时静默回落规则抽取
        return None
    if not isinstance(result, dict):
        return None
    fields = {key: str(result.get(key) or "") for key in TECH_FIELDS}
    fields["booth_id"] = ""  # 展台编号永不自动生成
    fields["id"] = ""  # 技术编号由管理员分配
    return fields


async def parse_ppt(content: bytes) -> dict:
    """规则抽取打底,LLM 非空字段优先覆盖,缺省字段补空值。"""
    slides = extract_slides(content)
    fields = rule_extract(slides)
    llm_fields = await llm_extract(slides)
    if llm_fields:
        for key, value in llm_fields.items():
            if value:
                fields[key] = value
    return fields
