"""Excel 三表导入:模板生成、逐行校验、合并写回。

校验基于"合并库"(库内已有 + 本次已解析行);错误行返回 data 便于前端定位;
导入的新展台没有坐标列,按顺序放到示意图底部一行(原型阶段的占位策略)。
"""

import io
import re

from openpyxl import Workbook, load_workbook

SHEET_TITLES = {"技术成果": "tech", "展台": "booth", "专家": "expert"}

HEADERS = {
    "tech": ["技术编号", "技术名称", "所属部门", "技术领域", "技术简介", "核心技术",
             "解决的问题", "应用场景", "技术优势", "落地案例", "展台编号"],
    "booth": ["展台编号", "展台名称", "所属部门", "展区名称", "展台位置", "展台简介"],
    "expert": ["专家编号", "专家姓名", "所属部门", "职务", "联系方式", "专业方向",
               "关联展台编号", "交流时间"],
}

FIELD_MAP = {
    "tech": {"技术编号": "id", "技术名称": "name", "所属部门": "department",
             "技术领域": "field", "技术简介": "summary", "核心技术": "core_tech",
             "解决的问题": "problems", "应用场景": "scenarios", "技术优势": "advantages",
             "落地案例": "cases", "展台编号": "booth_id"},
    "booth": {"展台编号": "id", "展台名称": "name", "所属部门": "department",
              "展区名称": "zone", "展台位置": "location", "展台简介": "intro"},
    "expert": {"专家编号": "id", "专家姓名": "name", "所属部门": "department",
               "职务": "title", "联系方式": "contact", "专业方向": "specialty",
               "关联展台编号": "booth_id", "交流时间": "schedule"},
}

REQUIRED = {
    "tech": ["id", "name", "department", "field", "summary", "booth_id"],
    "booth": ["id", "name", "department", "location"],
    "expert": ["id", "name", "department", "booth_id"],
}

CN_BY_FIELD = {
    sheet: {sn: cn for cn, sn in mapping.items()} for sheet, mapping in FIELD_MAP.items()
}

EXAMPLE_ROWS = {
    "tech": ["T001", "自适应协作机器人系统", "智能制造部", "人工智能",
             "支持人机共融作业的自适应协作机器人,可自动调整轨迹与力度完成柔性装配。",
             "协作控制算法", "传统工业机器人部署周期长、需要围栏隔离,无法与人共线作业,柔性产线换型成本高。",
             "电子装配、精密器件组装等需要人机协同的小批量多品种产线。",
             "拖拽示教降低编程门槛,力控算法保证人机安全,换型时间由数小时缩短到分钟级。",
             "已在某电子装配车间试点,装配节拍提升 20%,换型时间缩短 80%。", "A12"],
    "booth": ["A12", "智能制造展台", "智能制造部", "AI技术区", "一层东侧",
              "展示协作机器人、智能排产等智能制造方向的核心成果,提供现场互动体验。"],
    "expert": ["E001", "张老师", "智能制造部", "技术负责人", "内部分机 8001",
               "协作机器人与柔性装配", "A12", "全程在场"],
}


def generate_template() -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "技术成果"
    for sheet_name in ("tech", "booth", "expert"):
        sheet = ws if sheet_name == "tech" else wb.create_sheet(
            next(cn for cn, key in SHEET_TITLES.items() if key == sheet_name)
        )
        sheet.append(HEADERS[sheet_name])
        sheet.append(EXAMPLE_ROWS[sheet_name])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def parse_workbook(content: bytes) -> dict:
    """按表头识别解析三张表,输出 {sheet: [snake_case 字段 dict]}。"""
    wb = load_workbook(io.BytesIO(content), data_only=True)
    parsed = {"tech": [], "booth": [], "expert": []}
    for title, key in SHEET_TITLES.items():
        if title not in wb.sheetnames:
            continue
        sheet = wb[title]
        rows = list(sheet.iter_rows(values_only=True))
        if not rows:
            continue
        headers = [str(h).strip() if h is not None else "" for h in rows[0]]
        column_fields = [FIELD_MAP[key].get(h) for h in headers]
        for row in rows[1:]:
            if all(value is None or str(value).strip() == "" for value in row):
                continue  # 跳过空行
            data = {}
            for field, value in zip(column_fields, row):
                if field is None:
                    continue
                text = "" if value is None else str(value).strip()
                data[field] = text
            parsed[key].append(data)
    return parsed


