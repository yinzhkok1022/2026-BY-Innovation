"""PPT 技术导入的契约测试(抽取/规则归桶/校验接口/提交闭环)。"""

import io
import shutil
from pathlib import Path

import pytest
from pptx import Presentation

from app.data_store import load_library

PPT_MEDIA = "application/vnd.openxmlformats-officedocument.presentationml.presentation"


@pytest.fixture
def isolated_lib(tmp_path, monkeypatch):
    """把种子夹具复制到临时目录,并通过 INNOVATION_DATA_DIR 隔离写回。"""
    src = Path(__file__).parent / "fixtures" / "seed_data"
    dst = tmp_path / "data"
    shutil.copytree(src, dst)
    monkeypatch.setenv("INNOVATION_DATA_DIR", str(dst))
    return dst


def build_pptx(pages):
    """pages: [{title: str|None, texts: list[str]}],按顺序生成幻灯片。"""
    prs = Presentation()
    for page in pages:
        slide = prs.slides.add_slide(prs.slide_layouts[1])
        if page.get("title") is not None:
            slide.shapes.title.text = page["title"]
        body = slide.placeholders[1]
        for i, text in enumerate(page.get("texts", [])):
            if i == 0:
                body.text_frame.text = text
            else:
                body.text_frame.add_paragraph().text = text
    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


def upload_ppt(client, content, headers, filename="成果.pptx"):
    return client.post(
        "/api/admin/import/ppt/validate",
        files={"file": (filename, content, PPT_MEDIA)},
        headers=headers,
    )


async def test_extract_slides_reads_titles_and_bodies():
    from app.ppt_importer import extract_slides

    content = build_pptx([
        {"title": "AI视觉质检", "texts": ["质量控制部", "面向产线的缺陷检测"]},
        {"title": "核心技术", "texts": ["缺陷检测模型"]},
    ])
    slides = extract_slides(content)
    assert [s["no"] for s in slides] == [1, 2]
    assert slides[0]["title"] == "AI视觉质检"
    assert "质量控制部" in slides[0]["texts"]
    assert slides[1]["title"] == "核心技术"
    assert "缺陷检测模型" in slides[1]["texts"]


async def test_extract_slides_handles_blank():
    """无标题页/空页不得崩溃,parse_ppt 返回完整 tech 字段骨架。"""
    from app.importer import FIELD_MAP
    from app.ppt_importer import parse_ppt

    content = build_pptx([{"title": "", "texts": []}, {"title": "只有标题", "texts": []}])
    fields = await parse_ppt(content)
    assert set(FIELD_MAP["tech"].values()) <= set(fields)


async def test_rule_extract_maps_buckets():
    from app.ppt_importer import parse_ppt

    content = build_pptx([
        {"title": "高效储能技术", "texts": ["能源技术部"]},
        {"title": "技术简介", "texts": ["面向园区削峰填谷的复合储能系统"]},
        {"title": "核心技术", "texts": ["复合储能能量管理"]},
        {"title": "解决的问题", "texts": ["园区光伏发电波动大"]},
        {"title": "应用场景", "texts": ["工业园区储能电站"]},
        {"title": "技术优势", "texts": ["支持峰谷套利"]},
        {"title": "落地案例", "texts": ["年节省电费约30万元"]},
    ])
    fields = await parse_ppt(content)
    assert fields["name"] == "高效储能技术"
    assert fields["department"] == "能源技术部"
    assert fields["summary"] == "面向园区削峰填谷的复合储能系统"
    assert fields["core_tech"] == "复合储能能量管理"
    assert fields["problems"] == "园区光伏发电波动大"
    assert fields["scenarios"] == "工业园区储能电站"
    assert fields["advantages"] == "支持峰谷套利"
    assert fields["cases"] == "年节省电费约30万元"
    assert fields["booth_id"] == ""  # 展台编号永不自动生成


