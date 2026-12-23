"""PPT 技术导入:支持单成果 .pptx 与多页合集/一页一技术 .pptx 自动拆分。

抽取策略(混合):
1. 离线规则启发式:提取文本框、表格与组合图形文字(封面标题→名称,页标题关键词归桶);
2. 真实模式下(MOCK_AI=false):
   - 若幻灯片含有效内嵌图片且配置了独立视觉模型(VISION_MODEL),将文本与压缩后的内嵌图片
     通过 OpenAI 多模态协议交由视觉模型归纳字段;
   - 未配置视觉模型、无有效图片或视觉模型失败时,自动回落主文本 LLM 抽取;
   - LLM 均不可用时回落规则结果。
3. 支持自动拆分(auto)、每页一项技术(per_page)与整份单项(single)三种模式;
   LLM 输出仅作表单预填值,管理员确认后才入库;展台编号/技术编号永不自动生成。
"""

import asyncio
import base64
import copy
import hashlib
import io
import logging
import re
from collections import Counter
from difflib import SequenceMatcher
from pathlib import Path

from PIL import Image, UnidentifiedImageError
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE

from app.config import settings
from app.llm import complete_json, timeout_budget
from app.runtime_config import effective_vision_connection

logger = logging.getLogger("app.ppt_importer")

# PPT 解析前端超时为 180s;单成果预算 75s,多成果合集总预算 165s(最多 3 路并发)
_PPT_LLM_TOTAL_TIMEOUT = 75.0
_PPT_VISION_TOTAL_TIMEOUT = 55.0
_PPT_VISION_ATTEMPT_TIMEOUT = 45.0
_PPT_TEXT_ATTEMPT_TIMEOUT = 18.0
_PPT_COLLECTION_TOTAL_TIMEOUT = 165.0
_MAX_PPT_LLM_CONCURRENCY = 3
_PPT_PAGE_NUM_RE = re.compile(
    r"^(?:[-—·\s]*\d{1,3}[-—·\s]*|第\s*\d{1,3}\s*页|\d{1,3}\s*/\s*\d{1,3}|p\.?\s*\d{1,3})$",
    re.IGNORECASE,
)

# 页标题或正文首段命中即整页归入该字段
_KEYWORD_BUCKETS = (
    (("简介", "概述", "背景"), "summary"),
    (("核心技术", "关键技术", "技术原理"), "core_tech"),
    (("问题", "痛点", "挑战"), "problems"),
    (("应用场景", "场景", "应用"), "scenarios"),
    (("优势", "亮点", "价值"), "advantages"),
    (("案例", "成效", "效果", "落地"), "cases"),
)

TECH_FIELDS = (
    "id", "name", "department", "field", "summary", "core_tech",
    "problems", "scenarios", "advantages", "cases", "booth_id",
    "zone", "sub_zone",
    "contributor", "onsite_experts", "promotion", "recommend_reason", "tech_demands", "cooperation_mode",
)

_MAX_LLM_TEXT_CHARS = 8000
_MAX_VISION_IMAGES = 8
_MIN_IMAGE_EDGE = 120
_MIN_IMAGE_AREA = 25_000
_MAX_IMAGE_EDGE = 1024
_REPEAT_DECOR_SLIDE_THRESHOLD = 3

_SYSTEM_PROMPT = (
    "你是展会技术成果整理助手。根据幻灯片文本抽取技术卡片字段,只输出 JSON 对象,"
    "字段: name、department、field、summary、core_tech、problems、scenarios、"
    "advantages、cases。值一律来自幻灯片原文,禁止编造;无法确定的字段输出空字符串。"
)

_VISION_SYSTEM_PROMPT = (
    "你是展会技术成果整理助手。请综合阅读幻灯片的文本与内嵌图片(包含架构图、流程图、"
    "表格截图、成效数据图、海报图片中的文字与图表信息),抽取技术卡片字段,只输出 JSON 对象,"
    "字段: name、department、field、summary、core_tech、problems、scenarios、"
    "advantages、cases、image_captions。"
    "其中 image_captions 为可选对象,键为图片序号字符串(\"1\"、\"2\"...),值为不超过80字的图注"
    "(概括架构、流程或图表核心信息)。值一律来自幻灯片原文或图片内容,禁止编造;无法确定的字段输出空字符串。"
)


def _is_title_placeholder(shape) -> bool:
    # 注意:slide.shapes.title 每次访问返回新对象,不能做 identity 比较
    return shape.is_placeholder and shape.placeholder_format.idx == 0