def _library_ids(lib: dict) -> dict:
    return {
        "tech": {t["id"] for t in lib["techs"]},
        "booth": {b["id"] for b in lib["booths"]},
        "expert": {e["id"] for e in lib["experts"]},
    }


def validate_rows(lib: dict, parsed: dict) -> dict:
    """合并库 = 库内已有 + 本次已解析行。

    重复检查按"库内 + 本行之前已解析"递增判定,但 error 行的 id 不占用
    重复集合(必填缺失等错误行的编号不应挡住后续合法同编号行);
    展台引用只允许指向库内或本批次中"自身校验能通过"的新展台
    (校验失败的展台行不会入库,提前暴露悬空引用,而不是等 commit 拦截)。
    """
    library_ids = _library_ids(lib)
    departments = set(lib["departments"])
    # 本批次中能入库的展台 id(必填齐全、不与库重复;同 id 多行取第一个)
    batch_booth_ids = set()
    for data in parsed.get("booth", []):
        booth_id = data.get("id") or ""
        if not booth_id or booth_id in library_ids["booth"] or booth_id in batch_booth_ids:
            continue
        if any(not data.get(field) for field in REQUIRED["booth"]):
            continue
        batch_booth_ids.add(booth_id)
    # 重复检查用的递增合并集合
    merged = {
        "tech": set(library_ids["tech"]),
        "booth": set(library_ids["booth"]),
        "expert": set(library_ids["expert"]),
    }
    rows = []
    summary = {"ok": 0, "error": 0, "warning": 0}
    row_id = 0

    for sheet in ("tech", "booth", "expert"):
        for data in parsed.get(sheet, []):
            row_id += 1
            errors = []
            warnings = []

            missing = [
                CN_BY_FIELD[sheet][field]
                for field in REQUIRED[sheet]
                if not data.get(field)
            ]
            if missing:
                errors.append("必填字段缺失: " + "、".join(missing))

            record_id = data.get("id") or ""
            if record_id and record_id in merged[sheet]:
                errors.append(f"编号「{record_id}」与现有库或本批次数据重复")

            booth_ref = data.get("booth_id") if sheet != "booth" else record_id
            if sheet != "booth" and booth_ref \
                    and booth_ref not in library_ids["booth"] \
                    and booth_ref not in batch_booth_ids:
                errors.append(f"展台编号「{booth_ref}」在合并库中不存在")

            department = data.get("department") or ""
            if department and department not in departments:
                warnings.append(f"部门「{department}」不在部门字典中,导入后将新增该部门")

            status = "error" if errors else ("warning" if warnings else "ok")
            # 只有能入库的行才占用编号,error 行的 id 不挡后续合法行
            if record_id and status != "error":
                merged[sheet].add(record_id)

            summary[status] += 1
            rows.append({
                "row_id": row_id,
                "sheet": sheet,
                "status": status,
                "errors": errors + warnings,
                "data": data,
            })

    return {"rows": rows, "summary": summary}


OPTIONAL_TEXT_FIELDS = {
    "tech": ("core_tech", "problems", "scenarios", "advantages", "cases"),
    "booth": ("zone", "intro"),
    "expert": ("title", "contact", "specialty", "schedule"),
}

MAX_FIELD_CHARS = 2000


def clean_commit_data(sheet: str, data: dict) -> dict:
    """提交入口的字段白名单:只保留 FIELD_MAP 定义的字段,非字符串强转字符串。

    客户端回传的 data 一律不可信:tags/status/x/y 等模板外键(或注入键)
    在这里被剥离,tags/status 由 _normalize_row 补默认值,展台坐标由
    commit_rows 按占位策略重算,客户端无法绕过。
    """
    cleaned = {}
    for key in FIELD_MAP[sheet].values():
        if key in data:
            value = data[key]
            cleaned[key] = value if isinstance(value, str) else str(value)
    return cleaned


