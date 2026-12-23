"""PDF 技术导入:支持单成果 PDF 与合集 PDF 全自动拆分为 1~N 项技术成果。

抽取策略:
1. 预检:pypdf 校验加密状态(空口令权限锁自动放行,密码锁直接拒绝)与页数上限(100页);
2. 逐页提取(pypdfium2,线程锁保护):
   - 文本与字号/位置启发式识别页标题、正文与纯页码页眉/页脚过滤;
   - 提取内嵌图片并跨整份文档剔除重复母版装饰图;
   - 双条件整页渲染:某页剔除小图/装饰图后无有效内嵌大图时,若为低文本/扫描页或
     含较多矢量绘图路径(如 PPT 导出的架构图/流程图),自动整页渲染为图片;
3. 自动拆分:
   - MOCK 离线模式:优先按 PDF 书签目录,无书签时按编号标题/一页一成果/重复封面规则拆分,
     自动跳过合集封面、总目录与致谢页,并继承合集封面的统一部门兜底;
   - 真实模式:先用主文本 LLM 结合书签与每页精简大纲一次识别成果页码分组,异常时回落规则拆分;
4. 并发抽取:最多 3 路并发复用「视觉模型 → 主文本模型 → 离线规则」链路,单项异常自动降级规则。
"""

import asyncio
import base64
import copy
import hashlib
import io
import logging
import re
import statistics
import threading
from collections import Counter

import pypdf
import pypdfium2
import pypdfium2.raw as pdfium_c
from PIL import Image, ImageStat

from app import ppt_importer
from app.config import settings
from app.llm import timeout_budget

logger = logging.getLogger("app.pdf_importer")

MAX_PDF_PAGES = 100
_LOW_TEXT_CHAR_THRESHOLD = 15
_VECTOR_DIAGRAM_PATH_THRESHOLD = 15
_RENDER_TARGET_LONG_EDGE = 1280
_MAX_PDF_LLM_CONCURRENCY = 3
_PDF_TOTAL_TIMEOUT = 165.0
_PDF_SPLIT_TIMEOUT = 25.0
_PDF_ITEM_LLM_TIMEOUT = 70.0
_PDF_ITEM_VISION_TIMEOUT = 50.0
_PDF_ITEM_VISION_ATTEMPT = 40.0
_PDF_ITEM_TEXT_ATTEMPT = 18.0
_BLANK_PAGE_STDDEV_THRESHOLD = 4.0

# PDFium 原生库非线程安全,跨请求并发解析时串行化访问
_PDFIUM_LOCK = threading.Lock()

_PAGE_NUM_RE = re.compile(
    r"^(?:[-—·\s]*\d{1,3}[-—·\s]*|第\s*\d{1,3}\s*页|\d{1,3}\s*/\s*\d{1,3}|p\.?\s*\d{1,3})$",
    re.IGNORECASE,
)
_BOILERPLATE_END_RE = re.compile(
    r"(谢谢|感谢聆听|感谢观看|致谢|敬请指导|欢迎交流|欢迎莅临|q\s*&\s*a|thank\s*you|thanks|the\s*end)",
    re.IGNORECASE,
)
_BOILERPLATE_TOC_RE = re.compile(r"^(?:目\s*录|总\s*目\s*录|contents?|agenda|议\s*程|汇报提纲)$", re.IGNORECASE)
_COLLECTION_COVER_RE = re.compile(
    r"(汇编|合集|手册|成果集|成果展示|技术展|创新展|清单|汇总|集锦|目录|案例集|白皮书)"
)
_NUMBERED_PREFIX_RE = re.compile(
    r"^(?:"
    r"(?:0?[1-9]|[1-9]\d)[\s.、:：\-—/]+|"
    r"[一二三四五六七八九十]{1,3}[\s.、:：]+|"
    r"(?:项目|成果|技术|案例|议题|方案)\s*[0-9一二三四五六七八九十]+[\s.、:：\-—]*|"
    r"[A-Za-z]{1,4}\d{2,4}[\s._\-—:：]+"
    r")"
)
_ONEPAGER_LABEL_KEYWORDS = (
    "技术简介", "核心技术", "应用场景", "技术优势", "落地案例",
    "解决的问题", "痛点", "所属部门", "展台", "技术领域", "现场专家",
)
_SECTION_ONLY_KEYWORDS = tuple(
    kw for kws, _ in ppt_importer._KEYWORD_BUCKETS for kw in kws
) + (
    "系统架构", "技术架构", "方案架构", "总体架构", "架构设计",
    "实施路径", "发展规划", "下一步", "未来展望", "总结", "结语",
    "核心指标", "性能指标", "项目背景", "建设背景", "研发背景",
)

