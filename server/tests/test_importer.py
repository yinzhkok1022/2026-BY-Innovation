"""Excel 三表导入的契约测试(模板/校验/合并)。"""

import io
import shutil
from pathlib import Path

import openpyxl
import pytest

from app.data_store import get_tech, load_library

HEADERS = {
    "tech": ["技术编号", "技术名称", "所属部门", "技术领域", "技术简介", "核心技术",
             "解决的问题", "应用场景", "技术优势", "落地案例", "展台编号"],
    "booth": ["展台编号", "展台名称", "所属部门", "展区名称", "展台位置", "展台简介"],
    "expert": ["专家编号", "专家姓名", "所属部门", "职务", "联系方式", "专业方向",
               "关联展台编号", "交流时间"],
}


@pytest.fixture
def isolated_lib(tmp_path, monkeypatch):
    """把真实库复制到临时目录,并通过 INNOVATION_DATA_DIR 隔离写回。"""
    src = Path(__file__).parents[2] / "data"
    dst = tmp_path / "data"
    shutil.copytree(src, dst)
    monkeypatch.setenv("INNOVATION_DATA_DIR", str(dst))
    return dst


def build_workbook(tech_rows=(), booth_rows=(), expert_rows=()):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "技术成果"
    ws.append(HEADERS["tech"])
    for row in tech_rows:
        ws.append(row)
    for title, headers, rows in (
        ("展台", HEADERS["booth"], booth_rows),
        ("专家", HEADERS["expert"], expert_rows),
    ):
        sheet = wb.create_sheet(title)
        sheet.append(headers)
        for row in rows:
            sheet.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def make_tech_row(**overrides):
    values = {
        "技术编号": "T021", "技术名称": "测试新成果", "所属部门": "智能制造部",
        "技术领域": "人工智能", "技术简介": "测试用简介", "核心技术": "测试核心技术",
        "解决的问题": "测试问题", "应用场景": "测试场景", "技术优势": "测试优势",
        "落地案例": "测试案例", "展台编号": "A12",
    }
    values.update(overrides)
    return [values[h] for h in HEADERS["tech"]]


def upload(client, content, filename="导入.xlsx"):
    return client.post(
        "/api/admin/import/validate",
        files={"file": (filename, content,
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )


async def test_template_has_verbatim_headers_and_example(client):
    r = await client.get("/api/admin/template")
    assert r.status_code == 200
    wb = openpyxl.load_workbook(io.BytesIO(r.content))
    assert wb.sheetnames == ["技术成果", "展台", "专家"]
    sheet_key = {"技术成果": "tech", "展台": "booth", "专家": "expert"}
    for title, key in sheet_key.items():
        headers = [c.value for c in wb[title][1]]
        assert headers == HEADERS[key]
    tech_example = [c.value for c in wb["技术成果"][2]]
    assert tech_example[0] == "T001"
    assert tech_example[1] == "自适应协作机器人系统"
    assert tech_example[-1] == "A12"


async def test_validate_catches_errors(client):
    content = build_workbook(tech_rows=[
        make_tech_row(),                                   # 行1 合法
        make_tech_row(技术编号="T022", 技术名称=None),      # 行2 名称缺失
        make_tech_row(技术编号="T023", 展台编号="Z99"),     # 行3 展台不存在
        make_tech_row(技术编号="T021"),                     # 行4 与行1 重复
    ])
    r = await upload(client, content)
    assert r.status_code == 200
    body = r.json()
    assert body["summary"]["error"] == 3
    assert body["rows"][0]["status"] == "ok"
    statuses = [row["status"] for row in body["rows"]]
    assert statuses == ["ok", "error", "error", "error"]


async def test_validate_warns_unknown_department(client):
    content = build_workbook(tech_rows=[make_tech_row(所属部门="未来技术部")])
    body = (await upload(client, content)).json()
    assert body["summary"]["warning"] == 1
    assert body["rows"][0]["status"] == "warning"
    assert body["rows"][0]["data"]  # warning 行仍返回 data


async def test_validate_flags_existing_library_id(client):
    content = build_workbook(tech_rows=[make_tech_row(技术编号="T001")])
    body = (await upload(client, content)).json()
    assert body["rows"][0]["status"] == "error"


async def test_commit_merges_and_new_department(client, isolated_lib):
    content = build_workbook(tech_rows=[make_tech_row(所属部门="未来技术部")])
    validate_body = (await upload(client, content)).json()
    ok_rows = [row for row in validate_body["rows"] if row["status"] != "error"]
    r = await client.post("/api/admin/import/commit", json={"rows": ok_rows})
    assert r.status_code == 200
    result = r.json()
    assert result["added"]["techs"] == 1
    assert result["added"]["departments"] == ["未来技术部"]
    assert result["skipped"] == 0
    lib = load_library()  # 读的是隔离目录,证明已写回
    assert get_tech(lib, "T021") is not None
    assert "未来技术部" in lib["departments"]


async def test_commit_skips_duplicate_ids(client, isolated_lib):
    content = build_workbook(tech_rows=[make_tech_row()])
    validate_body = (await upload(client, content)).json()
    ok_rows = [row for row in validate_body["rows"] if row["status"] != "error"]
    first = await client.post("/api/admin/import/commit", json={"rows": ok_rows})
    assert first.json()["added"]["techs"] == 1
    second = await client.post("/api/admin/import/commit", json={"rows": ok_rows})
    assert second.json()["added"]["techs"] == 0
    assert second.json()["skipped"] == 1


async def test_validate_rejects_non_xlsx(client):
    r = await upload(client, b"this is not excel", filename="bad.xlsx")
    assert r.status_code == 400