async def test_validate_ppt_endpoint(client, isolated_lib, admin_headers):
    content = build_pptx([{"title": "全新量子导航原型", "texts": ["质量控制部"]}])
    r = await upload_ppt(client, content, admin_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["fields"]["name"] == "全新量子导航原型"
    assert body["fields"]["department"] == "质量控制部"
    assert body["match"] is None
    assert body["row"]["status"] == "error"
    errors = ";".join(body["row"]["errors"])
    assert "技术编号" in errors and "展台编号" in errors and "现场专家" in errors

    matched_content = build_pptx([{"title": "AI视觉质检", "texts": ["质量控制部"]}])
    r2 = await upload_ppt(client, matched_content, admin_headers)
    assert r2.status_code == 200
    b2 = r2.json()
    assert b2["match"]["tech_id"] == "T002"
    assert b2["row"]["action"] == "enrich"
    assert b2["row"]["status"] == "ok"


async def test_validate_ppt_skips_llm_in_mock(client, isolated_lib, admin_headers, monkeypatch):
    """MOCK 红线:未配置真实模型时 PPT 解析必须全离线,不得触碰 LLM。"""
    from app import ppt_importer

    async def _boom(*args, **kwargs):
        raise AssertionError("MOCK 模式不得调用 LLM")

    monkeypatch.setattr(ppt_importer, "complete_json", _boom)
    content = build_pptx([{"title": "AI视觉质检", "texts": ["质量控制部"]}])
    r = await upload_ppt(client, content, admin_headers)
    assert r.status_code == 200


async def test_validate_ppt_rejects_non_pptx(client, isolated_lib, admin_headers):
    r = await upload_ppt(client, b"this is not pptx", admin_headers, filename="bad.pptx")
    # 非 zip 魔数被上传守卫拦截(415),不再进入 python-pptx 解析
    assert r.status_code == 415


async def test_validate_ppt_rejects_wrong_extension(client, isolated_lib, admin_headers):
    content = build_pptx([{"title": "AI视觉质检", "texts": ["质量控制部"]}])
    r = await upload_ppt(client, content, admin_headers, filename="bad.txt")
    assert r.status_code == 415


async def test_validate_ppt_rejects_oversized(client, isolated_lib, admin_headers, monkeypatch):
    from app.routers import admin as admin_router
    monkeypatch.setattr(admin_router, "_MAX_UPLOAD_BYTES", 16)
    content = build_pptx([{"title": "AI视觉质检", "texts": ["质量控制部"]}])
    r = await upload_ppt(client, content, admin_headers)
    assert r.status_code == 413


async def test_ppt_revalidate_endpoint(client, isolated_lib, admin_headers):
    """编辑后的卡片提交前必须在服务端重新校验:缺展台编号/现场专家报错,新展台编号提示自动占位,AI全栈需填分类。"""
    fields = {"id": "T021", "name": "AI视觉质检", "department": "质量控制部",
              "field": "人工智能", "summary": "简介", "onsite_experts": "", "booth_id": "",
              "zone": "AI全栈", "sub_zone": "应用"}
    r = await client.post("/api/admin/import/ppt/revalidate",
                          json={"fields": fields}, headers=admin_headers)
    assert r.status_code == 200
    row = r.json()["row"]
    assert row["status"] == "error"
    assert any("展台编号" in e and "现场专家" in e for e in row["errors"])

    fields["onsite_experts"] = "张专家"
    fields["booth_id"] = "Z99"
    r = await client.post("/api/admin/import/ppt/revalidate",
                          json={"fields": fields}, headers=admin_headers)
    row = r.json()["row"]
    assert row["status"] == "warning"
    assert row["blocking_errors"] == []
    assert any("占位展台" in e for e in row["warnings"])
    assert any("占位展台" in e for e in row["errors"])

    fields["booth_id"] = "A12"
    r = await client.post("/api/admin/import/ppt/revalidate",
                          json={"fields": fields}, headers=admin_headers)
    assert r.json()["row"]["status"] == "ok"
    assert r.json()["row"]["blocking_errors"] == []
    assert r.json()["row"]["warnings"] == []

    # AI全栈未选展区分类应报错拦截
    fields["sub_zone"] = ""
    r = await client.post("/api/admin/import/ppt/revalidate",
                          json={"fields": fields}, headers=admin_headers)
    assert r.json()["row"]["status"] == "error"
    assert any("展区分类" in e for e in r.json()["row"]["blocking_errors"])


async def test_ppt_commit_flow(client, isolated_lib, admin_headers):
    """抽取 → 管理员补齐必填字段(编号/展台/领域/简介)→ 走既有 commit 入库。"""
    content = build_pptx([{"title": "AI视觉质检", "texts": ["质量控制部"]}])
    fields = (await upload_ppt(client, content, admin_headers)).json()["fields"]
    # 服务端复核要求必填齐全:与真实 UI 一致,管理员补全后才能提交
    fields.update({"id": "T021", "booth_id": "A12", "field": "人工智能", "summary": "测试简介", "onsite_experts": "王现场"})
    row = {"row_id": 1, "sheet": "tech", "status": "ok", "errors": [], "data": fields}
    r = await client.post("/api/admin/import/commit",
                          json={"rows": [row]}, headers=admin_headers)
    assert r.status_code == 200
    assert r.json()["added"]["techs"] == 1
    lib = load_library()  # 读隔离目录,证明写回
    assert any(t["id"] == "T021" and t["name"] == "AI视觉质检" for t in lib["techs"])


def _make_png(width: int, height: int, color: tuple[int, int, int]) -> bytes:
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (width, height), color).save(buf, format="PNG")
    return buf.getvalue()