def _iter_shapes(shapes):
    """深度遍历幻灯片形状,展开组合图形(GROUP)以防遗漏文字与图片。"""
    for shape in shapes:
        if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
            yield from _iter_shapes(shape.shapes)
        else:
            yield shape


def _extract_table_lines(table) -> list[str]:
    lines: list[str] = []
    for row in table.rows:
        cells: list[str] = []
        for cell in row.cells:
            text = " ".join(
                p.text.strip()
                for p in cell.text_frame.paragraphs
                if p.text and p.text.strip()
            )
            # 合并单元格在同一行会重复返回相同文本,相邻去重
            if text and (not cells or cells[-1] != text):
                cells.append(text)
        if cells:
            lines.append(" | ".join(cells))
    return lines


def _extract_image_blob(shape) -> bytes | None:
    """安全提取图片形状的二进制内容;非图片或空占位符返回 None。"""
    if shape.shape_type != MSO_SHAPE_TYPE.PICTURE and not shape.is_placeholder:
        return None
    try:
        image = shape.image
    except (AttributeError, ValueError):
        return None
    return image.blob if image is not None else None


def _encode_vision_image(blob: bytes) -> dict | None:
    """解码、过滤小图标并压缩缩放为 JPEG data URL;不支持的格式(如 WMF/EMF)安全跳过。"""
    try:
        with Image.open(io.BytesIO(blob)) as raw:
            width, height = raw.size
            if width < _MIN_IMAGE_EDGE or height < _MIN_IMAGE_EDGE:
                return None
            area = width * height
            if area < _MIN_IMAGE_AREA:
                return None
            # 透明背景铺白底后转 RGB,再按长边等比缩放
            if raw.mode in ("RGBA", "LA") or (raw.mode == "P" and "transparency" in raw.info):
                rgba = raw.convert("RGBA")
                canvas = Image.new("RGB", rgba.size, (255, 255, 255))
                canvas.paste(rgba, mask=rgba.split()[-1])
                img = canvas
            else:
                img = raw.convert("RGB")
            if max(img.size) > _MAX_IMAGE_EDGE:
                img.thumbnail((_MAX_IMAGE_EDGE, _MAX_IMAGE_EDGE), Image.Resampling.LANCZOS)
            out = io.BytesIO()
            img.save(out, format="JPEG", quality=82, optimize=True)
            jpeg_bytes = out.getvalue()
            b64 = base64.b64encode(jpeg_bytes).decode("ascii")
            return {
                "data_url": f"data:image/jpeg;base64,{b64}",
                "jpeg_bytes": jpeg_bytes,
                "width": width,
                "height": height,
                "area": area,
                "digest": hashlib.sha256(blob).hexdigest()[:16],
            }
    except (UnidentifiedImageError, OSError, ValueError):
        return None


def _remove_document_decor_images(slides: list[dict]) -> None:
    """整份 PPT 跨页去重并剔除反复出现的母版装饰图(不做 8 张上限裁剪，供合集拆分前使用)。"""
    slide_appearances: Counter[str] = Counter()
    for slide in slides:
        unique_digests = {img["digest"] for img in slide["images"]}
        for digest in unique_digests:
            slide_appearances[digest] += 1

    decor_digests = {
        digest
        for digest, count in slide_appearances.items()
        if count >= _REPEAT_DECOR_SLIDE_THRESHOLD
    }
    for slide in slides:
        seen_in_slide: set[str] = set()
        filtered = []
        for img in slide["images"]:
            digest = img["digest"]
            if digest in decor_digests or digest in seen_in_slide:
                continue
            seen_in_slide.add(digest)
            filtered.append(img)
        slide["images"] = filtered