_SPLIT_SYSTEM_PROMPT = (
    "你是展会技术成果文档结构分析助手。下面提供一份 PDF 的书签与逐页摘要，请判断该 PDF "
    "介绍的是「单一技术成果」还是「多项技术成果合集」，并输出 JSON 对象："
    '{"fallback_department": "若合集封面写明统一所属部门则填写，否则空字符串", '
    '"items": [{"start_page": 1, "end_page": 3, "title": "技术成果名称"}]}。'
    "规则：\n"
    "1. 若整份 PDF 仅介绍 1 项技术（即使含技术简介/核心技术/应用场景/落地案例等多页），items 只输出 1 条；\n"
    "2. 若为多项技术合集，请按每项技术的连续起止页码(1起始、闭区间、互不重叠)拆分；\n"
    "3. 过滤纯合集总封面、总目录页、纯章节过渡页、纯致谢/Q&A页（除非整份文档只有 1 页）；\n"
    "4. 禁止编造页码或虚构成果，仅输出 JSON。"
)


class PdfImportError(ValueError):
    """PDF 导入可预期业务异常基类。"""


class PdfEncryptedError(PdfImportError):
    """PDF 受密码保护无法解密。"""


class PdfPageLimitError(PdfImportError):
    """PDF 页数超过上限。"""


class PdfCorruptedError(PdfImportError):
    """PDF 文件损坏或无有效页面。"""


def _encode_pil_vision_image(raw: Image.Image, *, skip_blank: bool = False) -> dict | None:
    """过滤小图标(及可选空白页),铺白底转 RGB 并压缩为 JPEG data URL。"""
    width, height = raw.size
    if width < ppt_importer._MIN_IMAGE_EDGE or height < ppt_importer._MIN_IMAGE_EDGE:
        return None
    area = width * height
    if area < ppt_importer._MIN_IMAGE_AREA:
        return None
    if raw.mode in ("RGBA", "LA") or (raw.mode == "P" and "transparency" in raw.info):
        rgba = raw.convert("RGBA")
        canvas = Image.new("RGB", rgba.size, (255, 255, 255))
        canvas.paste(rgba, mask=rgba.split()[-1])
        img = canvas
    else:
        img = raw.convert("RGB")
    if skip_blank:
        stat = ImageStat.Stat(img.convert("L"))
        if stat.stddev[0] < _BLANK_PAGE_STDDEV_THRESHOLD:
            return None
    if max(img.size) > ppt_importer._MAX_IMAGE_EDGE:
        img.thumbnail(
            (ppt_importer._MAX_IMAGE_EDGE, ppt_importer._MAX_IMAGE_EDGE),
            Image.Resampling.LANCZOS,
        )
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
        "digest": hashlib.sha256(jpeg_bytes).hexdigest()[:16],
    }


def _strip_number_prefix(text: str) -> str:
    return _NUMBERED_PREFIX_RE.sub("", (text or "").strip()).strip()


def _is_section_keyword_title(title: str) -> bool:
    cleaned = _strip_number_prefix(title)
    if not cleaned:
        return False
    return any(kw in cleaned for kw in _SECTION_ONLY_KEYWORDS)


def _is_page_number_line(line: str, top_ratio: float | None = None) -> bool:
    text = line.strip()
    if not text:
        return True
    if _PAGE_NUM_RE.fullmatch(text):
        # 位于页眉/页脚边缘或纯页码形态时剔除
        if top_ratio is None or top_ratio <= 0.14 or top_ratio >= 0.86 or len(text) <= 5:
            return True
    return False


def _extract_page_lines_with_metrics(page, page_height: float) -> list[dict]:
    """借助 PDFium TextPage 提取阅读序文本行，同时采样每行字号与纵向位置。"""
    textpage = page.get_textpage()
    try:
        raw_text = textpage.get_text_range() or ""
        if not raw_text:
            return []
        char_count = textpage.count_chars()
        lines: list[dict] = []
        pos = 0
        for raw_line in raw_text.splitlines(keepends=True):
            line_len = len(raw_line)
            stripped = raw_line.strip()
            if stripped:
                sizes: list[float] = []
                tops: list[float] = []
                # 采样该行前若干非空字符获取字号与距页顶比例
                sampled = 0
                for rel_idx, ch in enumerate(raw_line):
                    if ch.isspace():
                        continue
                    char_idx = pos + rel_idx
                    if char_idx >= char_count:
                        break
                    try:
                        fsize = float(pdfium_c.FPDFText_GetFontSize(textpage.raw, char_idx))
                        if fsize > 0:
                            sizes.append(fsize)
                        _left, _bottom, _right, top = textpage.get_charbox(char_idx)
                        if page_height > 0:
                            tops.append(max(0.0, min(1.0, 1.0 - (top / page_height))))
                    except Exception:  # noqa: BLE001 — 个别畸形字符不影响整页文本
                        pass
                    sampled += 1
                    if sampled >= 6:
                        break
                font_size = statistics.median(sizes) if sizes else 0.0
                top_ratio = statistics.median(tops) if tops else 0.5
                if not _is_page_number_line(stripped, top_ratio):
                    lines.append({
                        "text": stripped,
                        "font_size": font_size,
                        "top_ratio": top_ratio,
                    })
            pos += line_len
        return lines
    finally:
        textpage.close()