def _build_pptx_with_media(slides_spec) -> bytes:
    """支持标题、文本、表格与内嵌图片的 PPT 构造器。"""
    from pptx.util import Inches

    prs = Presentation()
    for spec in slides_spec:
        slide = prs.slides.add_slide(prs.slide_layouts[1])
        if spec.get("title") is not None:
            slide.shapes.title.text = spec["title"]
        body = slide.placeholders[1]
        for i, text in enumerate(spec.get("texts", [])):
            if i == 0:
                body.text_frame.text = text
            else:
                body.text_frame.add_paragraph().text = text
        for table_rows in spec.get("tables", []):
            rows, cols = len(table_rows), len(table_rows[0])
            table = slide.shapes.add_table(rows, cols, Inches(1), Inches(2), Inches(6), Inches(1.5)).table
            for r_idx, row_vals in enumerate(table_rows):
                for c_idx, val in enumerate(row_vals):
                    table.cell(r_idx, c_idx).text = val
        for img_bytes in spec.get("images", []):
            slide.shapes.add_picture(io.BytesIO(img_bytes), Inches(1), Inches(3), width=Inches(3))
    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


async def test_extract_slides_reads_tables_and_filters_images():
    """表格文字应被提取;有效大图转 JPEG data URL,小图标与跨 3 页重复装饰图被过滤。"""
    from app.ppt_importer import extract_slides

    big_chart = _make_png(400, 300, (10, 120, 220))
    tiny_icon = _make_png(48, 48, (200, 200, 200))
    repeat_decor = _make_png(300, 200, (240, 240, 10))

    content = _build_pptx_with_media([
        {"title": "智能质检方案", "texts": ["质量控制部"], "images": [repeat_decor, tiny_icon]},
        {
            "title": "核心指标",
            "tables": [[["指标", "提升幅度"], ["漏检率", "下降 85%"]]],
            "images": [big_chart, repeat_decor],
        },
        {"title": "落地案例", "texts": ["产线试点"], "images": [repeat_decor]},
    ])
    slides = extract_slides(content)
    # 表格文字成功进入 texts
    assert any("漏检率 | 下降 85%" in line for line in slides[1]["texts"])
    # 第 1/3 页仅含小图标与 3 页重复装饰图,过滤后为 0;第 2 页保留有效大图
    assert slides[0]["images"] == []
    assert slides[2]["images"] == []
    assert len(slides[1]["images"]) == 1
    assert slides[1]["images"][0]["data_url"].startswith("data:image/jpeg;base64,")


