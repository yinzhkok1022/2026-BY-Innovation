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
    """把真实库复制到临时目录,并通过 INNOVATION_DATA_DIR 隔离写回。"""
    src = Path(__file__).parents[2] / "data"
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
    content = build_pptx([{"title": "AI视觉质检", "texts": ["质量控制部"]}])
    r = await upload_ppt(client, content, admin_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["fields"]["name"] == "AI视觉质检"
    assert body["fields"]["department"] == "质量控制部"
    assert body["row"]["status"] == "error"
    errors = ";".join(body["row"]["errors"])
    assert "技术编号" in errors and "展台编号" in errors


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
    """编辑后的卡片提交前必须在服务端重新校验(展台引用不得写穿)。"""
    fields = {"id": "T021", "name": "AI视觉质检", "department": "质量控制部",
              "field": "人工智能", "summary": "简介", "booth_id": "Z99"}
    r = await client.post("/api/admin/import/ppt/revalidate",
                          json={"fields": fields}, headers=admin_headers)
    assert r.status_code == 200
    row = r.json()["row"]
    assert row["status"] == "error"
    assert any("展台编号" in e for e in row["errors"])

    fields["booth_id"] = "A12"
    r = await client.post("/api/admin/import/ppt/revalidate",
                          json={"fields": fields}, headers=admin_headers)
    assert r.json()["row"]["status"] != "error"


async def test_ppt_commit_flow(client, isolated_lib, admin_headers):
    """抽取 → 管理员补齐必填字段(编号/展台/领域/简介)→ 走既有 commit 入库。"""
    content = build_pptx([{"title": "AI视觉质检", "texts": ["质量控制部"]}])
    fields = (await upload_ppt(client, content, admin_headers)).json()["fields"]
    # 服务端复核要求必填齐全:与真实 UI 一致,管理员补全后才能提交
    fields.update({"id": "T021", "booth_id": "A12", "field": "人工智能", "summary": "测试简介"})
    row = {"row_id": 1, "sheet": "tech", "status": "ok", "errors": [], "data": fields}
    r = await client.post("/api/admin/import/commit",
                          json={"rows": [row]}, headers=admin_headers)
    assert r.status_code == 200
    assert r.json()["added"]["techs"] == 1
    lib = load_library()  # 读隔离目录,证明写回
    assert any(t["id"] == "T021" and t["name"] == "AI视觉质检" for t in lib["techs"])