def _pick_page_title_and_texts(line_items: list[dict]) -> tuple[str, list[str], float, float]:
    """结合字号与页面靠上位置挑选页标题，其余文本保留为正文。"""
    if not line_items:
        return "", [], 0.0, 0.0
    sizes = [item["font_size"] for item in line_items if item["font_size"] > 0]
    median_size = statistics.median(sizes) if sizes else 0.0
    max_size = max(sizes) if sizes else 0.0

    # 优先挑选位于页面上半区、长度适中且字号显著大于正文的标题行
    title_idx = -1
    if max_size > 0:
        best_score = -1.0
        for idx, item in enumerate(line_items):
            text = item["text"]
            fsize = item["font_size"]
            if len(text) < 2 or len(text) > 70:
                continue
            if len(line_items) > 2 and item["top_ratio"] > 0.55 and fsize < max_size * 0.95:
                continue
            is_larger = (
                (median_size > 0 and fsize >= median_size * 1.15)
                or (fsize >= 16.0 and fsize >= max_size * 0.92)
            )
            if not is_larger:
                continue
            score = fsize * 10.0 - item["top_ratio"] * 25.0 - idx * 0.5
            if score > best_score:
                best_score = score
                title_idx = idx

    # 兜底:字号无差异时取首条长度适中的非空文本行
    if title_idx < 0:
        for idx, item in enumerate(line_items):
            if 1 <= len(item["text"]) <= 70:
                title_idx = idx
                break

    if title_idx < 0:
        return "", [item["text"] for item in line_items], max_size, 0.0

    title = line_items[title_idx]["text"]
    title_font = line_items[title_idx]["font_size"]
    texts = [item["text"] for idx, item in enumerate(line_items) if idx != title_idx]
    return title, texts, max_size, title_font


def _count_content_vector_paths(page, page_width: float, page_height: float) -> int:
    """统计内容区内的非背景矢量绘图对象数，用于识别 PPT 导出的架构图/流程图/图表。"""
    page_area = max(1.0, page_width * page_height)
    count = 0
    for obj in page.get_objects(filter=[pdfium_c.FPDF_PAGEOBJ_PATH]):
        try:
            left, bottom, right, top = obj.get_bounds()
        except Exception:  # noqa: BLE001
            continue
        w = abs(right - left)
        h = abs(top - bottom)
        area = w * h
        # 排除整页底色矩形与极小噪点
        if area > page_area * 0.85:
            continue
        if max(w, h) < 4.0:
            continue
        count += 1
        if count >= _VECTOR_DIAGRAM_PATH_THRESHOLD * 3:
            break
    return count


def _extract_embedded_images_pdfium(page) -> list[dict]:
    """从 PDFium 页面对象中提取内嵌位图(自动展开 Form XObject)。"""
    images: list[dict] = []
    for obj in page.get_objects(filter=[pdfium_c.FPDF_PAGEOBJ_IMAGE]):
        try:
            px_w, px_h = obj.get_px_size()
            if px_w < ppt_importer._MIN_IMAGE_EDGE or px_h < ppt_importer._MIN_IMAGE_EDGE:
                continue
            if px_w * px_h < ppt_importer._MIN_IMAGE_AREA:
                continue
            bitmap = obj.get_bitmap(render=True)
            pil_img = bitmap.to_pil().copy()
            encoded = _encode_pil_vision_image(pil_img)
            if encoded is not None:
                encoded["source"] = "embedded"
                images.append(encoded)
        except Exception:  # noqa: BLE001 — 个别异常色彩空间/损坏图像跳过
            continue
    return images


def _extract_embedded_images_pypdf(pypdf_page) -> list[dict]:
    """当 PDFium 未能提取到内嵌图时的 pypdf 兜底抽取。"""
    images: list[dict] = []
    try:
        raw_images = list(pypdf_page.images)
    except Exception:  # noqa: BLE001
        return []
    for img_file in raw_images:
        try:
            encoded = ppt_importer._encode_vision_image(img_file.data)
            if encoded is not None:
                encoded["source"] = "embedded"
                images.append(encoded)
        except Exception:  # noqa: BLE001
            continue
    return images


