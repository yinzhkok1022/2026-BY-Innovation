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


def upload(client, content, filename="导入.xlsx", headers=None):
    return client.post(
        "/api/admin/import/validate",
        files={"file": (filename, content,
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        headers=headers,
    )


async def test_template_has_verbatim_headers_and_example(client, admin_headers):
    r = await client.get("/api/admin/template", headers=admin_headers)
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


async def test_validate_catches_errors(client, admin_headers):
    content = build_workbook(tech_rows=[
        make_tech_row(),                                   # 行1 合法
        make_tech_row(技术编号="T022", 技术名称=None),      # 行2 名称缺失
        make_tech_row(技术编号="T023", 展台编号="Z99"),     # 行3 展台不存在
        make_tech_row(技术编号="T021"),                     # 行4 与行1 重复
    ])
    r = await upload(client, content, headers=admin_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["summary"]["error"] == 3
    assert body["rows"][0]["status"] == "ok"
    statuses = [row["status"] for row in body["rows"]]
    assert statuses == ["ok", "error", "error", "error"]


async def test_validate_warns_unknown_department(client, admin_headers):
    content = build_workbook(tech_rows=[make_tech_row(所属部门="未来技术部")])
    body = (await upload(client, content, headers=admin_headers)).json()
    assert body["summary"]["warning"] == 1
    assert body["rows"][0]["status"] == "warning"
    assert body["rows"][0]["data"]  # warning 行仍返回 data


async def test_validate_error_row_id_does_not_block_valid_row(client, admin_headers):
    """error 行的编号不占用重复集合:后续同编号的合法行不得被误判重复。"""
    content = build_workbook(tech_rows=[
        make_tech_row(技术编号="T500", 技术名称=None),  # 行1 缺名称 → error
        make_tech_row(技术编号="T500"),                 # 行2 合法,应放行
    ])
    body = (await upload(client, content, headers=admin_headers)).json()
    statuses = [row["status"] for row in body["rows"]]
    assert statuses == ["error", "ok"]


async def test_validate_tech_referencing_broken_booth_is_error(client, admin_headers):
    """技术行引用批次内"自身校验失败"的展台时,技术行必须报错(该展台不会入库)。"""
    content = build_workbook(
        tech_rows=[make_tech_row(技术编号="T500", 展台编号="Z10")],
        booth_rows=[["Z10", None, "智能制造部", "AI技术区", "一层东侧", "简介"]],  # 名称缺失
    )
    body = (await upload(client, content, headers=admin_headers)).json()
    by_sheet = {row["sheet"]: row for row in body["rows"]}
    assert by_sheet["booth"]["status"] == "error"
    assert by_sheet["tech"]["status"] == "error"
    assert any("Z10" in e for e in by_sheet["tech"]["errors"])


async def test_validate_flags_existing_library_id(client, admin_headers):
    content = build_workbook(tech_rows=[make_tech_row(技术编号="T001")])
    body = (await upload(client, content, headers=admin_headers)).json()
    assert body["rows"][0]["status"] == "error"


async def test_commit_merges_and_new_department(client, isolated_lib, admin_headers):
    content = build_workbook(tech_rows=[make_tech_row(所属部门="未来技术部")])
    validate_body = (await upload(client, content, headers=admin_headers)).json()
    ok_rows = [row for row in validate_body["rows"] if row["status"] != "error"]
    r = await client.post("/api/admin/import/commit",
                          json={"rows": ok_rows}, headers=admin_headers)
    assert r.status_code == 200
    result = r.json()
    assert result["added"]["techs"] == 1
    assert result["added"]["departments"] == ["未来技术部"]
    assert result["skipped"] == 0
    lib = load_library()  # 读的是隔离目录,证明已写回
    assert get_tech(lib, "T021") is not None
    assert "未来技术部" in lib["departments"]


async def test_commit_skips_duplicate_ids(client, isolated_lib, admin_headers):
    content = build_workbook(tech_rows=[make_tech_row()])
    validate_body = (await upload(client, content, headers=admin_headers)).json()
    ok_rows = [row for row in validate_body["rows"] if row["status"] != "error"]
    first = await client.post("/api/admin/import/commit",
                              json={"rows": ok_rows}, headers=admin_headers)
    assert first.json()["added"]["techs"] == 1
    second = await client.post("/api/admin/import/commit",
                               json={"rows": ok_rows}, headers=admin_headers)
    assert second.json()["added"]["techs"] == 0
    assert second.json()["skipped"] == 1


async def test_validate_rejects_non_xlsx(client, admin_headers):
    r = await upload(client, b"this is not excel", filename="bad.xlsx",
                     headers=admin_headers)
    # 非 zip 魔数被上传守卫拦截(415),不再进入 openpyxl 解析
    assert r.status_code == 415


async def test_validate_rejects_wrong_extension(client, admin_headers):
    content = build_workbook(tech_rows=[make_tech_row()])
    r = await upload(client, content, filename="bad.txt", headers=admin_headers)
    assert r.status_code == 415


async def test_validate_rejects_oversized_upload(client, admin_headers, monkeypatch):
    from app.routers import admin as admin_router
    monkeypatch.setattr(admin_router, "_MAX_UPLOAD_BYTES", 16)
    content = build_workbook(tech_rows=[make_tech_row()])
    r = await upload(client, content, headers=admin_headers)
    assert r.status_code == 413
    assert "10MB" in r.json()["detail"] or "上限" in r.json()["detail"]


async def test_imported_tech_is_recommendable(client, isolated_lib, admin_headers):
    """缝合测试:导入成功后,推荐链路与全部技术接口不得因缺字段崩溃(模板无 tags 列)。"""
    content = build_workbook(tech_rows=[make_tech_row()])
    validate_body = (await upload(client, content, headers=admin_headers)).json()
    ok_rows = [row for row in validate_body["rows"] if row["status"] != "error"]
    commit = await client.post("/api/admin/import/commit",
                               json={"rows": ok_rows}, headers=admin_headers)
    assert commit.json()["added"]["techs"] == 1

    recommend_resp = await client.post("/api/recommend", json={"query": "测试新成果"})
    assert recommend_resp.status_code == 200, recommend_resp.text

    techs_resp = await client.get("/api/techs")
    imported = next(t for t in techs_resp.json() if t["id"] == "T021")
    assert isinstance(imported["tags"], list)


async def test_validate_rejects_workbook_without_template_sheets(client, admin_headers):
    """整本工作簿都不含标准表头时,必须显式报错,不得静默返回 0 行成功。"""
    wb = openpyxl.Workbook()
    wb.active.title = "Sheet1"
    wb.active.append(["随便", "什么"])
    buf = io.BytesIO()
    wb.save(buf)
    r = await upload(client, buf.getvalue(), filename="wrong.xlsx",
                     headers=admin_headers)
    assert r.status_code == 400
    assert "模板" in r.json()["detail"]


# ---- commit 服务端复核(P0-2):客户端回传的 rows 一律不可信 ----


def make_commit_data(**overrides):
    data = {
        "id": "T021", "name": "测试新成果", "department": "智能制造部", "field": "人工智能",
        "summary": "测试用简介", "core_tech": "测试核心技术", "problems": "测试问题",
        "scenarios": "测试场景", "advantages": "测试优势", "cases": "测试案例",
        "booth_id": "A12",
    }
    data.update(overrides)
    return data


def commit_payload(rows):
    return {"rows": [
        {"row_id": index + 1, "sheet": row["sheet"], "status": row.get("status", "ok"),
         "errors": [], "data": row["data"]}
        for index, row in enumerate(rows)
    ]}


def library_snapshot(directory):
    return {p.name: p.read_bytes() for p in directory.glob("*.json")}


async def test_commit_rejects_malformed_rows_without_writing(client, isolated_lib, admin_headers):
    """绕过 validate 直接提交残缺行时,服务端复核必须 400 且不落库。"""
    before = library_snapshot(isolated_lib)
    r = await client.post("/api/admin/import/commit", json=commit_payload([
        {"sheet": "tech", "data": {"id": "T999", "booth_id": "A12"}},  # 缺名称等必填
    ]), headers=admin_headers)
    assert r.status_code == 400
    assert "必填字段缺失" in r.json()["detail"]
    assert library_snapshot(isolated_lib) == before


async def test_commit_rejects_dangling_booth_reference(client, isolated_lib, admin_headers):
    r = await client.post("/api/admin/import/commit", json=commit_payload([
        {"sheet": "tech", "data": make_commit_data(booth_id="Z99")},
    ]), headers=admin_headers)
    assert r.status_code == 400
    assert "Z99" in r.json()["detail"]


async def test_commit_allows_same_batch_booth_reference(client, isolated_lib, admin_headers):
    """同请求内先提交展台、技术行引用该展台,应当放行。"""
    booth = {"id": "Z99", "name": "新展台", "department": "智能制造部", "location": "新增位置"}
    r = await client.post("/api/admin/import/commit", json=commit_payload([
        {"sheet": "booth", "data": booth},
        {"sheet": "tech", "data": make_commit_data(booth_id="Z99")},
    ]), headers=admin_headers)
    assert r.status_code == 200, r.text
    assert r.json()["added"]["booths"] == 1


async def test_commit_rejects_unknown_sheet(client, admin_headers):
    r = await client.post("/api/admin/import/commit", json={"rows": [
        {"row_id": 1, "sheet": "foo", "status": "ok", "data": {"id": "X1"}},
    ]}, headers=admin_headers)
    assert r.status_code == 422


async def test_commit_strips_injected_fields(client, isolated_lib, admin_headers):
    """data 携带模板外键(注入 tags/x/evil)时,白名单必须剥离。"""
    injected = {**make_commit_data(), "evil": "注入", "tags": ["伪造"], "x": 999}
    r = await client.post("/api/admin/import/commit", json=commit_payload([
        {"sheet": "tech", "data": injected},
    ]), headers=admin_headers)
    assert r.status_code == 200, r.text
    tech = get_tech(load_library(), "T021")
    assert "evil" not in tech and "x" not in tech
    assert tech["tags"] == []


async def test_commit_rejects_overlong_field(client, isolated_lib, admin_headers):
    r = await client.post("/api/admin/import/commit", json=commit_payload([
        {"sheet": "tech", "data": make_commit_data(summary="长" * 2001)},
    ]), headers=admin_headers)
    assert r.status_code == 400
    assert "2000" in r.json()["detail"]


async def test_commit_rejects_over_500_rows(client, admin_headers):
    rows = [{"row_id": i + 1, "sheet": "tech", "status": "ok", "data": {}}
            for i in range(501)]
    r = await client.post("/api/admin/import/commit", json={"rows": rows},
                          headers=admin_headers)
    assert r.status_code == 422


# ---- 占位坐标与批次校验语义(P2-16/P2-17) ----


def make_booth_data(**overrides):
    data = {
        "id": "Z10", "name": "测试新展台", "department": "智能制造部",
        "zone": "AI技术区", "location": "一层东北角", "intro": "测试展台简介",
    }
    data.update(overrides)
    return data


def _rects_overlap(a, b) -> bool:
    ax1, ay1, ax2, ay2 = a
    bx1, by1, bx2, by2 = b
    return ax1 < bx2 and bx1 < ax2 and ay1 < by2 and by1 < ay2


async def test_commit_placeholder_no_overlap_across_batches(client, isolated_lib, admin_headers):
    """分两批各导入一个展台:占位坐标不得叠在同一位置(旧实现两批都放 (4,50))。"""
    for booth_id in ("Z10", "Z11"):
        r = await client.post("/api/admin/import/commit", json=commit_payload([
            {"sheet": "booth", "data": make_booth_data(id=booth_id)},
        ]), headers=admin_headers)
        assert r.status_code == 200, r.text
    lib = load_library()
    placed = [b for b in lib["booths"] if b["id"] in ("Z10", "Z11")]
    assert len(placed) == 2
    first, second = placed
    assert (first["x"], first["y"]) != (second["x"], second["y"])
    assert not _rects_overlap(
        (first["x"], first["y"], first["x"] + first["w"], first["y"] + first["h"]),
        (second["x"], second["y"], second["x"] + second["w"], second["y"] + second["h"]),
    )


async def test_commit_placeholder_rects_never_overlap(client, isolated_lib, admin_headers):
    """单批导入 8 个展台(超过一行 7 格):任意两个占位矩形不得相交,也不得与种子展台相交。"""
    rows = [{"sheet": "booth", "data": make_booth_data(id=f"Z{i:02d}")}
            for i in range(1, 9)]
    r = await client.post("/api/admin/import/commit", json=commit_payload(rows),
                          headers=admin_headers)
    assert r.status_code == 200, r.text
    lib = load_library()
    placed = [b for b in lib["booths"] if b["id"].startswith("Z")]
    assert len(placed) == 8
    new_rects = [(b["x"], b["y"], b["x"] + b["w"], b["y"] + b["h"]) for b in placed]
    for i in range(len(new_rects)):
        for j in range(i + 1, len(new_rects)):
            assert not _rects_overlap(new_rects[i], new_rects[j]), f"占位格 {i} 与 {j} 重叠"
    seed_rects = [
        (b["x"], b["y"], b["x"] + b["w"], b["y"] + b["h"])
        for b in lib["booths"] if not b["id"].startswith("Z")
    ]
    for seed in seed_rects:
        for new in new_rects:
            assert not _rects_overlap(seed, new)