async def test_parse_ppt_uses_vision_model_for_images(tmp_path, monkeypatch):
    """真实模式下含图 PPT 且配置独立视觉模型时,走多模态 complete_json 并强制清空 id/booth_id。"""
    from app import ppt_importer
    from app.config import settings

    monkeypatch.setenv("INNOVATION_LLM_CONFIG_FILE", str(tmp_path / "llm.json"))
    monkeypatch.setattr(settings, "mock_ai", False)
    monkeypatch.setattr(settings, "llm_base_url", "https://main.example.com/v1")
    monkeypatch.setattr(settings, "llm_api_key", "sk-main")
    monkeypatch.setattr(settings, "llm_model", "deepseek-chat")
    monkeypatch.setattr(settings, "vision_base_url", "https://vision.example.com/v1")
    monkeypatch.setattr(settings, "vision_api_key", "sk-vision")
    monkeypatch.setattr(settings, "vision_model", "qwen-vl-max")

    calls = []

    async def fake_complete_json(system, user, mock, **kwargs):
        calls.append({"system": system, "user": user, "kwargs": kwargs})
        return {
            "id": "T999",  # 红线:必须被强制清空
            "booth_id": "Z99",  # 红线:必须被强制清空
            "name": "多模态质检平台",
            "field": "人工智能",
            "core_tech": "来自架构图的双阶段缺陷检测网络",
            "cases": "来自图表截图:良率提升 15%",
        }

    monkeypatch.setattr(ppt_importer, "complete_json", fake_complete_json)
    content = _build_pptx_with_media([
        {"title": "多模态质检", "texts": ["质量控制部"], "images": [_make_png(500, 320, (30, 60, 90))]},
    ])
    fields, meta = await ppt_importer.parse_ppt_with_meta(content)

    assert meta == {"mode": "vision_llm", "image_count": 1, "vision_configured": True}
    assert fields["name"] == "多模态质检平台"
    assert fields["department"] == "质量控制部"  # 规则打底保留
    assert fields["core_tech"] == "来自架构图的双阶段缺陷检测网络"
    assert fields["id"] == ""
    assert fields["booth_id"] == ""
    assert len(calls) == 1
    assert calls[0]["kwargs"] == {
        "base_url": "https://vision.example.com/v1",
        "api_key": "sk-vision",
        "model": "qwen-vl-max",
    }
    user_blocks = calls[0]["user"]
    assert isinstance(user_blocks, list)
    assert any(b.get("type") == "image_url" for b in user_blocks)


async def test_parse_ppt_vision_failure_falls_back_to_text_llm(tmp_path, monkeypatch):
    """视觉模型异常时自动回落主文本 LLM,不阻断 PPT 导入。"""
    from app import ppt_importer
    from app.config import settings
    from app.llm import LLMError

    monkeypatch.setenv("INNOVATION_LLM_CONFIG_FILE", str(tmp_path / "llm.json"))
    monkeypatch.setattr(settings, "mock_ai", False)
    monkeypatch.setattr(settings, "llm_base_url", "https://main.example.com/v1")
    monkeypatch.setattr(settings, "llm_api_key", "sk-main")
    monkeypatch.setattr(settings, "llm_model", "deepseek-chat")
    monkeypatch.setattr(settings, "vision_base_url", "")
    monkeypatch.setattr(settings, "vision_api_key", "")
    monkeypatch.setattr(settings, "vision_model", "qwen-vl-max")

    seen_models = []

    async def fake_complete_json(system, user, mock, **kwargs):
        seen_models.append(kwargs.get("model"))
        if kwargs.get("model") == "qwen-vl-max":
            raise LLMError("视觉网关超时")
        return {"summary": "来自纯文本主模型的摘要"}

    monkeypatch.setattr(ppt_importer, "complete_json", fake_complete_json)
    content = _build_pptx_with_media([
        {"title": "储能系统", "texts": ["能源技术部"], "images": [_make_png(400, 300, (12, 34, 56))]},
    ])
    fields, meta = await ppt_importer.parse_ppt_with_meta(content)

    assert seen_models == ["qwen-vl-max", None]
    assert meta["mode"] == "text_llm"
    assert meta["image_count"] == 1
    assert fields["summary"] == "来自纯文本主模型的摘要"