def _render_page_as_image(page, page_width: float, page_height: float) -> dict | None:
    """将整页渲染为高清晰度位图并压缩编码;空白纯白页返回 None。"""
    long_edge = max(page_width, page_height, 1.0)
    scale = max(0.5, min(2.5, _RENDER_TARGET_LONG_EDGE / long_edge))
    bitmap = page.render(scale=scale)
    try:
        pil_img = bitmap.to_pil()
        encoded = _encode_pil_vision_image(pil_img, skip_blank=True)
        if encoded is not None:
            encoded["source"] = "page_render"
        return encoded
    finally:
        bitmap.close()


def _precheck_pdf(content: bytes, max_pages: int = MAX_PDF_PAGES) -> pypdf.PdfReader:
    """预检 PDF 完整性、加密状态与页数上限。"""
    try:
        reader = pypdf.PdfReader(io.BytesIO(content), strict=False)
    except Exception as exc:
        raise PdfCorruptedError("PDF 文件已损坏或格式不受支持") from exc

    if reader.is_encrypted:
        try:
            decrypted = reader.decrypt("")
        except Exception as exc:
            raise PdfEncryptedError("PDF 已加密或受密码保护，请先解除密码后再上传") from exc
        if not decrypted:
            raise PdfEncryptedError("PDF 已加密或受密码保护，请先解除密码后再上传")

    try:
        num_pages = len(reader.pages)
    except Exception as exc:
        raise PdfCorruptedError("PDF 文件已损坏或无法读取页数") from exc

    if num_pages <= 0:
        raise PdfCorruptedError("PDF 未包含有效页面")
    if num_pages > max_pages:
        raise PdfPageLimitError(f"PDF 超过 {max_pages} 页上限（当前 {num_pages} 页），请拆分后上传")
    return reader


def _remove_document_decor_images(pages: list[dict]) -> None:
    """在整份 PDF 层面去重页内重复图，并剔除跨 3 页以上反复出现的母版装饰图。"""
    appearances: Counter[str] = Counter()
    for page in pages:
        for digest in {img["digest"] for img in page["images"]}:
            appearances[digest] += 1

    decor_digests = {
        digest
        for digest, count in appearances.items()
        if count >= ppt_importer._REPEAT_DECOR_SLIDE_THRESHOLD
    }
    for page in pages:
        seen_in_page: set[str] = set()
        kept: list[dict] = []
        for img in page["images"]:
            digest = img["digest"]
            if digest in decor_digests or digest in seen_in_page:
                continue
            seen_in_page.add(digest)
            kept.append(img)
        page["images"] = kept


def extract_pdf_pages(
    content: bytes,
    max_pages: int = MAX_PDF_PAGES,
) -> tuple[list[dict], list[dict]]:
    """逐页解析 PDF 文本、标题、内嵌图与双条件整页渲染图，并返回 (pages, toc_entries)。"""
    reader = _precheck_pdf(content, max_pages=max_pages)

    with _PDFIUM_LOCK:
        try:
            doc = pypdfium2.PdfDocument(content)
        except Exception as exc:
            msg = str(exc).lower()
            if "password" in msg or "encrypt" in msg:
                raise PdfEncryptedError("PDF 已加密或受密码保护，请先解除密码后再上传") from exc
            raise PdfCorruptedError("PDF 文件已损坏或无法解析") from exc

        try:
            if len(doc) > max_pages:
                raise PdfPageLimitError(f"PDF 超过 {max_pages} 页上限（当前 {len(doc)} 页），请拆分后上传")

            toc_entries: list[dict] = []
            try:
                for item in doc.get_toc():
                    title = (
                        item.get_title()
                        if hasattr(item, "get_title")
                        else getattr(item, "title", "")
                    )
                    title = (title or "").strip()
                    dest = item.get_dest() if hasattr(item, "get_dest") else None
                    page_idx = (
                        dest.get_index()
                        if dest is not None and hasattr(dest, "get_index")
                        else getattr(item, "page_index", None)
                    )
                    if title and page_idx is not None and 0 <= int(page_idx) < len(doc):
                        toc_entries.append({
                            "level": int(getattr(item, "level", 0)),
                            "title": title,
                            "page_no": int(page_idx) + 1,
                        })
            except Exception:  # noqa: BLE001 — 部分 PDF 书签损坏时忽略
                toc_entries = []

            pages: list[dict] = []
            page_dims: list[tuple[float, float]] = []
            for idx in range(len(doc)):
                page_no = idx + 1
                page = doc[idx]
                try:
                    w, h = page.get_size()
                    page_dims.append((float(w), float(h)))
                    line_items = _extract_page_lines_with_metrics(page, float(h))
                    title, texts, max_font, title_font = _pick_page_title_and_texts(line_items)
                    all_text = "".join(
                        ch for ch in (title + "".join(texts)) if not ch.isspace()
                    )
                    vector_paths = _count_content_vector_paths(page, float(w), float(h))
                    images = _extract_embedded_images_pdfium(page)
                    if not images and idx < len(reader.pages):
                        images = _extract_embedded_images_pypdf(reader.pages[idx])
                    for img in images:
                        img["slide_no"] = page_no
                        img["slide_title"] = title
                    pages.append({
                        "no": page_no,
                        "title": title,
                        "texts": texts,
                        "images": images,
                        "char_count": len(all_text),
                        "vector_paths": vector_paths,
                        "max_font_size": max_font,
                        "title_font_size": title_font,
                        "rendered_fallback": False,
                    })
                finally:
                    page.close()

            # 先做整份 PDF 的母版装饰图去重，再判断是否需要触发双条件整页渲染
            _remove_document_decor_images(pages)

            for idx, page_data in enumerate(pages):
                if page_data["images"]:
                    continue
                is_low_text = page_data["char_count"] < _LOW_TEXT_CHAR_THRESHOLD
                is_vector_diagram = page_data["vector_paths"] >= _VECTOR_DIAGRAM_PATH_THRESHOLD
                if not (is_low_text or is_vector_diagram):
                    continue
                page = doc[idx]
                try:
                    w, h = page_dims[idx]
                    rendered = _render_page_as_image(page, w, h)
                    if rendered is not None:
                        rendered["slide_no"] = page_data["no"]
                        rendered["slide_title"] = page_data["title"]
                        page_data["images"].append(rendered)
                        page_data["rendered_fallback"] = True
                finally:
                    page.close()

            return pages, toc_entries
        finally:
            doc.close()


