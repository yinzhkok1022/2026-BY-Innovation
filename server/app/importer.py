"""Excel 单表导入:技术成果模板生成、逐行校验、合并写回。

导入工作簿仅需包含技术成果单表(按表头自动识别工作表,不强制工作表名);
其中「分部推荐排序」「技术展联系人」两列仅作表格兼容列,解析与提交阶段均忽略不保存;
校验基于"合并库"(库内已有 + 本次已解析行),错误行返回 data 便于前端定位。
"""

import io

from openpyxl import Workbook, load_workbook

TEMPLATE_SHEET_TITLE = "技术成果"

HEADERS = {
    "tech": [
        "技术编号",
        "部门",
        "技术第一贡献人",
        "标题",
        "技术领域",
        "技术简介",
        "可解决的业务问题",
        "复制/推广情况",
        "分部推荐排序",
        "推荐理由",
        "对哪些技术方向有诉求",
        "合作方式",
        "技术展联系人",
        "展台编号",
    ],
}

# 表格中包含但不保存、后续不再使用的字段
IGNORED_HEADERS = frozenset({"分部推荐排序", "技术展联系人"})

FIELD_MAP = {
    "tech": {
        "技术编号": "id",
        "部门": "department",
        "技术第一贡献人": "contributor",
        "标题": "name",
        "技术领域": "field",
        "技术简介": "summary",
        "可解决的业务问题": "problems",
        "复制/推广情况": "promotion",
        "推荐理由": "recommend_reason",
        "对哪些技术方向有诉求": "tech_demands",
        "合作方式": "cooperation_mode",
        "展台编号": "booth_id",
    },
}

# 历史演示数据与 PPT 导入沿用的技术字段(Excel 模板不再包含,提交白名单与归一化兼容保留)
LEGACY_TECH_FIELDS = ("core_tech", "scenarios", "advantages", "cases")
LEGACY_CN_BY_FIELD = {
    "core_tech": "核心技术",
    "scenarios": "应用场景",
    "advantages": "技术优势",
    "cases": "落地案例",
}

REQUIRED = {
    "tech": ["id", "name", "department", "field", "summary", "booth_id"],
}

CN_BY_FIELD = {
    sheet: {sn: cn for cn, sn in mapping.items()} for sheet, mapping in FIELD_MAP.items()
}

ALLOWED_COMMIT_FIELDS = {
    "tech": tuple(FIELD_MAP["tech"].values()) + LEGACY_TECH_FIELDS,
}

OPTIONAL_TEXT_FIELDS = {
    "tech": (
        "contributor",
        "problems",
        "promotion",
        "recommend_reason",
        "tech_demands",
        "cooperation_mode",
        *LEGACY_TECH_FIELDS,
    ),
}

EXAMPLE_ROWS = {
    "tech": [
        "T001",
        "智能制造部",
        "张老师",
        "自适应协作机器人系统",
        "人工智能",
        "支持人机共融作业的自适应协作机器人,可自动调整轨迹与力度完成柔性装配。",
        "传统工业机器人部署周期长、需要围栏隔离,无法与人共线作业,柔性产线换型成本高。",
        "已在某电子装配车间试点,装配节拍提升 20%,换型时间缩短 80%,可推广至电子装配与精密器件产线。",
        "1",
        "拖拽示教降低编程门槛,力控算法保证人机安全,换型时间由数小时缩短到分钟级。",
        "机器视觉定位、工业大模型任务规划",
        "跨部门联合试点、技术赋能与方案复用",
        "李工",
        "A12",
    ],
}

MAX_FIELD_CHARS = 2000


def generate_template() -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = TEMPLATE_SHEET_TITLE
    ws.append(HEADERS["tech"])
    ws.append(EXAMPLE_ROWS["tech"])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _pick_tech_sheet(wb):
    """按表头识别技术成果工作表:优先「技术成果」,否则取首个含有效表头的工作表。"""
    valid_headers = set(FIELD_MAP["tech"])
    candidates = []
    if TEMPLATE_SHEET_TITLE in wb.sheetnames:
        candidates.append(wb[TEMPLATE_SHEET_TITLE])
    for name in wb.sheetnames:
        if name != TEMPLATE_SHEET_TITLE:
            candidates.append(wb[name])

    for sheet in candidates:
        rows = list(sheet.iter_rows(values_only=True))
        if not rows:
            continue
        headers = [str(h).strip() if h is not None else "" for h in rows[0]]
        if any(h in valid_headers for h in headers):
            return headers, rows[1:]
    return None, []