def _select_slide_images(slides: list[dict]) -> None:
    """跨页去重、剔除反复出现的母版装饰图,并将有效图片限制在 _MAX_VISION_IMAGES 张以内。"""
    slide_appearances: Counter[str] = Counter()
    for slide in slides:
        unique_digests = {img["digest"] for img in slide["images"]}
        for digest in unique_digests:
            slide_appearances[digest] += 1

    decor_digests = {
        digest
        for digest, count in slide_appearances.items()
        if count >= _REPEAT_DECOR_SLIDE_THRESHOLD
    }

    seen: set[str] = set()
    kept: list[tuple[int, int, dict]] = []
    for slide_idx, slide in enumerate(slides):
        filtered = []
        for img_idx, img in enumerate(slide["images"]):
            digest = img["digest"]
            if digest in decor_digests or digest in seen:
                continue
            seen.add(digest)
            filtered.append(img)
            kept.append((slide_idx, img_idx, img))
        slide["images"] = filtered

    if len(kept) <= _MAX_VISION_IMAGES:
        return

    # 超出张数上限时优先保留像素面积更大的内容图(如架构图/数据截图),仍保持原始页序
    top_keys = {
        (slide_idx, img_idx)
        for slide_idx, img_idx, _ in sorted(
            kept, key=lambda item: (-item[2]["area"], item[0], item[1])
        )[:_MAX_VISION_IMAGES]
    }
    for slide_idx, slide in enumerate(slides):
        slide["images"] = [
            img for img_idx, img in enumerate(slide["images"])
            if (slide_idx, img_idx) in top_keys
        ]


def _pick_fallback_slide_title(candidates: list[tuple[int, float, str]]) -> str:
    """无标题占位符时,从自由文本框中挑选顶部/字号最大的简短标题行(跳过纯页码与行内键值)。"""
    valid = []
    for order, top, line in candidates:
        cleaned = line.strip()
        if not (2 <= len(cleaned) <= 60):
            continue
        if _PPT_PAGE_NUM_RE.fullmatch(cleaned):
            continue
        if _match_inline_bucket(cleaned) is not None:
            continue
        valid.append((top, order, cleaned))
    if not valid:
        return ""
    valid.sort(key=lambda item: (item[0], item[1]))
    return valid[0][2]


def extract_slides(content: bytes, *, apply_image_limit: bool = True) -> list[dict]:
    """逐页读取标题、正文(含表格与组合图形)及有效内嵌图片;空页/无标题页原样保留。"""
    prs = Presentation(io.BytesIO(content))
    slides = []
    for no, slide in enumerate(prs.slides, start=1):
        title = ""
        texts: list[str] = []
        images: list[dict] = []
        textbox_candidates: list[tuple[int, float, str]] = []
        for order, shape in enumerate(_iter_shapes(slide.shapes)):
            if shape.has_text_frame:
                lines = [
                    p.text.strip()
                    for p in shape.text_frame.paragraphs
                    if p.text and p.text.strip()
                ]
                if _is_title_placeholder(shape) and not title:
                    title = " ".join(lines)
                else:
                    texts.extend(lines)
                    if lines and not shape.has_table:
                        top_val = float(getattr(shape, "top", 0) or 0)
                        textbox_candidates.append((order, top_val, lines[0]))
            if shape.has_table:
                texts.extend(_extract_table_lines(shape.table))
            blob = _extract_image_blob(shape)
            if blob is not None:
                encoded = _encode_vision_image(blob)
                if encoded is not None:
                    images.append(encoded)
        if not title and textbox_candidates:
            fallback_title = _pick_fallback_slide_title(textbox_candidates)
            if fallback_title:
                title = fallback_title
                try:
                    texts.remove(fallback_title)
                except ValueError:
                    pass
        for img in images:
            img["slide_no"] = no
            img["slide_title"] = title
        slides.append({"no": no, "title": title, "texts": texts, "images": images})
    if apply_image_limit:
        _select_slide_images(slides)
    else:
        _remove_document_decor_images(slides)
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


def _match_inline_bucket(line: str) -> tuple[str, str] | None:
    """识别单页卡片中类似「核心技术：xxx」「应用场景: xxx」的行内标签。"""
    m = re.match(r"^\s*([^:：\n]{2,12})\s*[:：]\s*(.+)$", line)
    if not m:
        return None
    label, value = m.group(1).strip(), m.group(2).strip()
    if not value:
        return None
    for keywords, field in _KEYWORD_BUCKETS:
        if any(keyword in label for keyword in keywords):
            return field, value
    return None


def rule_extract(slides: list[dict]) -> dict:
    """离线启发式:封面标题→名称,封面文本找部门,页标题关键词归桶(亦支持单页行内标签)。"""
    fields = {field: "" for field in TECH_FIELDS}
    cover = slides[0] if slides else {"title": "", "texts": []}
    fields["name"] = cover["title"]

    buckets: dict[str, list[str]] = {field: [] for _, field in _KEYWORD_BUCKETS}
    cover_body = []
    for line in cover["texts"]:
        # 部门名常见形态:以「部」结尾(智能制造部)或含 部门/单位 标签
        if not fields["department"] and (
            line.endswith("部") or "部门" in line or "单位" in line
        ):
            fields["department"] = _clean_department(line)
            continue
        inline = _match_inline_bucket(line)
        if inline is not None:
            field_name, value = inline
            buckets[field_name].append(value)
            continue
        cover_body.append(line)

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