def _is_thank_you_page(page: dict) -> bool:
    combined = " ".join([page.get("title") or "", *(page.get("texts") or [])]).strip()
    if not combined:
        return False
    return len(combined) <= 60 and bool(_BOILERPLATE_END_RE.search(combined))


def _is_toc_page(page: dict) -> bool:
    title = (page.get("title") or "").strip()
    if _BOILERPLATE_TOC_RE.fullmatch(title):
        return True
    if title.startswith("目录") and len(title) <= 10:
        return True
    return False


def _is_collection_cover(page: dict) -> bool:
    title = (page.get("title") or "").strip()
    if not title:
        return False
    return bool(_COLLECTION_COVER_RE.search(title))


def _extract_department_hint(page: dict) -> str:
    for line in [page.get("title") or "", *(page.get("texts") or [])]:
        clean = line.strip()
        if not clean:
            continue
        if clean.endswith("部") or "部门" in clean or "单位" in clean:
            dept = ppt_importer._clean_department(clean)
            if dept and len(dept) <= 24:
                return dept
    return ""


def _is_onepager_card_page(page: dict) -> bool:
    combined = "\n".join([page.get("title") or "", *(page.get("texts") or [])])
    hits = sum(1 for kw in _ONEPAGER_LABEL_KEYWORDS if kw in combined)
    return hits >= 2


def _has_numbered_tech_header(page: dict) -> bool:
    title = (page.get("title") or "").strip()
    if not title:
        return False
    if not _NUMBERED_PREFIX_RE.match(title):
        return False
    # 排除单成果内部章节编号(如 "01 技术简介" / "2. 核心技术")
    return not _is_section_keyword_title(title)


def _format_page_range(pages: list[dict]) -> str:
    if not pages:
        return ""
    start_no = pages[0]["no"]
    end_no = pages[-1]["no"]
    return f"第 {start_no} 页" if start_no == end_no else f"第 {start_no}-{end_no} 页"


def _trim_boilerplate_edges(group: list[dict]) -> list[dict]:
    """裁掉分组尾部明显的致谢页，保证至少保留 1 页。"""
    trimmed = list(group)
    while len(trimmed) > 1 and _is_thank_you_page(trimmed[-1]):
        trimmed.pop()
    return trimmed


