"""PDF 技术导入契约与功能测试:上传守卫/文本与图示双条件抽取/合集自动拆分/并发降级/入库闭环。"""

import ctypes
import io
import shutil
from pathlib import Path

import pypdf
import pypdfium2
import pypdfium2.raw as pdfium_c
import pytest
from PIL import Image, ImageDraw

from app.data_store import get_tech, load_library

PDF_MEDIA = "application/pdf"


def _find_cjk_font() -> Path | None:
    candidates = [
        Path(r"C:\Windows\Fonts\simhei.ttf"),
        Path(r"C:\Windows\Fonts\msyh.ttc"),
        Path(r"C:\Windows\Fonts\simsun.ttc"),
        Path("/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc"),
        Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
    ]
    for path in candidates:
        if path.is_file():
            return path
    return None


_CJK_FONT_PATH = _find_cjk_font()


@pytest.fixture
def isolated_lib(tmp_path, monkeypatch):
    """把种子夹具复制到临时目录,并通过 INNOVATION_DATA_DIR 隔离写回。"""
    src = Path(__file__).parent / "fixtures" / "seed_data"
    dst = tmp_path / "data"
    shutil.copytree(src, dst)
    monkeypatch.setenv("INNOVATION_DATA_DIR", str(dst))
    return dst


def _make_png_pil(width: int, height: int, color: tuple[int, int, int], *, stripe: bool = True) -> Image.Image:
    img = Image.new("RGB", (width, height), color)
    if stripe:
        draw = ImageDraw.Draw(img)
        draw.rectangle([width // 6, height // 6, width * 5 // 6, height * 5 // 6], fill=(245, 245, 245))
        draw.line([0, 0, width, height], fill=(30, 30, 30), width=4)
    return img


def _add_text_line(doc, page, font, text: str, font_size: float, x: float, y: float) -> None:
    obj = pdfium_c.FPDFPageObj_CreateTextObj(doc.raw, font, float(font_size))
    encoded = (text + "\x00").encode("utf-16-le")
    wstr = (ctypes.c_uint16 * (len(encoded) // 2)).from_buffer_copy(encoded)
    pdfium_c.FPDFText_SetText(obj, wstr)
    pdfium_c.FPDFPageObj_Transform(obj, 1, 0, 0, 1, float(x), float(y))
    pdfium_c.FPDFPage_InsertObject(page.raw, obj)


def _add_image_obj(doc, page, pil_img: Image.Image, x: float, y: float, w: float, h: float) -> None:
    rgb = pil_img.convert("RGB")
    buf = io.BytesIO()
    rgb.save(buf, format="JPEG", quality=90)
    pdf_img = pypdfium2.PdfImage.new(doc)
    pdf_img.load_jpeg(io.BytesIO(buf.getvalue()), autoclose=True)
    pdf_img.set_matrix(pypdfium2.PdfMatrix().scale(w, h).translate(x, y))
    page.insert_obj(pdf_img)


def _add_vector_diagram(page, count: int = 20) -> None:
    """绘制若干矩形/线段路径以模拟 PPT 导出的矢量架构图。"""
    for i in range(count):
        col = i % 5
        row = i // 5
        x = 60 + col * 95
        y = 220 + row * 65
        path_obj = pdfium_c.FPDFPageObj_CreateNewRect(float(x), float(y), 70.0, 38.0)
        pdfium_c.FPDFPageObj_SetStrokeColor(path_obj, 30, 90, 200, 255)
        pdfium_c.FPDFPageObj_SetFillColor(path_obj, 220, 235, 255, 255)
        pdfium_c.FPDFPageObj_SetStrokeWidth(path_obj, 1.5)
        pdfium_c.FPDFPath_SetDrawMode(path_obj, pdfium_c.FPDF_FILLMODE_WINDING, True)
        pdfium_c.FPDFPage_InsertObject(page.raw, path_obj)


def build_pdf(
    pages_spec: list[dict],
    *,
    bookmarks: list[tuple[str, int]] | None = None,
    user_password: str | None = None,
    owner_password: str | None = None,
) -> bytes:
    """用 pypdfium2 + pypdf 构造真实 PDF 字节流(支持中文字号、内嵌图、矢量路径、书签、加密)。

    pages_spec 项字段:
      - title: str (大字号 24pt, 位于页面上方)
      - texts: list[str] (正文 12pt)
      - footer: str (页脚页码, 位于页面底部)
      - images: list[PIL.Image] (内嵌位图)
      - vector_paths: int (矢量框数量)
      - blank: bool (纯白空页)
    """
    assert _CJK_FONT_PATH is not None, "测试环境需要至少一个 TTF/TTC 字体文件"
    font_bytes = _CJK_FONT_PATH.read_bytes()
    font_buf = (ctypes.c_uint8 * len(font_bytes)).from_buffer_copy(font_bytes)

    doc = pypdfium2.PdfDocument.new()
    try:
        font = pdfium_c.FPDFText_LoadFont(
            doc.raw,
            font_buf,
            len(font_bytes),
            pdfium_c.FPDF_FONT_TRUETYPE,
            True,
        )
        for spec in pages_spec:
            page = doc.new_page(595, 842)
            try:
                if not spec.get("blank"):
                    y = 770.0
                    if spec.get("title"):
                        _add_text_line(doc, page, font, spec["title"], 24.0, 50.0, y)
                        y -= 42.0
                    for line in spec.get("texts") or []:
                        _add_text_line(doc, page, font, line, 12.0, 50.0, y)
                        y -= 22.0
                    if spec.get("footer"):
                        _add_text_line(doc, page, font, spec["footer"], 10.0, 280.0, 28.0)
                    img_x = 50.0
                    for pil_img in spec.get("images") or []:
                        _add_image_obj(doc, page, pil_img, img_x, 120.0, 200.0, 140.0)
                        img_x += 220.0
                    if spec.get("vector_paths"):
                        _add_vector_diagram(page, int(spec["vector_paths"]))
                    pdfium_c.FPDFPage_GenerateContent(page.raw)
            finally:
                page.close()

        raw_buf = io.BytesIO()
        doc.save(raw_buf)
        pdf_bytes = raw_buf.getvalue()
    finally:
        doc.close()

    if bookmarks or user_password is not None or owner_password is not None:
        reader = pypdf.PdfReader(io.BytesIO(pdf_bytes))
        writer = pypdf.PdfWriter()
        for p in reader.pages:
            writer.add_page(p)
        for title, page_idx in bookmarks or []:
            writer.add_outline_item(title=title, page_number=page_idx)
        if user_password is not None or owner_password is not None:
            writer.encrypt(
                user_password=user_password or "",
                owner_password=owner_password or "owner-secret",
            )
        out = io.BytesIO()
        writer.write(out)
        pdf_bytes = out.getvalue()

    return pdf_bytes


def upload_pdf(client, content: bytes, headers: dict, filename: str = "成果材料.pdf"):
    return client.post(
        "/api/admin/import/ppt/validate",
        files={"file": (filename, content, PDF_MEDIA)},
        headers=headers,
    )


async def test_pdf_guardrails_magic_size_encrypted_and_page_limit(
    client, isolated_lib, admin_headers, monkeypatch
):
    from app import pdf_importer
    from app.routers import admin as admin_router

    # 1. 非 PDF 魔数拦截 (415)
    r_bad = await upload_pdf(client, b"not a real pdf", admin_headers, filename="fake.pdf")
    assert r_bad.status_code == 415

    # 2. 不支持扩展名拦截 (415)
    r_ext = await upload_pdf(client, b"%PDF-1.7\n", admin_headers, filename="doc.docx")
    assert r_ext.status_code == 415

    # 3. 超过 PDF 50MB 上限拦截 (413)
    valid_pdf = build_pdf([{"title": "AI视觉质检", "texts": ["质量控制部", "产线智能缺陷检测系统说明"]}])
    monkeypatch.setattr(admin_router, "_MAX_PDF_UPLOAD_BYTES", 32)
    r_big = await upload_pdf(client, valid_pdf, admin_headers)
    assert r_big.status_code == 413
    monkeypatch.setattr(admin_router, "_MAX_PDF_UPLOAD_BYTES", 50 * 1024 * 1024)

    # 4. 密码加密 PDF 拦截 (400 并给出明确提示)
    enc_pdf = build_pdf(
        [{"title": "加密成果", "texts": ["智能制造部"]}],
        user_password="secret",
    )
    r_enc = await upload_pdf(client, enc_pdf, admin_headers, filename="locked.pdf")
    assert r_enc.status_code == 400
    assert "加密" in r_enc.json()["detail"] or "密码" in r_enc.json()["detail"]

    # 5. 仅含权限锁(空用户口令)的 PDF 正常放行
    perm_only_pdf = build_pdf(
        [{"title": "权限锁成果原型", "texts": ["智能制造部", "这是一段超过二十五个字符的正常技术简介说明文案用于测试放行"]}],
        user_password="",
        owner_password="owner-only",
    )
    r_perm = await upload_pdf(client, perm_only_pdf, admin_headers, filename="perm.pdf")
    assert r_perm.status_code == 200
    assert r_perm.json()["fields"]["name"] == "权限锁成果原型"

    # 6. 超过页数上限拦截 (400)
    multi_pdf = build_pdf([
        {"title": f"页面{i}", "texts": ["这是一段足够长的正文内容用于测试页数限制拦截逻辑"]}
        for i in range(4)
    ])
    monkeypatch.setattr(pdf_importer, "MAX_PDF_PAGES", 3)
    # _precheck_pdf 与 extract_pdf_pages 的默认参数绑定在函数定义时,通过包装/直接传参验证
    with pytest.raises(pdf_importer.PdfPageLimitError):
        pdf_importer.extract_pdf_pages(multi_pdf, max_pages=3)


async def test_pdf_over_100_pages_rejected_by_endpoint(client, isolated_lib, admin_headers):
    """超过 100 页真实 PDF 由接口直接返回 400。"""
    writer = pypdf.PdfWriter()
    for _ in range(101):
        writer.add_blank_page(width=595, height=842)
    buf = io.BytesIO()
    writer.write(buf)

    r = await upload_pdf(client, buf.getvalue(), admin_headers, filename="too-long.pdf")
    assert r.status_code == 400
    assert "100 页" in r.json()["detail"]


def test_extract_pdf_pages_dual_render_and_decor_dedup():
    """验证:字号识别标题、过滤页脚页码、剔除小图标与跨3页重复装饰图、双条件整页渲染、跳过纯白页。"""
    from app.pdf_importer import extract_pdf_pages

    big_chart = _make_png_pil(400, 300, (20, 110, 210))
    tiny_icon = _make_png_pil(48, 48, (180, 180, 180))
    repeat_logo = _make_png_pil(260, 180, (220, 180, 20))

    pdf_bytes = build_pdf([
        # 第 1 页:正常文本 + 内嵌有效大图 + 重复装饰图 + 小图标 + 页脚页码
        {
            "title": "智能质检平台",
            "texts": ["质量控制部", "面向工业产线的多模态高精度视觉缺陷检测系统平台介绍文案"],
            "footer": "1 / 5",
            "images": [big_chart, repeat_logo, tiny_icon],
        },
        # 第 2 页:含较多矢量路径 + 重复装饰图(去重后无内嵌图 -> 触发矢量图整页渲染)
        {
            "title": "系统架构设计",
            "texts": ["端边云三级协同推理架构说明，包含数据采集、边缘推理与云端训练闭环流程"],
            "footer": "- 2 -",
            "images": [repeat_logo],
            "vector_paths": 20,
        },
        # 第 3 页:低文本/扫描样式页(无内嵌图 -> 触发低文本整页渲染) + 重复装饰图
        {
            "title": "现场实拍图",
            "texts": [],
            "images": [repeat_logo],
        },
        # 第 4 页:纯文本说明页(无图无矢量 -> 不应触发整页渲染)
        {
            "title": "落地案例与成效",
            "texts": ["已在华东与华南三座智能制造基地上线运行，漏检率下降百分之八十五，年均节约质检成本超过二百万元"],
        },
        # 第 5 页:纯白空白页(不应生成空白渲染图)
        {
            "blank": True,
        },
    ])

    pages, _toc = extract_pdf_pages(pdf_bytes)
    assert len(pages) == 5

    # 第 1 页:标题识别正确,页脚页码被剔除,仅保留 1 张有效内嵌大图
    assert pages[0]["title"] == "智能质检平台"
    assert all("1 / 5" not in line for line in pages[0]["texts"])
    assert len(pages[0]["images"]) == 1
    assert pages[0]["images"][0]["source"] == "embedded"
    assert pages[0]["rendered_fallback"] is False

    # 第 2 页:重复装饰图被先剔除,随后因矢量路径数达标触发整页渲染
    assert pages[1]["title"] == "系统架构设计"
    assert pages[1]["rendered_fallback"] is True
    assert len(pages[1]["images"]) == 1
    assert pages[1]["images"][0]["source"] == "page_render"

    # 第 3 页:低文本页触发整页渲染
    assert pages[2]["rendered_fallback"] is True
    assert len(pages[2]["images"]) == 1
    assert pages[2]["images"][0]["source"] == "page_render"

    # 第 4 页:纯文本说明页不触发整页渲染
    assert pages[3]["rendered_fallback"] is False
    assert pages[3]["images"] == []

    # 第 5 页:纯白空页跳过空白截图
    assert pages[4]["images"] == []


async def test_single_tech_pdf_not_falsely_split_in_mock(client, isolated_lib, admin_headers, monkeypatch):
    """单成果多页 PDF(含编号章节)在 MOCK 模式下严格零 LLM 且保持为 1 张卡片。"""
    from app import ppt_importer

    async def _boom(*args, **kwargs):
        raise AssertionError("MOCK 模式不得调用 LLM")

    monkeypatch.setattr(ppt_importer, "complete_json", _boom)

    pdf_bytes = build_pdf([
        {"title": "全新高效储能系统", "texts": ["能源技术部", "面向工业园区削峰填谷的复合储能管控平台"]},
        {"title": "01 技术简介", "texts": ["支持光储一体化微电网柔性调度与快速响应控制"]},
        {"title": "02 核心技术", "texts": ["多时间尺度能量管理算法与电芯健康度实时预测"]},
        {"title": "03 落地案例", "texts": ["已在华东工业园区部署，年节省电费约三十万元"]},
        {"title": "谢谢观看", "texts": ["敬请各位专家批评指正"]},
    ])
    r = await upload_pdf(client, pdf_bytes, admin_headers, filename="单成果储能.pdf")
    assert r.status_code == 200, r.text
    body = r.json()
    assert len(body["items"]) == 1
    fields = body["fields"]
    assert fields["name"] == "全新高效储能系统"
    assert fields["department"] == "能源技术部"
    assert "能量管理算法" in fields["core_tech"]
    assert "三十万元" in fields["cases"]
    assert fields["booth_id"] == ""
    assert body["items"][0]["page_range"] == "第 1-4 页"


async def test_collection_pdf_splits_by_bookmarks_and_inherits_department(client, isolated_lib, admin_headers):
    """合集 PDF 按书签自动拆分为多张卡片,过滤封面/致谢并继承合集封面部门。"""
    img_a = _make_png_pil(400, 300, (10, 120, 200))
    img_b = _make_png_pil(400, 300, (180, 60, 40))

    pdf_bytes = build_pdf(
        [
            {"title": "2026创新技术成果汇编", "texts": ["智能制造部", "跨部门技术展参展手册"]},
            {"title": "自适应协作机器人系统", "texts": ["面向柔性电子装配产线的人机共融协作平台"], "images": [img_a]},
            {"title": "核心技术", "texts": ["七自由度自适应力控与末端轨迹动态规划算法"]},
            {"title": "激光通信终端原型", "texts": ["面向空天地一体化的高速星间激光通信终端设备"], "images": [img_b]},
            {"title": "落地案例", "texts": ["已完成百公里级外场高速稳定通信试验验证"]},
            {"title": "致谢", "texts": ["欢迎莅临展台交流"]},
        ],
        bookmarks=[
            ("2026创新技术成果汇编", 0),
            ("自适应协作机器人系统", 1),
            ("激光通信终端原型", 3),
            ("致谢", 5),
        ],
    )
    r = await upload_pdf(client, pdf_bytes, admin_headers, filename="部门成果合集.pdf")
    assert r.status_code == 200, r.text
    body = r.json()
    assert len(body["items"]) == 2

    item1, item2 = body["items"]
    assert item1["page_range"] == "第 2-3 页"
    assert item1["match"]["tech_id"] == "T001"
    assert item1["row"]["action"] == "enrich"
    assert item1["fields"]["department"] == "智能制造部"
    assert "自适应力控" in item1["fields"]["core_tech"]
    assert len(item1["images"]) == 1

    assert item2["page_range"] == "第 4-5 页"
    assert item2["match"] is None
    assert item2["fields"]["name"] == "激光通信终端原型"
    assert item2["fields"]["department"] == "智能制造部"  # 继承合集封面部门
    assert "百公里级" in item2["fields"]["cases"]
    assert len(item2["images"]) == 1

    # 验证暂存预览图可读 & 可完成入库提交
    preview = await client.get(item1["images"][0]["preview_url"], headers=admin_headers)
    assert preview.status_code == 200
    assert preview.headers["content-type"].startswith("image/jpeg")

    commit_resp = await client.post(
        "/api/admin/import/commit",
        json={
            "rows": [
                {
                    "row_id": 1,
                    "sheet": "tech",
                    "status": "ok",
                    "mode": "enrich",
                    "errors": [],
                    "data": {
                        "id": "T001",
                        "core_tech": item1["fields"]["core_tech"],
                    },
                    "media": [{
                        "staging_id": item1["images"][0]["staging_id"],
                        "filename": item1["images"][0]["filename"],
                        "slide_no": item1["images"][0]["slide_no"],
                        "slide_title": item1["images"][0]["slide_title"],
                        "caption": "PDF 提取架构图",
                    }],
                },
                {
                    "row_id": 2,
                    "sheet": "tech",
                    "status": "ok",
                    "mode": "create",
                    "errors": [],
                    "data": {
                        **item2["fields"],
                        "id": "T088",
                        "field": "光电子",
                        "booth_id": "A12",
                        "onsite_experts": "赵专家",
                    },
                    "media": [{
                        "staging_id": item2["images"][0]["staging_id"],
                        "filename": item2["images"][0]["filename"],
                        "slide_no": item2["images"][0]["slide_no"],
                        "slide_title": item2["images"][0]["slide_title"],
                        "caption": "激光终端图示",
                    }],
                },
            ]
        },
        headers=admin_headers,
    )
    assert commit_resp.status_code == 200, commit_resp.text
    assert commit_resp.json()["updated"]["techs"] == 1
    assert commit_resp.json()["added"]["techs"] == 1

    lib = load_library()
    t001 = get_tech(lib, "T001")
    t088 = get_tech(lib, "T088")
    assert t001["booth_id"] == "A12"
    assert len(t001["media"]) == 1
    assert t088 is not None and t088["name"] == "激光通信终端原型" and len(t088["media"]) == 1


async def test_collection_pdf_onepager_rule_split_and_inline_labels():
    """无书签的一页一成果汇编 PDF 在 MOCK 模式下自动按页拆分并识别行内字段标签。"""
    from app.pdf_importer import parse_pdf_bundles

    pdf_bytes = build_pdf([
        {
            "title": "数字孪生车间平台",
            "texts": [
                "所属部门：智能制造部",
                "技术简介：构建产线级实时三维数字孪生可视化监控系统",
                "核心技术：毫秒级物理仿真与低延迟实时渲染引擎",
                "应用场景：高端装备总装车间生产调度",
            ],
        },
        {
            "title": "工业知识图谱问答引擎",
            "texts": [
                "所属部门：数据智能部",
                "技术简介：面向设备运维手册的检索增强智能问答平台",
                "核心技术：行业实体对齐与混合向量检索重排技术",
                "落地案例：设备故障定位平均耗时缩短百分之六十",
            ],
        },
    ])
    bundles = await parse_pdf_bundles(pdf_bytes, filename="一页一成果手册.pdf")
    assert len(bundles) == 2
    assert bundles[0]["page_range"] == "第 1 页"
    assert bundles[0]["fields"]["name"] == "数字孪生车间平台"
    assert "物理仿真" in bundles[0]["fields"]["core_tech"]
    assert "总装车间" in bundles[0]["fields"]["scenarios"]
    assert bundles[1]["page_range"] == "第 2 页"
    assert bundles[1]["fields"]["name"] == "工业知识图谱问答引擎"
    assert "百分之六十" in bundles[1]["fields"]["cases"]


async def test_collection_pdf_llm_split_and_single_card_fallback(tmp_path, monkeypatch):
    """真实模式下 LLM 自动拆分合集,并发抽取;单项模型失败自动降级规则且不阻断其他成果。"""
    from app import pdf_importer, ppt_importer
    from app.config import settings
    from app.llm import LLMError

    monkeypatch.setenv("INNOVATION_LLM_CONFIG_FILE", str(tmp_path / "llm.json"))
    monkeypatch.setattr(settings, "mock_ai", False)
    monkeypatch.setattr(settings, "llm_base_url", "https://main.example.com/v1")
    monkeypatch.setattr(settings, "llm_api_key", "sk-main")
    monkeypatch.setattr(settings, "llm_model", "deepseek-chat")
    monkeypatch.setattr(settings, "vision_base_url", "https://vision.example.com/v1")
    monkeypatch.setattr(settings, "vision_api_key", "sk-vision")
    monkeypatch.setattr(settings, "vision_model", "qwen-vl-max")

    img1 = _make_png_pil(420, 300, (30, 80, 170))
    pdf_bytes = build_pdf([
        {"title": "部门技术汇编封面", "texts": ["质量控制部", "2026年度成果展示材料汇总"]},
        {"title": "成果甲智能质检", "texts": ["产线高清视觉缺陷实时识别方案说明内容"], "images": [img1]},
        {"title": "成果乙能耗优化", "texts": ["基于强化学习的暖通空调群控节能策略说明文案"]},
    ])

    async def fake_complete_json(system, user, mock, **kwargs):
        if "结构分析助手" in system:
            return {
                "fallback_department": "质量控制部",
                "items": [
                    {"start_page": 2, "end_page": 2, "title": "成果甲智能质检"},
                    {"start_page": 3, "end_page": 3, "title": "成果乙能耗优化"},
                ],
            }
        # 成果甲走视觉模型成功并强制验证红线(id/booth_id 必须清空)
        if kwargs.get("model") == "qwen-vl-max":
            return {
                "id": "T999",
                "booth_id": "Z99",
                "name": "成果甲智能质检平台",
                "core_tech": "视觉模型识别的缺陷检测网络",
                "image_captions": {"1": "端边云质检系统架构图"},
            }
        # 成果乙纯文本模型模拟超时/异常 -> 应自动降级规则抽取,不抛错
        raise LLMError("模拟单项模型超时")

    monkeypatch.setattr(ppt_importer, "complete_json", fake_complete_json)

    bundles = await pdf_importer.parse_pdf_bundles(pdf_bytes, filename="合集.pdf")
    assert len(bundles) == 2

    b1, b2 = bundles
    assert b1["meta"]["mode"] == "vision_llm"
    assert b1["fields"]["name"] == "成果甲智能质检平台"
    assert b1["fields"]["department"] == "质量控制部"
    assert b1["fields"]["core_tech"] == "视觉模型识别的缺陷检测网络"
    assert b1["fields"]["id"] == ""
    assert b1["fields"]["booth_id"] == ""
    assert b1["images"][0]["caption"] == "端边云质检系统架构图"

    assert b2["meta"]["mode"] == "rule_fallback"
    assert b2["fields"]["name"] == "成果乙能耗优化"
    assert b2["fields"]["department"] == "质量控制部"
    assert "暖通空调群控" in b2["fields"]["summary"]