def _normalize_llm_fields(result: dict) -> dict | None:
    if not isinstance(result, dict):
        return None
    fields = {key: str(result.get(key) or "") for key in TECH_FIELDS}
    fields["booth_id"] = ""  # 展台编号永不自动生成
    fields["id"] = ""  # 技术编号由管理员分配
    fields["zone"] = ""  # 展区与分类由管理员确认
    fields["sub_zone"] = ""
    return fields


def _slides_to_text(slides: list[dict]) -> str:
    return "\n".join(
        f"[第{s['no']}页] {s['title']}" + ("\n" + "\n".join(s["texts"]) if s["texts"] else "")
        for s in slides
    )[:_MAX_LLM_TEXT_CHARS]


def _build_vision_content(slides: list[dict]) -> list[dict]:
    """构造 OpenAI 多模态 content 数组:逐页穿插页面文本与带序号的内嵌图片。"""
    blocks: list[dict] = []
    budget = _MAX_LLM_TEXT_CHARS
    img_seq = 0
    for slide in slides:
        header = f"[第{slide['no']}页] {slide['title']}"
        body = "\n".join(slide["texts"])
        page_text = f"{header}\n{body}" if body else header
        if budget > 0 and page_text:
            clipped = page_text[:budget]
            budget -= len(clipped)
            blocks.append({"type": "text", "text": clipped})
        for img in slide.get("images") or []:
            img_seq += 1
            loc = (
                f"[图片{img_seq}｜第{slide['no']}页：{slide['title']}]"
                if slide["title"]
                else f"[图片{img_seq}｜第{slide['no']}页]"
            )
            blocks.append({"type": "text", "text": loc})
            blocks.append({"type": "image_url", "image_url": {"url": img["data_url"]}})
    if not blocks:
        blocks.append({"type": "text", "text": "(空幻灯片)"})
    return blocks


def _extract_image_captions(result: dict, total_images: int) -> dict[int, str]:
    raw = result.get("image_captions") if isinstance(result, dict) else None
    if not isinstance(raw, dict):
        return {}
    captions: dict[int, str] = {}
    for key, val in raw.items():
        if not isinstance(val, str) or not val.strip():
            continue
        try:
            seq = int(str(key).strip())
        except ValueError:
            continue
        if 1 <= seq <= total_images:
            captions[seq] = val.strip()[:300]
    return captions


async def llm_extract(slides: list[dict]) -> dict | None:
    """真实 LLM 模式下纯文本归纳字段;MOCK 模式或任何失败都返回 None 回落规则结果。"""
    if settings.mock_ai:
        return None
    text = _slides_to_text(slides)
    try:
        result = await complete_json(_SYSTEM_PROMPT, text, {})
    except Exception:  # noqa: BLE001 — LLM 不可用时静默回落规则抽取
        return None
    return _normalize_llm_fields(result)


async def _vision_extract_raw(
    slides: list[dict],
    vision_cfg: dict,
) -> tuple[dict | None, dict[int, str]]:
    """使用独立视觉模型解析含图片幻灯片，同时提取字段与图片图注。"""
    if settings.mock_ai:
        return None, {}
    if not (vision_cfg.get("base_url") and vision_cfg.get("api_key") and vision_cfg.get("model")):
        return None, {}
    total_images = sum(len(s.get("images") or []) for s in slides)
    content_blocks = _build_vision_content(slides)
    try:
        result = await complete_json(
            _VISION_SYSTEM_PROMPT,
            content_blocks,
            {},
            base_url=vision_cfg["base_url"],
            api_key=vision_cfg["api_key"],
            model=vision_cfg["model"],
        )
    except Exception:  # noqa: BLE001 — 视觉模型不可用时回落主文本模型/规则
        logger.warning("PPT 视觉模型解析失败,将回落纯文本模型或规则抽取", exc_info=True)
        return None, {}
    return _normalize_llm_fields(result), _extract_image_captions(result, total_images)


async def vision_extract(slides: list[dict], vision_cfg: dict) -> dict | None:
    """使用独立视觉模型解析含图片幻灯片;任何失败返回 None 供上层回落纯文本/规则。"""
    fields, _ = await _vision_extract_raw(slides, vision_cfg)
    return fields


def _merge_fields(base: dict, override: dict) -> dict:
    merged = dict(base)
    for key, value in override.items():
        if value:
            merged[key] = value
    return merged