def _split_by_toc(pages: list[dict], toc_entries: list[dict]) -> list[tuple[list[dict], str]] | None:
    if not toc_entries or len(pages) < 2:
        return None
    min_level = min(entry["level"] for entry in toc_entries)
    top_entries = [entry for entry in toc_entries if entry["level"] == min_level]
    # 去重同一页多个书签并排序
    seen_pages: set[int] = set()
    unique_top: list[dict] = []
    for entry in sorted(top_entries, key=lambda e: e["page_no"]):
        if entry["page_no"] in seen_pages:
            continue
        seen_pages.add(entry["page_no"])
        unique_top.append(entry)

    # 过滤掉纯合集封面/目录/致谢/单成果内部章节书签
    tech_entries = []
    for entry in unique_top:
        title = entry["title"]
        if _BOILERPLATE_TOC_RE.fullmatch(title) or _BOILERPLATE_END_RE.search(title):
            continue
        if entry["page_no"] == 1 and _COLLECTION_COVER_RE.search(title):
            continue
        if _is_section_keyword_title(title):
            continue
        tech_entries.append(entry)

    if len(tech_entries) < 2:
        return None

    # 若大部分顶层书签其实是单成果章节关键词,判定为单成果
    non_boiler = [
        e for e in unique_top
        if not (_BOILERPLATE_TOC_RE.fullmatch(e["title"]) or _BOILERPLATE_END_RE.search(e["title"]))
    ]
    keyword_ratio = sum(1 for e in non_boiler if _is_section_keyword_title(e["title"])) / max(1, len(non_boiler))
    if keyword_ratio >= 0.4:
        return None

    # 用所有顶层书签(含致谢)作为切片终止边界,只保留 tech_entries 对应区间
    all_starts = [e["page_no"] for e in unique_top]
    tech_start_set = {e["page_no"] for e in tech_entries}
    groups: list[tuple[list[dict], str]] = []
    for idx, start_page in enumerate(all_starts):
        if start_page not in tech_start_set:
            continue
        end_page = all_starts[idx + 1] - 1 if idx + 1 < len(all_starts) else len(pages)
        seg = [p for p in pages if start_page <= p["no"] <= end_page]
        seg = _trim_boilerplate_edges(seg)
        if seg:
            groups.append((seg, _format_page_range(seg)))
    return groups if len(groups) >= 2 else None


def rule_split_pdf_pages(
    pages: list[dict],
    toc_entries: list[dict],
    lib: dict | None = None,
) -> tuple[list[tuple[list[dict], str]], str]:
    """离线规则自动拆分:返回 ([(group_pages, page_range), ...], fallback_department)。"""
    if not pages:
        return [], ""
    if len(pages) == 1:
        return [(pages, _format_page_range(pages))], ""

    fallback_dept = _extract_department_hint(pages[0]) if _is_collection_cover(pages[0]) else ""

    # 1. 优先利用 PDF 书签目录
    toc_groups = _split_by_toc(pages, toc_entries)
    if toc_groups:
        return toc_groups, fallback_dept

    # 剥离合集开头总封面/总目录及尾部致谢页作为待分析内容页
    content_pages = list(pages)
    if len(content_pages) > 1 and _is_collection_cover(content_pages[0]):
        content_pages = content_pages[1:]
    while len(content_pages) > 1 and _is_toc_page(content_pages[0]):
        content_pages = content_pages[1:]
    while len(content_pages) > 1 and _is_thank_you_page(content_pages[-1]):
        content_pages = content_pages[:-1]

    if len(content_pages) <= 1:
        return [(pages, _format_page_range(pages))], fallback_dept

    # 2. 检测“编号型多成果起始页”(例如 01 智能机器人 / 02 AI质检 / 成果1 / T001)
    numbered_indices = [
        idx for idx, p in enumerate(content_pages) if _has_numbered_tech_header(p)
    ]
    if len(numbered_indices) >= 2:
        groups: list[tuple[list[dict], str]] = []
        for pos_i, start_idx in enumerate(numbered_indices):
            end_idx = numbered_indices[pos_i + 1] if pos_i + 1 < len(numbered_indices) else len(content_pages)
            seg = _trim_boilerplate_edges(content_pages[start_idx:end_idx])
            if seg:
                groups.append((seg, _format_page_range(seg)))
        if len(groups) >= 2:
            return groups, fallback_dept

    # 3. 检测“一页一成果”汇编手册(每页自带多个字段标签如 技术简介/核心技术/所属部门)
    onepager_count = sum(1 for p in content_pages if _is_onepager_card_page(p))
    if onepager_count >= 2 and onepager_count / len(content_pages) >= 0.6:
        groups = [
            ([p], _format_page_range([p]))
            for p in content_pages
            if not _is_toc_page(p) and not _is_thank_you_page(p)
        ]
        if len(groups) >= 2:
            return groups, fallback_dept

    # 4. 检测重复出现的“成果封面页 + 详情页”结构(多页包含部门行且标题非章节关键词)
    cover_like_indices = [
        idx for idx, p in enumerate(content_pages)
        if p.get("title")
        and not _is_section_keyword_title(p["title"])
        and not _is_toc_page(p)
        and not _is_thank_you_page(p)
        and bool(_extract_department_hint(p))
    ]
    if len(cover_like_indices) >= 2:
        # 若后续页包含章节关键词，说明确实是多成果重复结构(每项含封面+详情或每页一项)
        groups = []
        for pos_i, start_idx in enumerate(cover_like_indices):
            end_idx = cover_like_indices[pos_i + 1] if pos_i + 1 < len(cover_like_indices) else len(content_pages)
            seg = _trim_boilerplate_edges(content_pages[start_idx:end_idx])
            if seg:
                groups.append((seg, _format_page_range(seg)))
        if len(groups) >= 2:
            return groups, fallback_dept

    # 5. 若已有成果库，检测多页标题分别命中库内不同成果（精准支持无编号/无标签的“一页一技术”合集）
    if lib and (lib.get("techs") or []):
        matched_starts: list[int] = []
        last_tech_id: str | None = None
        seen_tech_ids: set[str] = set()
        for idx, p in enumerate(content_pages):
            title = (p.get("title") or "").strip()
            if (
                not title
                or _is_section_keyword_title(title)
                or _is_toc_page(p)
                or _is_thank_you_page(p)
            ):
                continue
            hit = ppt_importer.match_existing_tech(
                lib,
                extracted_name=title,
                extracted_dept=_extract_department_hint(p),
            )
            if hit and hit["tech_id"] != last_tech_id and hit["tech_id"] not in seen_tech_ids:
                matched_starts.append(idx)
                last_tech_id = hit["tech_id"]
                seen_tech_ids.add(hit["tech_id"])
        if len(matched_starts) >= 2:
            groups = []
            for pos_i, start_idx in enumerate(matched_starts):
                end_idx = (
                    matched_starts[pos_i + 1]
                    if pos_i + 1 < len(matched_starts)
                    else len(content_pages)
                )
                seg = _trim_boilerplate_edges(content_pages[start_idx:end_idx])
                if seg:
                    groups.append((seg, _format_page_range(seg)))
            if len(groups) >= 2:
                return groups, fallback_dept

    # 6. 默认作为单成果(避免把单成果多页 PPT 误切碎)
    trimmed_all = _trim_boilerplate_edges(pages)
    return [(trimmed_all, _format_page_range(trimmed_all))], fallback_dept