def parse_workbook(content: bytes) -> dict:
    """按表头识别解析单表工作簿,输出 {"tech": [snake_case 字段 dict]}。

    IGNORED_HEADERS(分部推荐排序、技术展联系人)及未定义列自动跳过,不进入结果。
    """
    wb = load_workbook(io.BytesIO(content), data_only=True)
    headers, data_rows = _pick_tech_sheet(wb)
    parsed = {"tech": []}
    if headers is None:
        return parsed

    column_fields = [
        None if h in IGNORED_HEADERS else FIELD_MAP["tech"].get(h)
        for h in headers
    ]
    for row in data_rows:
        if all(value is None or str(value).strip() == "" for value in row):
            continue  # 跳过空行
        data = {}
        for field, value in zip(column_fields, row):
            if field is None:
                continue
            text = "" if value is None else str(value).strip()
            data[field] = text
        parsed["tech"].append(data)
    return parsed


def validate_rows(lib: dict, parsed: dict) -> dict:
    """合并库 = 库内已有 + 本次已解析行。

    重复检查按"库内 + 本行之前已解析"递增判定,但 error 行的 id 不占用
    重复集合(必填缺失等错误行的编号不应挡住后续合法同编号行);
    展台引用必须指向库内已有展台。
    """
    existing_tech_ids = {t["id"] for t in lib["techs"]}
    existing_booth_ids = {b["id"] for b in lib["booths"]}
    departments = set(lib["departments"])
    merged_tech_ids = set(existing_tech_ids)

    rows = []
    summary = {"ok": 0, "error": 0, "warning": 0}
    row_id = 0

    for data in parsed.get("tech", []):
        row_id += 1
        errors = []
        warnings = []

        missing = [
            CN_BY_FIELD["tech"][field]
            for field in REQUIRED["tech"]
            if not data.get(field)
        ]
        if missing:
            errors.append("必填字段缺失: " + "、".join(missing))

        record_id = data.get("id") or ""
        if record_id and record_id in merged_tech_ids:
            errors.append(f"编号「{record_id}」与现有库或本批次数据重复")

        booth_ref = data.get("booth_id") or ""
        if booth_ref and booth_ref not in existing_booth_ids:
            errors.append(f"展台编号「{booth_ref}」在成果库中不存在")

        department = data.get("department") or ""
        if department and department not in departments:
            warnings.append(f"部门「{department}」不在部门字典中,导入后将新增该部门")

        status = "error" if errors else ("warning" if warnings else "ok")
        # 只有能入库的行才占用编号,error 行的 id 不挡后续合法行
        if record_id and status != "error":
            merged_tech_ids.add(record_id)

        summary[status] += 1
        rows.append({
            "row_id": row_id,
            "sheet": "tech",
            "status": status,
            "errors": errors + warnings,
            "data": data,
        })

    return {"rows": rows, "summary": summary}


def clean_commit_data(sheet: str, data: dict) -> dict:
    """提交入口的字段白名单:只保留允许落库的字段,非字符串强转字符串。

    客户端回传的 data 一律不可信:ignored 字段(分部推荐排序/技术展联系人)与
    tags/status/evil 等模板外键在这里被剥离,tags/status 由 _normalize_row 补默认值。
    """
    cleaned = {}
    for key in ALLOWED_COMMIT_FIELDS[sheet]:
        if key in data:
            value = data[key]
            cleaned[key] = value if isinstance(value, str) else str(value)
    return cleaned


def check_commit_row(lib: dict, sheet: str, data: dict) -> list[str]:
    """commit 前的服务端复核:必填、展台引用、字段长度。

    重复 ID 不在此拦截(由 commit_rows 计入 skipped,防双击语义不变)。
    """
    errors = []
    cn_map = {**LEGACY_CN_BY_FIELD, **CN_BY_FIELD[sheet]}
    for field in REQUIRED[sheet]:
        if not data.get(field):
            errors.append("必填字段缺失: " + CN_BY_FIELD[sheet][field])
    for key, value in data.items():
        if isinstance(value, str) and len(value) > MAX_FIELD_CHARS:
            errors.append(f"字段「{cn_map.get(key, key)}」超过 {MAX_FIELD_CHARS} 字")
            break
    booth_ref = data.get("booth_id") or ""
    if booth_ref and booth_ref not in {b["id"] for b in lib["booths"]}:
        errors.append(f"展台编号「{booth_ref}」在成果库中不存在")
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


def commit_rows(lib: dict, rows: list[dict]) -> dict:
    """合并非 error 行;每行 id 提交前再查一次库,重复计入 skipped(防双击)。"""
    existing_ids = {t["id"] for t in lib["techs"]}
    added = {"techs": 0, "departments": []}
    skipped = 0

    for row in rows:
        sheet = row["sheet"]
        data = clean_commit_data(sheet, row["data"])
        record_id = data.get("id") or ""
        if not record_id or record_id in existing_ids:
            skipped += 1
            continue

        data = _normalize_row(sheet, data)
        lib["techs"].append(data)
        existing_ids.add(record_id)
        added["techs"] += 1

        department = data.get("department") or ""
        if department and department not in lib["departments"]:
            lib["departments"].append(department)
            added["departments"].append(department)

    from app.data_store import save_library

    save_library(lib)
    return {"added": added, "skipped": skipped}
