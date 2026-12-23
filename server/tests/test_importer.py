"""Excel 单表导入的契约测试(模板/解析/校验/合并/忽略列与安全复核)。"""

import io
import shutil
from pathlib import Path

import openpyxl
import pytest

from app.data_store import get_tech, load_library
from app.importer import HEADERS, IGNORED_HEADERS, TEMPLATE_SHEET_TITLE


@pytest.fixture
def isolated_lib(tmp_path, monkeypatch):
    """把种子夹具复制到临时目录,并通过 INNOVATION_DATA_DIR 隔离写回。"""
    src = Path(__file__).parent / "fixtures" / "seed_data"
    dst = tmp_path / "data"
    shutil.copytree(src, dst)
    monkeypatch.setenv("INNOVATION_DATA_DIR", str(dst))
    return dst


def build_workbook(tech_rows=(), sheet_title=TEMPLATE_SHEET_TITLE, headers=None):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = sheet_title
    ws.append(headers if headers is not None else HEADERS["tech"])
    for row in tech_rows:
        ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def make_tech_row(**overrides):
    values = {
        "部门": "智能制造部",
        "技术第一贡献人": "王工",
        "标题": "测试新成果",
        "技术领域": "人工智能",
        "技术简介": "测试用简介",
        "可解决的业务问题": "测试业务问题",
        "复制/推广情况": "已在2个车间试点推广",
        "推荐理由": "效果显著且易于复用",
        "合作方式": "跨部门联合试点",
        "技术展联系人": "赵助理",
        "现场专家": "林现场",
        "展台编号": "A12",
        "展区": "AI全栈",
        "展区分类": "应用",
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
    assert wb.sheetnames == [TEMPLATE_SHEET_TITLE]
    headers = [c.value for c in wb[TEMPLATE_SHEET_TITLE][1]]
    assert headers == HEADERS["tech"]
    for removed in ("技术编号", "分部推荐排序", "对哪些技术方向有诉求"):
        assert removed not in headers
    tech_example = [c.value for c in wb[TEMPLATE_SHEET_TITLE][2]]
    assert tech_example[0] == "智能制造部"
    assert tech_example[1] == "张老师"
    assert tech_example[2] == "自适应协作机器人系统"
    assert tech_example[-4] == "张老师、李工"
    assert tech_example[-3] == "A12"
    assert tech_example[-2] == "AI全栈"
    assert tech_example[-1] == "应用"


async def test_parse_and_commit_ignore_dropped_columns(client, isolated_lib, admin_headers):
    """「分部推荐排序」「对哪些技术方向有诉求」「技术展联系人」在解析与落库阶段均必须丢弃,其余字段完整保存并自动分配编号。"""
    legacy_headers = HEADERS["tech"] + ["分部推荐排序", "对哪些技术方向有诉求"]
    content = build_workbook(
        headers=legacy_headers,
        tech_rows=[
            make_tech_row(技术展联系人="不保存的联系人") + ["第1名", "不保存的技术诉求"],
        ],
    )
    validate_resp = await upload(client, content, headers=admin_headers)
    assert validate_resp.status_code == 200
    row = validate_resp.json()["rows"][0]
    assert row["status"] == "ok"
    data = row["data"]
    assert data["id"] == "T021"
    assert data["contributor"] == "王工"
    assert data["promotion"] == "已在2个车间试点推广"
    assert data["recommend_reason"] == "效果显著且易于复用"
    assert data["cooperation_mode"] == "跨部门联合试点"
    assert "tech_demands" not in data
    for dropped in IGNORED_HEADERS:
        assert dropped not in data
    assert "不保存的联系人" not in str(data)
    assert "不保存的技术诉求" not in str(data)
    assert "第1名" not in str(data)

    commit_resp = await client.post(
        "/api/admin/import/commit",
        json={"rows": [row]},
        headers=admin_headers,
    )
    assert commit_resp.status_code == 200
    saved = get_tech(load_library(), "T021")
    assert saved is not None
    assert saved["contributor"] == "王工"
    assert saved["promotion"] == "已在2个车间试点推广"
    assert saved["recommend_reason"] == "效果显著且易于复用"
    assert saved["cooperation_mode"] == "跨部门联合试点"
    assert "tech_demands" not in saved
    assert "不保存的联系人" not in str(saved)
    assert "不保存的技术诉求" not in str(saved)
    assert "第1名" not in str(saved)


async def test_parse_recognizes_arbitrary_sheet_name(client, admin_headers):
    """单表导入按表头自动识别工作表,不强依赖固定工作表名,且自动分配技术编号。"""
    content = build_workbook(tech_rows=[make_tech_row()], sheet_title="2026技术征集表")
    r = await upload(client, content, headers=admin_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["summary"]["ok"] == 1
    assert body["rows"][0]["data"]["id"] == "T021"


async def test_validate_catches_errors(client, admin_headers):
    content = build_workbook(tech_rows=[
        make_tech_row(标题="测试新成果"),                                 # 行1 合法 → T021
        make_tech_row(标题=None),                                         # 行2 标题缺失 → error
        make_tech_row(标题="测试新展台成果", 展台编号="Z99"),               # 行3 新展台 → warning(自动占位) → T022
        make_tech_row(标题="测试新成果"),                                 # 行4 与行1 标题重复 → error
    ])
    r = await upload(client, content, headers=admin_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["summary"]["error"] == 2
    assert body["summary"]["warning"] == 1
    assert body["rows"][0]["status"] == "ok"
    assert body["rows"][0]["data"]["id"] == "T021"
    assert body["rows"][2]["data"]["id"] == "T022"
    statuses = [row["status"] for row in body["rows"]]
    assert statuses == ["ok", "error", "warning", "error"]
    assert "标题" in ";".join(body["rows"][1]["errors"])
    assert "占位展台" in ";".join(body["rows"][2]["errors"])
    assert "重复" in ";".join(body["rows"][3]["errors"])


async def test_validate_warns_unknown_department(client, admin_headers):
    content = build_workbook(tech_rows=[make_tech_row(部门="未来技术部")])
    body = (await upload(client, content, headers=admin_headers)).json()
    assert body["summary"]["warning"] == 1
    assert body["rows"][0]["status"] == "warning"
    assert body["rows"][0]["data"]  # warning 行仍返回 data


async def test_validate_error_row_does_not_block_valid_row(client, admin_headers):
    """error 行的标题不占用重复集合也不消耗自动编号:后续同名合法行不得被误判重复。"""
    content = build_workbook(tech_rows=[
        make_tech_row(标题="并发校验测试", 技术简介=None),  # 行1 缺简介 → error
        make_tech_row(标题="并发校验测试"),                 # 行2 合法,应放行并分配 T021
    ])
    body = (await upload(client, content, headers=admin_headers)).json()
    statuses = [row["status"] for row in body["rows"]]
    assert statuses == ["error", "ok"]
    assert body["rows"][1]["data"]["id"] == "T021"


async def test_validate_flags_existing_library_title(client, admin_headers):
    content = build_workbook(tech_rows=[
        make_tech_row(标题="自适应协作机器人系统"),  # 匹配库内 T001 → warning update
        make_tech_row(标题="全新测试成果"),          # 新增 → ok create (T021)
        make_tech_row(标题="全新测试成果"),          # 同批重复 → error
    ])
    body = (await upload(client, content, headers=admin_headers)).json()
    assert body["rows"][0]["status"] == "warning"
    assert body["rows"][0]["action"] == "update"
    assert body["rows"][0]["data"]["id"] == "T001"
    assert "更新台账字段" in ";".join(body["rows"][0]["warnings"])
    assert body["rows"][1]["status"] == "ok"
    assert body["rows"][1]["action"] == "create"
    assert body["rows"][1]["data"]["id"] == "T021"
    assert body["rows"][2]["status"] == "error"


async def test_commit_merges_and_new_department(client, isolated_lib, admin_headers):
    content = build_workbook(tech_rows=[make_tech_row(部门="未来技术部")])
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


async def test_commit_upsert_updates_existing_and_preserves_ppt_fields(client, isolated_lib, admin_headers):
    """Excel 无技术编号列时按标题匹配已有成果更新台账字段,并无损保留已关联的 PPT 细节与图示。"""
    lib_before = load_library()
    t001 = get_tech(lib_before, "T001")
    t001["media"] = [{
        "id": "img-1",
        "file": "T001/1_demo.jpg",
        "url": "/api/media/T001/1_demo.jpg",
        "slide_no": 2,
        "slide_title": "架构图",
        "caption": "端边云协作架构",
    }]
    from app.data_store import save_library
    save_library(lib_before)

    content = build_workbook(tech_rows=[
        make_tech_row(
            标题="自适应协作机器人系统",
            展台编号="B03",
            技术第一贡献人="李新工",
            技术简介="Excel 更新后的最新简介",
        ),
    ])
    validate_body = (await upload(client, content, headers=admin_headers)).json()
    ok_rows = [row for row in validate_body["rows"] if row["status"] != "error"]
    r = await client.post("/api/admin/import/commit",
                          json={"rows": ok_rows}, headers=admin_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["added"]["techs"] == 0
    assert body["updated"]["techs"] == 1
    assert body["skipped"] == 0

    updated = get_tech(load_library(), "T001")
    assert updated["name"] == "自适应协作机器人系统"
    assert updated["summary"] == "Excel 更新后的最新简介"
    assert updated["booth_id"] == "B03"
    assert updated["contributor"] == "李新工"
    assert updated["core_tech"] == "协作控制算法"
    assert updated["scenarios"]
    assert updated["advantages"]
    assert updated["cases"]
    assert updated["media"][0]["caption"] == "端边云协作架构"


async def test_commit_create_mode_skips_duplicate_ids(client, isolated_lib, admin_headers):
    """create 模式下重复提交同一新编号时计入 skipped(防双击)。"""
    content = build_workbook(tech_rows=[make_tech_row()])
    validate_body = (await upload(client, content, headers=admin_headers)).json()
    ok_rows = [{**row, "mode": "create"} for row in validate_body["rows"] if row["status"] != "error"]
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


async def test_imported_tech_is_recommendable_and_viewable(client, isolated_lib, admin_headers):
    """缝合测试:导入成功后,推荐链路、详情接口与全部技术接口均可用且支持新字段检索。"""
    content = build_workbook(tech_rows=[
        make_tech_row(推荐理由="光子计算协同"),
    ])
    validate_body = (await upload(client, content, headers=admin_headers)).json()
    ok_rows = [row for row in validate_body["rows"] if row["status"] != "error"]
    commit = await client.post("/api/admin/import/commit",
                               json={"rows": ok_rows}, headers=admin_headers)
    assert commit.json()["added"]["techs"] == 1

    recommend_resp = await client.post("/api/recommend", json={"query": "光子计算协同"})
    assert recommend_resp.status_code == 200, recommend_resp.text
    assert any(c["tech_id"] == "T021" for c in recommend_resp.json()["cards"])

    detail_resp = await client.get("/api/techs/T021")
    assert detail_resp.status_code == 200
    detail = detail_resp.json()
    assert detail["tech"]["contributor"] == "王工"
    assert detail["tech"]["cooperation_mode"] == "跨部门联合试点"
    assert len(detail["suggested_questions"]) == 3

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
        "name": "测试新成果",
        "department": "智能制造部",
        "contributor": "王工",
        "onsite_experts": "林现场",
        "field": "人工智能",
        "summary": "测试用简介",
        "problems": "测试问题",
        "promotion": "测试推广情况",
        "recommend_reason": "测试推荐理由",
        "cooperation_mode": "测试合作方式",
        "booth_id": "A12",
        "zone": "AI全栈",
        "sub_zone": "应用",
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
        {"sheet": "tech", "data": {"id": "T999", "booth_id": "A12"}},  # 缺标题等必填
    ]), headers=admin_headers)
    assert r.status_code == 400
    assert "必填字段缺失" in r.json()["detail"]
    assert library_snapshot(isolated_lib) == before


async def test_commit_auto_creates_placeholder_booth_when_missing(client, isolated_lib, admin_headers):
    """库中尚未存在的展台编号应自动创建不重叠的占位展台,同批多行复用同一新展台只建一次。"""
    r = await client.post("/api/admin/import/commit", json=commit_payload([
        {"sheet": "tech", "data": make_commit_data(id="T021", booth_id="Z99")},
        {"sheet": "tech", "data": make_commit_data(id="T022", booth_id="Z99")},
    ]), headers=admin_headers)
    assert r.status_code == 200, r.text
    added = r.json()["added"]
    assert added["techs"] == 2
    assert added["booths"] == ["Z99"]
    lib = load_library()
    booth = next(b for b in lib["booths"] if b["id"] == "Z99")
    assert 0 <= booth["x"] and booth["x"] + booth["w"] <= 100
    assert 0 <= booth["y"] and booth["y"] + booth["h"] <= 60


async def test_empty_library_import_creates_booths_and_departments(client, tmp_path, monkeypatch, admin_headers):
    """四表清空为 [] 后,直接导入含全新展台与部门的 Excel 应顺利入库,且仅从「现场专家」生成展台专家(不含第一贡献人)。"""
    from app.data_store import save_library

    monkeypatch.setenv("INNOVATION_DATA_DIR", str(tmp_path))
    save_library({"techs": [], "booths": [], "experts": [], "departments": []})

    content = build_workbook(tech_rows=[
        make_tech_row(标题="成果甲", 部门="新部门甲", 展台编号="N01", 技术第一贡献人="贡献甲", 现场专家="张三、李四"),
        make_tech_row(标题="成果乙", 部门="新部门乙", 展台编号="N02", 技术第一贡献人="贡献乙", 现场专家="王五"),
        make_tech_row(标题="成果丙", 部门="新部门甲", 展台编号="N01", 技术第一贡献人="贡献丙", 现场专家="张三"),
    ])
    validate_body = (await upload(client, content, headers=admin_headers)).json()
    assert validate_body["summary"]["error"] == 0
    assert [row["data"]["id"] for row in validate_body["rows"]] == ["T001", "T002", "T003"]
    r = await client.post("/api/admin/import/commit",
                          json={"rows": validate_body["rows"]}, headers=admin_headers)
    assert r.status_code == 200
    assert r.json()["added"]["experts"] == ["张三", "李四", "王五"]
    lib = load_library()
    assert len(lib["techs"]) == 3
    assert {b["id"] for b in lib["booths"]} == {"N01", "N02"}
    assert set(lib["departments"]) == {"新部门甲", "新部门乙"}
    assert [(e["id"], e["name"], e["booth_id"], e["title"]) for e in lib["experts"]] == [
        ("E001", "张三", "N01", "现场专家"),
        ("E002", "李四", "N01", "现场专家"),
        ("E003", "王五", "N02", "现场专家"),
    ]
    # 第一贡献人保留在 tech.contributor，不得混入 experts.json
    assert all(e["name"] not in {"贡献甲", "贡献乙", "贡献丙"} for e in lib["experts"])
    b1, b2 = lib["booths"]
    assert (b1["x"], b1["y"]) != (b2["x"], b2["y"])


async def test_commit_rejects_unknown_sheet(client, admin_headers):
    for bad_sheet in ("foo", "booth", "expert"):
        r = await client.post("/api/admin/import/commit", json={"rows": [
            {"row_id": 1, "sheet": bad_sheet, "status": "ok", "data": {"id": "X1"}},
        ]}, headers=admin_headers)
        assert r.status_code == 422


async def test_commit_strips_injected_and_ignored_fields(client, isolated_lib, admin_headers):
    """data 携带模板外键或被丢弃列时,白名单必须剥离。"""
    injected = {
        **make_commit_data(id="T021"),
        "evil": "注入",
        "tags": ["伪造"],
        "x": 999,
        "分部推荐排序": "1",
        "对哪些技术方向有诉求": "不应保留",
        "tech_demands": "不应保留",
        "技术展联系人": "张三",
        "dept_rank": "1",
        "expo_contact": "张三",
    }
    r = await client.post("/api/admin/import/commit", json=commit_payload([
        {"sheet": "tech", "data": injected},
    ]), headers=admin_headers)
    assert r.status_code == 200, r.text
    tech = get_tech(load_library(), "T021")
    for forbidden in (
        "evil", "x", "分部推荐排序", "对哪些技术方向有诉求",
        "tech_demands", "技术展联系人", "dept_rank", "expo_contact",
    ):
        assert forbidden not in tech
    assert tech["tags"] == []


async def test_commit_rejects_overlong_field(client, isolated_lib, admin_headers):
    ok_resp = await client.post("/api/admin/import/commit", json=commit_payload([
        {"sheet": "tech", "data": make_commit_data(id="T300", summary="长" * 3000)},
    ]), headers=admin_headers)
    assert ok_resp.status_code == 200, ok_resp.text

    content = build_workbook(tech_rows=[make_tech_row(标题="超长简介成果", 技术简介="长" * 3001)])
    val_resp = await upload(client, content, headers=admin_headers)
    assert val_resp.status_code == 200
    assert val_resp.json()["rows"][0]["status"] == "error"
    assert "3000" in ";".join(val_resp.json()["rows"][0]["errors"])

    r = await client.post("/api/admin/import/commit", json=commit_payload([
        {"sheet": "tech", "data": make_commit_data(id="T301", summary="长" * 3001)},
    ]), headers=admin_headers)
    assert r.status_code == 400
    assert "3000" in r.json()["detail"]


async def test_commit_rejects_over_500_rows(client, admin_headers):
    rows = [{"row_id": i + 1, "sheet": "tech", "status": "ok", "data": {}}
            for i in range(501)]
    r = await client.post("/api/admin/import/commit", json={"rows": rows},
                          headers=admin_headers)
    assert r.status_code == 422


async def test_validate_and_commit_zone_rules(client, isolated_lib, admin_headers):
    """四大展区 + AI全栈三分类校验、旧表兼容兜底、非 AI全栈忽略分类、同展台冲突首条优先。"""
    content = build_workbook(tech_rows=[
        make_tech_row(标题="展区测试1", 展台编号="Z01", 展区="不存在展区", 展区分类=""),
        make_tech_row(标题="展区测试2", 展台编号="Z02", 展区="AI全栈", 展区分类=""),
        make_tech_row(标题="展区测试3", 展台编号="Z03", 展区="AI全栈", 展区分类="非法分类"),
        make_tech_row(标题="展区测试4", 展台编号="Z04", 展区="安全", 展区分类="应用"),
        make_tech_row(标题="展区测试5", 展台编号="Z05", 展区="生态", 展区分类=""),
        make_tech_row(标题="展区测试6", 展台编号="Z05", 展区="综合", 展区分类=""),
        make_tech_row(部门="新材料研究院", 标题="未知实验装置", 技术领域="材料", 展台编号="Z06", 展区="", 展区分类=""),
    ])
    val_resp = await upload(client, content, headers=admin_headers)
    assert val_resp.status_code == 200
    body = val_resp.json()
    assert [r["status"] for r in body["rows"]] == [
        "error", "error", "error", "warning", "warning", "warning", "warning",
    ]
    assert "无效" in ";".join(body["rows"][0]["blocking_errors"])
    assert "必须填写" in ";".join(body["rows"][1]["blocking_errors"])
    assert "无效" in ";".join(body["rows"][2]["blocking_errors"])
    assert "自动忽略" in ";".join(body["rows"][3]["warnings"])
    assert "沿用首个" in ";".join(body["rows"][5]["warnings"])
    assert "自动归类" in ";".join(body["rows"][6]["warnings"])

    # 篡改后直接 commit 必须被服务端 check_commit_row 拦截
    bad_commit = await client.post("/api/admin/import/commit", json=commit_payload([
        {"sheet": "tech", "data": make_commit_data(id="T032", booth_id="Z02", zone="AI全栈", sub_zone="")},
    ]), headers=admin_headers)
    assert bad_commit.status_code == 400
    assert "展区分类" in bad_commit.json()["detail"]

    ok_rows = [r for r in body["rows"] if r["status"] != "error"]
    commit_resp = await client.post("/api/admin/import/commit", json={"rows": ok_rows}, headers=admin_headers)
    assert commit_resp.status_code == 200, commit_resp.text

    booths = {b["id"]: b for b in load_library()["booths"]}
    assert (booths["Z04"]["zone"], booths["Z04"]["sub_zone"]) == ("安全", "")
    assert (booths["Z05"]["zone"], booths["Z05"]["sub_zone"]) == ("生态", "")
    assert (booths["Z06"]["zone"], booths["Z06"]["sub_zone"]) == ("综合", "")
    # 展区信息保存在 booths.json，不冗余写入 techs.json
    saved_z04 = get_tech(load_library(), ok_rows[0]["data"]["id"])
    assert "zone" not in saved_z04 and "sub_zone" not in saved_z04


async def test_explicit_zone_overrides_prior_inferred_zone_in_same_batch(client, isolated_lib, admin_headers):
    """同展台第 1 行未填展区（兜底猜测），第 2 行显式填展区时，必须以显式展区为准而非被前面猜测反压。"""
    content = build_workbook(tech_rows=[
        make_tech_row(
            展台编号="Z10", 部门="新材料研究院",
            标题="未知实验装置A", 技术领域="材料", 展区="", 展区分类="",
        ),
        make_tech_row(
            标题="安全方案B", 展台编号="Z10", 展区="安全", 展区分类="",
        ),
        make_tech_row(
            标题="延续方案C", 展台编号="Z10", 展区="", 展区分类="",
        ),
        make_tech_row(
            标题="冲突方案D", 展台编号="Z10", 展区="生态", 展区分类="",
        ),
    ])
    val_resp = await upload(client, content, headers=admin_headers)
    assert val_resp.status_code == 200
    rows = val_resp.json()["rows"]
    assert all(r["status"] != "error" for r in rows)
    # 第 2 行显式填“安全”不得被第 1 行隐式推断“综合”误判冲突
    assert not any("沿用首个" in w for w in rows[1]["warnings"])
    # 第 3 行未填展区应沿用第 2 行的显式“安全”
    assert any("安全" in w for w in rows[2]["warnings"])
    # 第 4 行与第 2 行显式展区冲突，应提示沿用首个“安全”
    assert any("沿用首个" in w and "安全" in w for w in rows[3]["warnings"])

    commit_resp = await client.post("/api/admin/import/commit", json={"rows": rows}, headers=admin_headers)
    assert commit_resp.status_code == 200, commit_resp.text
    booths = {b["id"]: b for b in load_library()["booths"]}
    assert (booths["Z10"]["zone"], booths["Z10"]["sub_zone"]) == ("安全", "")


async def test_error_row_does_not_pollute_batch_booth_zones(client, isolated_lib, admin_headers):
    """存在 blocking errors 的行不得写入 batch_booth_zones，避免污染后续同展台合法行。"""
    content = build_workbook(tech_rows=[
        make_tech_row(标题=None, 展台编号="Z11", 展区="安全", 展区分类=""),
        make_tech_row(标题="合法生态成果", 展台编号="Z11", 展区="生态", 展区分类=""),
        make_tech_row(
            标题=None, 展台编号="Z12",
            部门="能源技术部", 技术领域="新能源", 展区="", 展区分类="",
        ),
        make_tech_row(
            展台编号="Z12",
            部门="新材料研究院", 标题="未知实验装置B", 技术领域="材料", 展区="", 展区分类="",
        ),
    ])
    val_resp = await upload(client, content, headers=admin_headers)
    assert val_resp.status_code == 200
    rows = val_resp.json()["rows"]
    assert [r["status"] for r in rows] == ["error", "warning", "error", "warning"]
    # Z11 第 2 行不应被第 1 行 error 污染而报冲突
    assert not any("沿用首个" in w for w in rows[1]["warnings"])
    # Z12 第 4 行不应沿用第 3 行 error 的推断“生态”，应按自身归类为“综合”
    assert any("自动归类" in w and "综合" in w for w in rows[3]["warnings"])


async def test_validate_warns_existing_booth_zone_change(client, isolated_lib, admin_headers):
    """显式填写展区与已有展台规范化展区不一致时，应给出改区 warning；一致时无 warning。"""
    content = build_workbook(tech_rows=[
        make_tech_row(标题="展区一致成果", 展台编号="A12", 展区="AI全栈", 展区分类="应用"),
        make_tech_row(标题="展区变更成果", 展台编号="B03", 展区="安全", 展区分类=""),
    ])
    val_resp = await upload(client, content, headers=admin_headers)
    assert val_resp.status_code == 200
    rows = val_resp.json()["rows"]
    assert rows[0]["status"] == "ok"
    assert rows[0]["warnings"] == []
    assert rows[1]["status"] == "warning"
    assert any("AI全栈 · 应用" in w and "安全" in w and "变更" in w for w in rows[1]["warnings"])


async def test_commit_rejects_duplicate_tech_ids_and_titles_in_same_batch(client, isolated_lib, admin_headers):
    """同批提交出现重复技术编号或无编号重复标题时，服务端直接 400 拒绝且不落库。"""
    before = library_snapshot(isolated_lib)
    r = await client.post("/api/admin/import/commit", json=commit_payload([
        {"sheet": "tech", "data": make_commit_data(id="T071", name="第一版")},
        {"sheet": "tech", "data": make_commit_data(id=" T071 ", name="第二版覆盖")},
    ]), headers=admin_headers)
    assert r.status_code == 400
    assert "重复" in r.json()["detail"]
    assert library_snapshot(isolated_lib) == before

    r2 = await client.post("/api/admin/import/commit", json=commit_payload([
        {"sheet": "tech", "data": make_commit_data(name="同名冲突成果")},
        {"sheet": "tech", "data": make_commit_data(name="同名冲突成果")},
    ]), headers=admin_headers)
    assert r2.status_code == 400
    assert "重复" in r2.json()["detail"]
    assert library_snapshot(isolated_lib) == before


async def test_commit_auto_generates_id_when_omitted(client, isolated_lib, admin_headers):
    """直接调用 commit 且不传 id 时,upsert 模式自动分配递增编号。"""
    r = await client.post("/api/admin/import/commit", json=commit_payload([
        {"sheet": "tech", "data": make_commit_data(name="自动编号成果1")},
        {"sheet": "tech", "data": make_commit_data(name="自动编号成果2")},
    ]), headers=admin_headers)
    assert r.status_code == 200, r.text
    assert r.json()["added"]["techs"] == 2
    lib = load_library()
    assert get_tech(lib, "T021")["name"] == "自动编号成果1"
    assert get_tech(lib, "T022")["name"] == "自动编号成果2"


async def test_import_validate_offloads_parse_workbook_to_thread(client, admin_headers, monkeypatch):
    """Excel 校验应通过 asyncio.to_thread 卸载同步 parse_workbook，避免阻塞事件循环。"""
    import asyncio
    from app.routers import admin as admin_router

    called = []
    real_to_thread = asyncio.to_thread

    async def spy_to_thread(func, *args, **kwargs):
        called.append(func)
        return await real_to_thread(func, *args, **kwargs)

    monkeypatch.setattr(admin_router.asyncio, "to_thread", spy_to_thread)
    content = build_workbook(tech_rows=[make_tech_row()])
    r = await upload(client, content, headers=admin_headers)
    assert r.status_code == 200
    assert admin_router.parse_workbook in called


async def test_validate_and_commit_require_onsite_experts(client, isolated_lib, admin_headers):
    """「现场专家」为强校验必填项:空值、纯空格或仅分隔符均拦截,不得回退第一贡献人。"""
    content = build_workbook(tech_rows=[
        make_tech_row(标题="缺专家1", 技术第一贡献人="张博士", 现场专家=""),
        make_tech_row(标题="缺专家2", 技术第一贡献人="李博士", 现场专家="   "),
        make_tech_row(标题="缺专家3", 技术第一贡献人="王博士", 现场专家="、、; "),
    ])
    val_resp = await upload(client, content, headers=admin_headers)
    assert val_resp.status_code == 200
    rows = val_resp.json()["rows"]
    assert [r["status"] for r in rows] == ["error", "error", "error"]
    for row in rows:
        assert any("现场专家" in err for err in row["blocking_errors"])

    before = library_snapshot(isolated_lib)
    commit_resp = await client.post(
        "/api/admin/import/commit",
        json=commit_payload([
            {"sheet": "tech", "data": make_commit_data(contributor="张博士", onsite_experts="、 ")},
        ]),
        headers=admin_headers,
    )
    assert commit_resp.status_code == 400
    assert "现场专家" in commit_resp.json()["detail"]
    assert library_snapshot(isolated_lib) == before


async def test_upsert_cleans_up_stale_onsite_experts_and_supports_multiple(client, tmp_path, monkeypatch, admin_headers):
    """Upsert 修改现场专家或迁移展台时同步清理旧残留,同时保留同展台其他成果的现场专家并支持多人展示。"""
    from app.data_store import experts_by_booth, save_library

    monkeypatch.setenv("INNOVATION_DATA_DIR", str(tmp_path))
    save_library({"techs": [], "booths": [], "experts": [], "departments": []})

    # 1. 初次导入:A12 挂 2 项成果(现场专家:张三、李四 + 李四、王五 -> 去重为 3 人),B03 挂 1 项(赵六)
    init_content = build_workbook(tech_rows=[
        make_tech_row(标题="成果A", 展台编号="A12", 技术第一贡献人="贡献A", 现场专家="张三、李四"),
        make_tech_row(标题="成果B", 展台编号="A12", 技术第一贡献人="贡献B", 现场专家="李四、王五"),
        make_tech_row(标题="成果C", 展台编号="B03", 技术第一贡献人="贡献C", 现场专家="赵六"),
    ])
    val1 = (await upload(client, init_content, headers=admin_headers)).json()
    r1 = await client.post("/api/admin/import/commit", json={"rows": val1["rows"]}, headers=admin_headers)
    assert r1.status_code == 200
    lib1 = load_library()
    assert [e["name"] for e in experts_by_booth(lib1, "A12")] == ["张三", "李四", "王五"]
    assert [e["name"] for e in experts_by_booth(lib1, "B03")] == ["赵六"]

    # 2. Upsert 修改 成果A(T001) 的现场专家(张三、李四 -> 孙七):张三不再被 A12 任何成果引用应被清理;李四仍被 成果B 引用应保留
    upd1_content = build_workbook(tech_rows=[
        make_tech_row(标题="成果A", 展台编号="A12", 技术第一贡献人="贡献A新版", 现场专家="孙七"),
    ])
    val2 = (await upload(client, upd1_content, headers=admin_headers)).json()
    assert val2["rows"][0]["data"]["id"] == "T001"
    r2 = await client.post("/api/admin/import/commit", json={"rows": val2["rows"]}, headers=admin_headers)
    assert r2.status_code == 200
    assert r2.json()["added"]["experts"] == ["孙七"]
    assert r2.json()["removed"]["experts"] == ["张三"]
    lib2 = load_library()
    assert [e["name"] for e in experts_by_booth(lib2, "A12")] == ["李四", "王五", "孙七"]
    assert all(e["name"] != "贡献A新版" for e in lib2["experts"])

    # 3. Upsert 将 成果A(T001) 从 A12 迁移到 B03(现场专家:孙七、周八):A12 清理孙七,B03 合并为多人(赵六、孙七、周八)
    upd2_content = build_workbook(tech_rows=[
        make_tech_row(标题="成果A", 展台编号="B03", 技术第一贡献人="贡献A新版", 现场专家="孙七、周八"),
    ])
    val3 = (await upload(client, upd2_content, headers=admin_headers)).json()
    assert val3["rows"][0]["data"]["id"] == "T001"
    r3 = await client.post("/api/admin/import/commit", json={"rows": val3["rows"]}, headers=admin_headers)
    assert r3.status_code == 200
    assert r3.json()["added"]["experts"] == ["孙七", "周八"]
    assert r3.json()["removed"]["experts"] == ["孙七"]
    lib3 = load_library()
    assert [e["name"] for e in experts_by_booth(lib3, "A12")] == ["李四", "王五"]
    assert [e["name"] for e in experts_by_booth(lib3, "B03")] == ["赵六", "孙七", "周八"]
    detail_b03 = (await client.get("/api/techs/T001")).json()
    assert [e["name"] for e in detail_b03["experts"]] == ["赵六", "孙七", "周八"]
    assert detail_b03["tech"]["contributor"] == "贡献A新版"