def _build_split_outline(pages: list[dict], toc_entries: list[dict]) -> str:
    lines: list[str] = []
    if toc_entries:
        toc_str = "；".join(
            f"L{e['level']} 第{e['page_no']}页 {e['title'][:30]}"
            for e in toc_entries[:40]
        )
        lines.append(f"[PDF书签] {toc_str}")
    for p in pages:
        snippet = " ".join(p.get("texts") or [])[:90]
        img_flag = f"图:{len(p.get('images') or [])}"
        vec_flag = "矢量:是" if p.get("vector_paths", 0) >= _VECTOR_DIAGRAM_PATH_THRESHOLD else "矢量:否"
        lines.append(
            f"[第{p['no']}页] 标题:{(p.get('title') or '(无)')[:40]} | 摘要:{snippet} | {img_flag} {vec_flag}"
        )
    return "\n".join(lines)[:12000]


def _validate_llm_split(
    result: dict | None,
    pages: list[dict],
) -> tuple[list[tuple[list[dict], str]], str] | None:
    if not isinstance(result, dict):
        return None
    raw_items = result.get("items")
    if not isinstance(raw_items, list) or not raw_items:
        return None
    total = len(pages)
    ranges: list[tuple[int, int]] = []
    for item in raw_items:
        if not isinstance(item, dict):
            return None
        try:
            start = int(item.get("start_page"))
            end = int(item.get("end_page"))
        except (TypeError, ValueError):
            return None
        if not (1 <= start <= end <= total):
            return None
        ranges.append((start, end))

    ranges.sort()
    # 校验区间互不重叠
    for prev, curr in zip(ranges, ranges[1:]):
        if curr[0] <= prev[1]:
            return None

    groups: list[tuple[list[dict], str]] = []
    for start, end in ranges:
        seg = [p for p in pages if start <= p["no"] <= end]
        if seg:
            groups.append((seg, _format_page_range(seg)))
    if not groups:
        return None
    fallback_dept = str(result.get("fallback_department") or "").strip()[:30]
    return groups, fallback_dept


def _is_blank_page(page: dict) -> bool:
    return not (
        (page.get("title") or "").strip()
        or any(str(t or "").strip() for t in (page.get("texts") or []))
        or (page.get("images") or [])
    )


def _split_per_page(pages: list[dict]) -> tuple[list[tuple[list[dict], str]], str]:
    """强制按每页一项技术拆分，自动跳过合集总封面、目录、致谢页与空白页。"""
    if not pages:
        return [], ""
    if len(pages) == 1:
        return [(pages, _format_page_range(pages))], ""

    fallback_dept = _extract_department_hint(pages[0]) if _is_collection_cover(pages[0]) else ""
    content_pages = list(pages)
    if len(content_pages) > 1 and _is_collection_cover(content_pages[0]):
        content_pages = content_pages[1:]
    while len(content_pages) > 1 and _is_toc_page(content_pages[0]):
        content_pages = content_pages[1:]
    while len(content_pages) > 1 and _is_thank_you_page(content_pages[-1]):
        content_pages = content_pages[:-1]

    groups = [
        ([p], _format_page_range([p]))
        for p in content_pages
        if not _is_blank_page(p) and not _is_toc_page(p) and not _is_thank_you_page(p)
    ]
    if not groups:
        return [(pages, _format_page_range(pages))], fallback_dept
    return groups, fallback_dept