def check_commit_row(lib: dict, sheet: str, data: dict, batch_booth_ids: set) -> list[str]:
    """commit 前的服务端复核:必填、展台引用、字段长度。

    重复 ID 不在此拦截(由 commit_rows 计入 skipped,防双击语义不变);
    展台引用允许指向本批次中同请求提交的新展台。
    """
    errors = []
    for field in REQUIRED[sheet]:
        if not data.get(field):
            errors.append("必填字段缺失: " + CN_BY_FIELD[sheet][field])
    for key, value in data.items():
        if isinstance(value, str) and len(value) > MAX_FIELD_CHARS:
            errors.append(f"字段「{CN_BY_FIELD[sheet].get(key, key)}」超过 {MAX_FIELD_CHARS} 字")
            break
    if sheet != "booth":
        booth_ref = data.get("booth_id") or ""
        if booth_ref and booth_ref not in {b["id"] for b in lib["booths"]} \
                and booth_ref not in batch_booth_ids:
            errors.append(f"展台编号「{booth_ref}」在合并库中不存在")
    return errors


def _normalize_row(sheet: str, data: dict) -> dict:
    """模板不含 tags 列,且部分列为选填;入库前统一补默认值,
    保证 data/ 中的记录始终满足消费方(推荐/对话/前端)的完整 schema。"""
    data = dict(data)
    for field in OPTIONAL_TEXT_FIELDS[sheet]:
        data.setdefault(field, "")
    if sheet == "tech":
        data.setdefault("tags", [])
        data.setdefault("status", "published")
    return data


_PLACEHOLDER_ROW_Y = 50  # 占位区从种子展台(y+h ≤ 46)下方起


def _placeholder_rect(index: int) -> dict:
    """底部占位区第 index 格的坐标:每行 7 格,放满换行下移。

    行内间隔 14 > 宽 12、行距 10 > 高 8,任意 index 的格子互不重叠;
    起始行 y=50,与种子展台也不重叠。
    """
    return {
        "x": 4 + (index % 7) * 14,
        "y": _PLACEHOLDER_ROW_Y + (index // 7) * 10,
        "w": 12,
        "h": 8,
    }


def _placed_placeholder_count(lib: dict) -> int:
    """库内已落在底部占位区的展台数,作为新占位格的起始索引。

    以此为基数后,分多批导入时索引持续后移,占位格不会叠在同一位置。
    """
    count = 0
    for booth in lib["booths"]:
        y = booth.get("y")
        if isinstance(y, (int, float)) and y >= _PLACEHOLDER_ROW_Y:
            count += 1
    return count


def commit_rows(lib: dict, rows: list[dict]) -> dict:
    """合并非 error 行;每行 id 提交前再查一次合并库,重复计入 skipped(防双击)。"""
    lib_key = {"tech": "techs", "booth": "booths", "expert": "experts"}
    existing_ids = {
        "tech": {t["id"] for t in lib["techs"]},
        "booth": {b["id"] for b in lib["booths"]},
        "expert": {e["id"] for e in lib["experts"]},
    }
    added = {"techs": 0, "booths": 0, "experts": 0, "departments": []}
    skipped = 0
    # 占位格索引以"库内已占用的占位格 + 本批次已放置数"递增,
    # 分多批导入时索引持续后移,占位格不会叠在同一位置
    placed = _placed_placeholder_count(lib)

    for row in rows:
        sheet = row["sheet"]
        data = clean_commit_data(sheet, row["data"])
        record_id = data.get("id") or ""
        if not record_id or record_id in existing_ids[sheet]:
            skipped += 1
            continue

        if sheet == "booth":
            # 导入模板没有坐标列:新展台按顺序放到示意图底部占位行
            data.update(_placeholder_rect(placed))
            placed += 1
        data = _normalize_row(sheet, data)

        lib[lib_key[sheet]].append(data)
        existing_ids[sheet].add(record_id)
        added[f"{sheet}s"] += 1

        department = data.get("department") or ""
        if department and department not in lib["departments"]:
            lib["departments"].append(department)
            added["departments"].append(department)

    from app.data_store import save_library

    save_library(lib)
    return {"added": added, "skipped": skipped}