async def test_complete_json_multimodal_retries_without_json_mode(monkeypatch):
    """部分视觉模型对多模态+response_format=json_object 报 400 时,自动退回普通模式解析 JSON。"""
    import httpx
    from app import llm
    from app.config import settings

    monkeypatch.setattr(settings, "mock_ai", False)
    req = httpx.Request("POST", "https://vision.example.com/v1/chat/completions")
    payloads = []

    class FakeClient:
        async def post(self, url, **kwargs):
            payload = kwargs["json"]
            payloads.append(payload)
            if "response_format" in payload:
                return httpx.Response(400, request=req, json={"error": {"message": "response_format unsupported"}})
            return httpx.Response(200, request=req, json={
                "choices": [{"message": {"content": '```json\n{"name": "视觉抽取结果"}\n```'}}],
            })

    monkeypatch.setattr(llm, "_get_client", lambda: FakeClient())
    out = await llm.complete_json(
        "sys",
        [{"type": "text", "text": "hello"}, {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,AA=="}}],
        {},
        base_url="https://vision.example.com/v1",
        api_key="sk-v",
        model="qwen-vl-max",
    )
    assert out == {"name": "视觉抽取结果"}
    assert len(payloads) == 2
    assert payloads[0].get("response_format") == {"type": "json_object"}
    assert "response_format" not in payloads[1]


def test_match_existing_tech_by_id_name_and_none():
    from app.ppt_importer import match_existing_tech

    lib = {
        "techs": [
            {"id": "T001", "name": "自适应协作机器人系统", "department": "智能制造部", "booth_id": "A12"},
            {"id": "T002", "name": "AI视觉质检解决方案", "department": "质量控制部", "booth_id": "B03"},
        ]
    }
    m_id = match_existing_tech(lib, filename="T001_汇报材料.pptx", extracted_name="无关标题")
    assert m_id is not None
    assert m_id["tech_id"] == "T001"
    assert m_id["confidence"] == "high"
    assert m_id["reason"] == "按编号精确匹配"

    m_name = match_existing_tech(
        lib,
        filename="汇报.pptx",
        extracted_name="AI视觉质检解决方案",
        extracted_dept="质量控制部",
    )
    assert m_name is not None
    assert m_name["tech_id"] == "T002"
    assert m_name["reason"] == "按成果名称匹配"

    assert match_existing_tech(lib, filename="全新项目.pptx", extracted_name="量子通信导航系统") is None


async def test_parse_ppt_vision_extracts_image_captions(tmp_path, monkeypatch):
    from app import ppt_importer
    from app.config import settings

    monkeypatch.setenv("INNOVATION_LLM_CONFIG_FILE", str(tmp_path / "llm.json"))
    monkeypatch.setattr(settings, "mock_ai", False)
    monkeypatch.setattr(settings, "llm_base_url", "https://main.example.com/v1")
    monkeypatch.setattr(settings, "llm_api_key", "sk-main")
    monkeypatch.setattr(settings, "llm_model", "deepseek-chat")
    monkeypatch.setattr(settings, "vision_base_url", "https://vision.example.com/v1")
    monkeypatch.setattr(settings, "vision_api_key", "sk-vision")
    monkeypatch.setattr(settings, "vision_model", "qwen-vl-max")

    async def fake_complete_json(system, user, mock, **kwargs):
        return {
            "name": "多模态质检平台",
            "image_captions": {"1": "端边云视觉检测架构图，延迟 <15ms"},
        }

    monkeypatch.setattr(ppt_importer, "complete_json", fake_complete_json)
    content = _build_pptx_with_media([
        {"title": "架构设计", "texts": ["质量控制部"], "images": [_make_png(500, 320, (30, 60, 90))]},
    ])
    _, meta, images, _ = await ppt_importer.parse_ppt_bundle(content, filename="demo.pptx")
    assert meta["mode"] == "vision_llm"
    assert len(images) == 1
    assert images[0]["caption"] == "端边云视觉检测架构图，延迟 <15ms"


async def test_ppt_enrich_media_commit_replace_and_clear(client, isolated_lib, admin_headers):
    """PPT 补充已有成果全链路:识别匹配 → 暂存预览 → 剔除杂图与改图注 → enrich 落盘 → 替换旧图 → clear 清理。"""
    from app.data_store import get_tech

    # 1. 上传含两张有效图的 PPT，文件名命中 T001
    img1 = _make_png(400, 300, (10, 100, 200))
    img2 = _make_png(420, 310, (200, 80, 20))
    content = _build_pptx_with_media([
        {"title": "自适应协作机器人系统", "texts": ["智能制造部"]},
        {"title": "系统架构", "texts": ["端边云协同架构"], "images": [img1]},
        {"title": "产线实拍", "texts": ["装配现场"], "images": [img2]},
    ])
    val_resp = await upload_ppt(client, content, admin_headers, filename="T001_协作机器人.pptx")
    assert val_resp.status_code == 200, val_resp.text
    val = val_resp.json()
    assert val["match"]["tech_id"] == "T001"
    assert val["row"]["action"] == "enrich"
    assert val["row"]["status"] == "ok"
    assert len(val["images"]) == 2

    # 2. 暂存图片预览路由可读，路径穿越返 404
    from app.media_store import resolve_staging_image, resolve_tech_media

    preview = await client.get(val["images"][0]["preview_url"], headers=admin_headers)
    assert preview.status_code == 200
    assert preview.headers["content-type"].startswith("image/jpeg")
    bad_staging = await client.get("/api/admin/media/staging/%2e%2e/secrets.jpg", headers=admin_headers)
    assert bad_staging.status_code == 404
    assert resolve_staging_image("..", "secrets.jpg") is None
    assert resolve_tech_media("_staging", "secrets.jpg") is None

    # 3. 仅保留第一张图并修改图注，以 enrich 模式提交
    kept = dict(val["images"][0])
    kept["caption"] = "核心力控架构图（人工校对）"
    commit_row = {
        "row_id": 1,
        "sheet": "tech",
        "status": "ok",
        "mode": "enrich",
        "errors": [],
        "data": {
            "id": "T001",
            "name": "PPT覆盖名称应被忽略",
            "booth_id": "Z99",
            "core_tech": "七自由度自适应力控算法",
            "cases": "已在电子装配车间试点，节拍提升 20%",
        },
        "media": [{
            "staging_id": kept["staging_id"],
            "filename": kept["filename"],
            "slide_no": kept["slide_no"],
            "slide_title": kept["slide_title"],
            "caption": kept["caption"],
        }],
    }
    commit_resp = await client.post("/api/admin/import/commit", json={"rows": [commit_row]}, headers=admin_headers)
    assert commit_resp.status_code == 200, commit_resp.text
    assert commit_resp.json()["updated"]["techs"] == 1

    # 4. 校验库内 Excel 主台账未被覆盖，PPT 细节与图片成功写入，公开接口可读
    t001 = get_tech(load_library(), "T001")
    assert t001["name"] == "自适应协作机器人系统"
    assert t001["booth_id"] == "A12"
    assert t001["core_tech"] == "七自由度自适应力控算法"
    assert len(t001["media"]) == 1
    assert t001["media"][0]["caption"] == "核心力控架构图（人工校对）"
    old_file = isolated_lib / "media" / t001["media"][0]["file"]
    assert old_file.is_file()

    public_img = await client.get(t001["media"][0]["url"])
    assert public_img.status_code == 200
    assert (await client.get("/api/media/_staging/y.jpg")).status_code == 404

    # 5. 重传新版 PPT 替换旧图，旧文件应被磁盘清理
    img3 = _make_png(440, 320, (50, 180, 90))
    content_v2 = _build_pptx_with_media([
        {"title": "自适应协作机器人系统", "texts": ["智能制造部"]},
        {"title": "新版架构", "texts": ["新一代控制器"], "images": [img3]},
    ])
    val2 = (await upload_ppt(client, content_v2, admin_headers, filename="T001_v2.pptx")).json()
    commit_row2 = {
        "row_id": 1,
        "sheet": "tech",
        "status": "ok",
        "mode": "enrich",
        "errors": [],
        "data": {"id": "T001", "core_tech": "新版力控算法V2"},
        "media": [{
            "staging_id": val2["images"][0]["staging_id"],
            "filename": val2["images"][0]["filename"],
            "slide_no": val2["images"][0]["slide_no"],
            "slide_title": val2["images"][0]["slide_title"],
            "caption": "新版架构图",
        }],
    }
    r2 = await client.post("/api/admin/import/commit", json={"rows": [commit_row2]}, headers=admin_headers)
    assert r2.status_code == 200
    assert not old_file.exists()
    t001_v2 = get_tech(load_library(), "T001")
    assert len(t001_v2["media"]) == 1
    assert (isolated_lib / "media" / t001_v2["media"][0]["file"]).is_file()

    # 6. 清空成果库应同步清理 media/ 目录
    clr = await client.post("/api/admin/library/clear", headers=admin_headers)
    assert clr.status_code == 200
    assert not (isolated_lib / "media").exists()


async def test_ppt_validate_offloads_extract_and_stage_to_thread(client, isolated_lib, admin_headers, monkeypatch):
    """PPT 校验应通过 asyncio.to_thread 卸载 extract_slides 与 stage_ppt_images。"""
    import asyncio
    from app import ppt_importer
    from app.routers import admin as admin_router

    called = []
    real_to_thread = asyncio.to_thread

    async def spy_to_thread(func, *args, **kwargs):
        called.append(func)
        return await real_to_thread(func, *args, **kwargs)

    monkeypatch.setattr(ppt_importer.asyncio, "to_thread", spy_to_thread)
    monkeypatch.setattr(admin_router.asyncio, "to_thread", spy_to_thread)

    content = _build_pptx_with_media([
        {"title": "AI视觉质检", "texts": ["质量控制部"], "images": [_make_png(400, 300, (10, 80, 160))]},
    ])
    r = await upload_ppt(client, content, admin_headers)
    assert r.status_code == 200
    assert ppt_importer.extract_slides in called
    assert admin_router.stage_ppt_images in called


async def test_commit_rejects_duplicate_enrich_tech_id_in_same_batch(client, isolated_lib, admin_headers):
    """同批提交多个 enrich 指向同一 tech id 时直接 400 拒绝，防止后者覆盖前者数据或媒体。"""
    before = {p.name: p.read_bytes() for p in isolated_lib.glob("*.json")}
    r = await client.post(
        "/api/admin/import/commit",
        json={
            "rows": [
                {"row_id": 1, "sheet": "tech", "status": "ok", "mode": "enrich", "data": {"id": "T001", "core_tech": "版本A"}},
                {"row_id": 2, "sheet": "tech", "status": "ok", "mode": "enrich", "data": {"id": "T001", "core_tech": "版本B"}},
            ]
        },
        headers=admin_headers,
    )
    assert r.status_code == 400
    assert "重复" in r.json()["detail"]
    after = {p.name: p.read_bytes() for p in isolated_lib.glob("*.json")}
    assert after == before



async def test_pptx_auto_splits_one_slide_per_tech_and_matches_library(client, isolated_lib, admin_headers):
    """合集 PPT(一页一项技术)在 auto 模式下自动跳过总封面与致谢页,按页拆分并分别匹配库内已有成果与保留各自图示。"""
    img1 = _make_png(400, 300, (10, 120, 220))
    img2 = _make_png(410, 300, (220, 90, 20))
    img3 = _make_png(420, 300, (40, 180, 90))
    content = _build_pptx_with_media([
        {"title": "2026 创新技术展成果汇编", "texts": ["智能制造部"]},
        {"title": "自适应协作机器人系统", "texts": ["柔性装配协作机器人"], "images": [img1]},
        {"title": "AI视觉质检解决方案", "texts": ["表面缺陷在线检测"], "images": [img2]},
        {"title": "高效储能技术", "texts": ["园区微电网削峰填谷"], "images": [img3]},
        {"title": "感谢聆听", "texts": ["欢迎交流"]},
    ])
    r = await upload_ppt(client, content, admin_headers, filename="北研创新技术展合集.pptx")
    assert r.status_code == 200, r.text
    body = r.json()
    items = body["items"]
    assert len(items) == 3
    assert [it["page_range"] for it in items] == ["第 2 页", "第 3 页", "第 4 页"]
    assert [it["match"]["tech_id"] for it in items] == ["T001", "T002", "T003"]
    assert all(len(it["images"]) == 1 for it in items)
    assert all(it["row"]["action"] == "enrich" and it["row"]["status"] == "ok" for it in items)


async def test_pptx_split_mode_per_page_and_single(client, isolated_lib, admin_headers):
    """支持显式指定 split_mode=per_page(每页一项技术)与 single(整份为一项),且每页独立保留图示不受整份8张上限裁剪。"""
    pages = [{"title": "2026 技术成果合集", "texts": ["研发一部"]}]
    for i in range(1, 11):
        pages.append({
            "title": f"全新原型方案{i}",
            "texts": [f"核心技术：方案{i}的关键算法", f"应用场景：产线场景{i}"],
            "images": [_make_png(360 + i * 2, 260, (i * 20 % 255, 100, 180))],
        })
    pages.append({"title": "谢谢观看", "texts": []})
    content = _build_pptx_with_media(pages)

    # 1. per_page: 10 张技术页全部拆出且每张均保留各自 1 张图(总计 10 张 > 8 张单成果上限)
    r_per = await client.post(
        "/api/admin/import/ppt/validate",
        files={"file": ("十项成果.pptx", content, PPT_MEDIA)},
        data={"split_mode": "per_page"},
        headers=admin_headers,
    )
    assert r_per.status_code == 200, r_per.text
    items = r_per.json()["items"]
    assert len(items) == 10
    assert items[0]["fields"]["name"] == "全新原型方案1"
    assert items[0]["fields"]["department"] == "研发一部"
    assert items[-1]["fields"]["name"] == "全新原型方案10"
    assert all(len(it["images"]) == 1 for it in items)

    # 2. single: 强制合并为 1 项成果
    r_single = await client.post(
        "/api/admin/import/ppt/validate",
        files={"file": ("十项成果.pptx", content, PPT_MEDIA)},
        data={"split_mode": "single"},
        headers=admin_headers,
    )
    assert r_single.status_code == 200, r_single.text
    assert len(r_single.json()["items"]) == 1


async def test_pptx_blank_layout_textbox_title_fallback(client, isolated_lib, admin_headers):
    """使用空白版式自由文本框(无标题占位符)制作的一页一技术 PPT 也能正确提取标题并拆分。"""
    from pptx.util import Inches

    prs = Presentation()
    blank_layout = prs.slide_layouts[6]
    for title, desc in [
        ("自适应协作机器人系统", "核心技术：七自由度自适应力控"),
        ("AI视觉质检解决方案", "核心技术：少样本视觉缺陷检测"),
    ]:
        slide = prs.slides.add_slide(blank_layout)
        tb_title = slide.shapes.add_textbox(Inches(0.6), Inches(0.4), Inches(8), Inches(0.8))
        tb_title.text_frame.text = title
        tb_body = slide.shapes.add_textbox(Inches(0.6), Inches(1.5), Inches(8), Inches(2.0))
        tb_body.text_frame.text = desc

    buf = io.BytesIO()
    prs.save(buf)

    r = await upload_ppt(client, buf.getvalue(), admin_headers, filename="自由排版合集.pptx")
    assert r.status_code == 200, r.text
    items = r.json()["items"]
    assert len(items) == 2
    assert [it["fields"]["name"] for it in items] == ["自适应协作机器人系统", "AI视觉质检解决方案"]
    assert [it["match"]["tech_id"] for it in items] == ["T001", "T002"]