async def split_pdf_pages(
    pages: list[dict],
    toc_entries: list[dict],
    *,
    lib: dict | None = None,
) -> tuple[list[tuple[list[dict], str]], str]:
    """全自动拆分文档页:MOCK 模式纯规则;真实模式多页文档先尝试 LLM 分组,失败回落规则。"""
    if len(pages) <= 1 or settings.mock_ai:
        return rule_split_pdf_pages(pages, toc_entries, lib=lib)

    outline = _build_split_outline(pages, toc_entries)
    try:
        with timeout_budget(_PDF_SPLIT_TIMEOUT, attempt_seconds=_PDF_SPLIT_TIMEOUT):
            result = await ppt_importer.complete_json(_SPLIT_SYSTEM_PROMPT, outline, {})
    except Exception:  # noqa: BLE001 — 边界识别异常自动回落规则分组
        logger.warning("文档自动拆分大模型调用失败，将回落规则分组", exc_info=True)
        return rule_split_pdf_pages(pages, toc_entries, lib=lib)

    validated = _validate_llm_split(result, pages)
    if validated is not None:
        return validated
    return rule_split_pdf_pages(pages, toc_entries, lib=lib)


async def split_document_pages(
    pages: list[dict],
    toc_entries: list[dict] = (),
    *,
    split_mode: str = "auto",
    lib: dict | None = None,
) -> tuple[list[tuple[list[dict], str]], str]:
    """统一文档拆分入口(PDF / PPT 共用)，支持 auto / per_page / single 三种模式。"""
    if not pages:
        return [], ""
    if split_mode == "single":
        fallback_dept = _extract_department_hint(pages[0]) if _is_collection_cover(pages[0]) else ""
        trimmed = _trim_boilerplate_edges(pages)
        return [(trimmed, _format_page_range(trimmed))], fallback_dept
    if split_mode == "per_page":
        return _split_per_page(pages)
    return await split_pdf_pages(pages, list(toc_entries), lib=lib)


async def parse_pdf_bundles(
    content: bytes,
    filename: str = "",
    lib: dict | None = None,
    split_mode: str = "auto",
) -> list[dict]:
    """解析 PDF(单成果或合集),返回 1~N 项抽取包供路由层暂存图片与校验。"""
    pages, toc_entries = await asyncio.to_thread(extract_pdf_pages, content)
    groups, fallback_dept = await split_document_pages(
        pages,
        toc_entries,
        split_mode=split_mode,
        lib=lib,
    )
    if not groups:
        groups = [(pages, _format_page_range(pages))]

    is_multi = len(groups) > 1
    sem = asyncio.Semaphore(_MAX_PDF_LLM_CONCURRENCY)

    async def _process_group(group_pages: list[dict], page_range: str) -> dict:
        # 每项成果独立深拷贝切片并做单成果 8 张图示限额筛选
        slides_copy = copy.deepcopy(group_pages)
        ppt_importer._select_slide_images(slides_copy)

        async with sem:
            fields, meta, images = await ppt_importer._parse_slides_internal(
                slides_copy,
                llm_total_timeout=_PDF_ITEM_LLM_TIMEOUT,
                vision_total_timeout=_PDF_ITEM_VISION_TIMEOUT,
                vision_attempt_timeout=_PDF_ITEM_VISION_ATTEMPT,
                text_attempt_timeout=_PDF_ITEM_TEXT_ATTEMPT,
            )

        if fallback_dept and not fields.get("department"):
            fields["department"] = fallback_dept

        meta = {
            **meta,
            "source_type": "pdf",
            "page_range": page_range,
            "page_count": len(group_pages),
            "total_pdf_pages": len(pages),
            "split_count": len(groups),
        }
        # 单成果 PDF 复用文件名匹配编号;多成果合集按各自抽取名称/部门匹配,避免整份误绑同一成果
        match = ppt_importer.match_existing_tech(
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
            "page_range": page_range,
        }

    if settings.mock_ai:
        return [await _process_group(g_pages, p_range) for g_pages, p_range in groups]

    with timeout_budget(_PDF_TOTAL_TIMEOUT):
        tasks = [_process_group(g_pages, p_range) for g_pages, p_range in groups]
        return list(await asyncio.gather(*tasks))