def _collect_images(slides: list[dict], captions_by_seq: dict[int, str] | None = None) -> list[dict]:
    collected: list[dict] = []
    seq = 0
    for slide in slides:
        for img in slide.get("images") or []:
            seq += 1
            slide_no = int(img.get("slide_no") or slide["no"])
            slide_title = str(img.get("slide_title") or slide.get("title") or "").strip()
            caption = (
                (captions_by_seq or {}).get(seq, "").strip()
                or slide_title
                or f"第{slide_no}页图示"
            )
            collected.append({
                "jpeg_bytes": img["jpeg_bytes"],
                "digest": img["digest"],
                "width": img["width"],
                "height": img["height"],
                "slide_no": slide_no,
                "slide_title": slide_title,
                "caption": caption[:300],
            })
    return collected


def _normalize_title(text: str) -> str:
    return re.sub(r"[\s\-_—·:：,，.。/\\()（）【】\[\]「」]+", "", text or "").lower()


def match_existing_tech(
    lib: dict | None,
    filename: str = "",
    extracted_name: str = "",
    extracted_dept: str = "",
) -> dict | None:
    """根据文件名/标题中的编号及成果名称相似度自动匹配库内已有技术成果。"""
    techs = (lib or {}).get("techs") or []
    if not techs:
        return None

    stem = Path(filename).stem if filename else ""
    probes_id = [p for p in (stem, extracted_name) if p]

    # 1. 技术编号精确命中（优先长编号，避免短编号误命中）
    for tech in sorted(techs, key=lambda t: -len(str(t.get("id") or ""))):
        tid = str(tech.get("id") or "").strip()
        if not tid:
            continue
        if len(tid) == 1 and tid.isdigit():
            matched = stem.strip().lower() == tid.lower()
        else:
            pattern = re.compile(rf"(?<![A-Za-z0-9]){re.escape(tid)}(?![A-Za-z0-9])", re.IGNORECASE)
            matched = any(pattern.search(p) for p in probes_id)
        if matched:
            return {
                "tech_id": tid,
                "tech_name": tech.get("name", ""),
                "department": tech.get("department", ""),
                "booth_id": tech.get("booth_id", ""),
                "confidence": "high",
                "score": 1.0,
                "reason": "按编号精确匹配",
            }

    # 2. 成果名称 / 文件名相似度匹配
    name_probes = [_normalize_title(p) for p in (extracted_name, stem)]
    name_probes = [p for p in name_probes if p]
    if not name_probes:
        return None

    best_tech = None
    best_score = 0.0
    dept_clean = (extracted_dept or "").strip()

    for tech in techs:
        t_norm = _normalize_title(tech.get("name", ""))
        if not t_norm:
            continue
        sim = 0.0
        for probe in name_probes:
            if probe == t_norm:
                cand_score = 1.0
            elif min(len(probe), len(t_norm)) >= 4 and (probe in t_norm or t_norm in probe):
                cand_score = 0.85 + 0.14 * (min(len(probe), len(t_norm)) / max(len(probe), len(t_norm)))
            else:
                cand_score = SequenceMatcher(None, probe, t_norm).ratio()
            if cand_score > sim:
                sim = cand_score
        if dept_clean and (tech.get("department") or "").strip() == dept_clean:
            sim = min(1.0, sim + 0.05)
        if sim > best_score:
            best_score = sim
            best_tech = tech

    if best_tech is not None and best_score >= 0.60:
        return {
            "tech_id": best_tech["id"],
            "tech_name": best_tech.get("name", ""),
            "department": best_tech.get("department", ""),
            "booth_id": best_tech.get("booth_id", ""),
            "confidence": "high" if best_score >= 0.85 else "medium",
            "score": round(best_score, 3),
            "reason": "按成果名称匹配",
        }
    return None


async def _parse_slides_internal(
    slides: list[dict],
    *,
    llm_total_timeout: float = _PPT_LLM_TOTAL_TIMEOUT,
    vision_total_timeout: float = _PPT_VISION_TOTAL_TIMEOUT,
    vision_attempt_timeout: float = _PPT_VISION_ATTEMPT_TIMEOUT,
    text_attempt_timeout: float = _PPT_TEXT_ATTEMPT_TIMEOUT,
) -> tuple[dict, dict, list[dict]]:
    fields = rule_extract(slides)
    image_count = sum(len(s.get("images") or []) for s in slides)
    vision_cfg = effective_vision_connection()
    vision_configured = bool(
        vision_cfg and vision_cfg["base_url"] and vision_cfg["api_key"] and vision_cfg["model"]
    )
    meta = {
        "mode": "mock_rule",
        "image_count": image_count,
        "vision_configured": vision_configured,
    }
    if settings.mock_ai:
        return fields, meta, _collect_images(slides)

    with timeout_budget(llm_total_timeout):
        if image_count > 0 and vision_configured:
            with timeout_budget(
                vision_total_timeout,
                attempt_seconds=vision_attempt_timeout,
            ):
                vision_fields, captions_by_seq = await _vision_extract_raw(slides, vision_cfg)
            if vision_fields:
                meta["mode"] = "vision_llm"
                return _merge_fields(fields, vision_fields), meta, _collect_images(slides, captions_by_seq)

        with timeout_budget(
            llm_total_timeout,
            attempt_seconds=text_attempt_timeout,
        ):
            llm_fields = await llm_extract(slides)
        if llm_fields:
            meta["mode"] = "text_llm"
            return _merge_fields(fields, llm_fields), meta, _collect_images(slides)

    meta["mode"] = "rule_fallback"
    return fields, meta, _collect_images(slides)


async def _parse_ppt_internal(content: bytes) -> tuple[dict, dict, list[dict]]:
    slides = await asyncio.to_thread(extract_slides, content)
    return await _parse_slides_internal(slides)


async def parse_ppt_with_meta(content: bytes) -> tuple[dict, dict]:
    """解析 PPT 并返回 (fields, meta):优先视觉模型(有图且已配置)→ 主文本模型 → 规则打底。"""
    fields, meta, _ = await _parse_ppt_internal(content)
    return fields, meta


async def parse_ppt_bundles(
    content: bytes,
    filename: str = "",
    lib: dict | None = None,
    split_mode: str = "auto",
) -> list[dict]:
    """解析 PPT(单成果或合集/一页一技术),返回 1~N 项抽取包供路由层暂存图片与校验。"""
    from app.pdf_importer import _format_page_range, split_document_pages

    slides = await asyncio.to_thread(extract_slides, content, apply_image_limit=False)
    groups, fallback_dept = await split_document_pages(
        slides,
        (),
        split_mode=split_mode,
        lib=lib,
    )
    if not groups:
        groups = [(slides, _format_page_range(slides))]

    is_multi = len(groups) > 1
    sem = asyncio.Semaphore(_MAX_PPT_LLM_CONCURRENCY)

    async def _process_group(group_slides: list[dict], page_range: str) -> dict:
        slides_copy = copy.deepcopy(group_slides)
        _select_slide_images(slides_copy)

        async with sem:
            fields, meta, images = await _parse_slides_internal(slides_copy)

        if fallback_dept and not fields.get("department"):
            fields["department"] = fallback_dept

        meta = {
            **meta,
            "source_type": "pptx",
            "page_range": page_range,
            "page_count": len(group_slides),
            "total_ppt_pages": len(slides),
            "split_count": len(groups),
        }
        match = match_existing_tech(
            lib,
            filename="" if is_multi else filename,
            extracted_name=fields.get("name", ""),
            extracted_dept=fields.get("department", ""),
        )
        return {
            "fields": fields,
            "meta": meta,
            "images": images,
            "match": match,
            "page_range": page_range if is_multi else "",
        }

    if settings.mock_ai or not is_multi:
        return [await _process_group(g_slides, p_range) for g_slides, p_range in groups]

    with timeout_budget(_PPT_COLLECTION_TOTAL_TIMEOUT):
        tasks = [_process_group(g_slides, p_range) for g_slides, p_range in groups]
        return list(await asyncio.gather(*tasks))


async def parse_ppt_bundle(
    content: bytes,
    filename: str = "",
    lib: dict | None = None,
) -> tuple[dict, dict, list[dict], dict | None]:
    """解析单项 PPT 并返回 (fields, meta, images, match) 供兼容调用方使用。"""
    fields, meta, images = await _parse_ppt_internal(content)
    match = match_existing_tech(
        lib,
        filename=filename,
        extracted_name=fields.get("name", ""),
        extracted_dept=fields.get("department", ""),
    )
    return fields, meta, images, match


async def parse_ppt(content: bytes) -> dict:
    """规则抽取打底,视觉/文本 LLM 非空字段优先覆盖,缺省字段补空值。"""
    fields, _ = await parse_ppt_with_meta(content)
    return fields
