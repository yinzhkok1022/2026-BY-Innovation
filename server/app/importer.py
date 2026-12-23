"""Excel 单表导入:技术成果模板生成、逐行校验、合并写回。

导入工作簿仅需包含技术成果单表(按表头自动识别工作表,不强制工作表名);
模板不含「技术编号」(系统自动分配,同名标题自动匹配更新已有成果);
其中「技术展联系人」(及旧表兼容列「分部推荐排序」「对哪些技术方向有诉求」)解析与提交阶段均忽略不保存;
校验基于"合并库"(库内已有 + 本次已解析行),错误行返回 data 便于前端定位。
"""

import io
import re

from openpyxl import Workbook, load_workbook

from app.zones import (
    MAIN_ZONES,
    format_zone_label,
    infer_zone_from_tech,
    normalize_booth_zone,
    validate_zone_fields,
)

TEMPLATE_SHEET_TITLE = "技术成果"

HEADERS = {
    "tech": [
        "部门",
        "技术第一贡献人",
        "标题",
        "技术领域",
        "技术简介",
        "可解决的业务问题",
        "复制/推广情况",
        "推荐理由",
        "合作方式",
        "技术展联系人",
        "现场专家",
        "展台编号",
        "展区",
        "展区分类",
    ],
}

# 表格中包含或旧表兼容但不保存、后续不再使用的字段
IGNORED_HEADERS = frozenset({"分部推荐排序", "对哪些技术方向有诉求", "技术展联系人"})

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
        "合作方式": "cooperation_mode",
        "现场专家": "onsite_experts",
        "展台编号": "booth_id",
        "展区": "zone",
        "展区分类": "sub_zone",
    },
}

# 历史演示数据与 PPT 导入沿用的技术字段(Excel 模板不再包含,提交白名单与归一化兼容保留)
LEGACY_TECH_FIELDS = ("core_tech", "scenarios", "advantages", "cases")
# 展区与展区分类归属展台(booths.json)维护,不冗余落盘到 techs.json
BOOTH_ZONING_FIELDS = ("zone", "sub_zone")
EXCEL_TECH_FIELDS = tuple(
    field for field in FIELD_MAP["tech"].values() if field not in BOOTH_ZONING_FIELDS
)
PPT_DETAIL_FIELDS = LEGACY_TECH_FIELDS
PPT_OVERLAP_FIELDS = ("summary", "problems")
LEGACY_CN_BY_FIELD = {
    "core_tech": "核心技术",
    "scenarios": "应用场景",
    "advantages": "技术优势",
    "cases": "落地案例",
}

REQUIRED = {
    "tech": ["id", "name", "department", "field", "summary", "booth_id", "onsite_experts"],
}

UPSERT_REQUIRED = {
    "tech": ["name", "department", "field", "summary", "booth_id", "onsite_experts"],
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
        "onsite_experts",
        "problems",
        "promotion",
        "recommend_reason",
        "cooperation_mode",
        *LEGACY_TECH_FIELDS,
    ),
}

EXAMPLE_ROWS = {
    "tech": [
        "智能制造部",
        "张老师",
        "自适应协作机器人系统",
        "人工智能",
        "支持人机共融作业的自适应协作机器人,可自动调整轨迹与力度完成柔性装配。",
        "传统工业机器人部署周期长、需要围栏隔离,无法与人共线作业,柔性产线换型成本高。",
        "已在某电子装配车间试点,装配节拍提升 20%,换型时间缩短 80%,可推广至电子装配与精密器件产线。",
        "拖拽示教降低编程门槛,力控算法保证人机安全,换型时间由数小时缩短到分钟级。",
        "跨部门联合试点、技术赋能与方案复用",
        "李工",
        "张老师、李工",
        "A12",
        "AI全栈",
        "应用",
    ],
}

MAX_FIELD_CHARS = 3000


def _split_names(raw: str) -> list[str]:
    names: list[str] = []
    for part in re.split(r"[、，,/;；\n]+", raw or ""):
        name = part.strip()
        if name and name not in names:
            names.append(name)
    return names


def _is_missing_required(field: str, data: dict) -> bool:
    raw = str(data.get(field) or "").strip()
    if not raw:
        return True
    if field == "onsite_experts":
        return not _split_names(raw)
    return False


def _check_field_lengths(sheet: str, data: dict) -> list[str]:
    cn_map = {**LEGACY_CN_BY_FIELD, **CN_BY_FIELD[sheet]}
    for key, value in data.items():
        if isinstance(value, str) and len(value) > MAX_FIELD_CHARS:
            return [f"字段「{cn_map.get(key, key)}」超过 {MAX_FIELD_CHARS} 字"]
    return []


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

    IGNORED_HEADERS(分部推荐排序、对哪些技术方向有诉求、技术展联系人)及未定义列自动跳过,不进入结果。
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


def validate_rows(lib: dict, parsed: dict, mode: str = "upsert") -> dict:
    """校验待导入行，支持三种模式:
    - upsert(默认,Excel): 模板不含技术编号,无编号时按标题匹配库内已有成果(warning 更新台账)或自动分配编号(Txxx),批内重复报错(error);
    - create(PPT 新建): 强检技术编号,库内已有或批内重复均报错(error);
    - enrich(PPT 补充已有): 仅强检 id 存在于库内, 并校验传入文本长度。
    """
    existing_tech_by_id = {t["id"]: t for t in lib["techs"]}
    existing_tech_by_name: dict[str, dict] = {}
    for tech in lib["techs"]:
        tname = (tech.get("name") or "").strip()
        if tname and tname not in existing_tech_by_name:
            existing_tech_by_name[tname] = tech
    existing_booths_by_id = {b["id"]: b for b in lib["booths"]}
    existing_booth_ids = set(existing_booths_by_id)
    existing_techs_by_booth: dict[str, list[dict]] = {}
    for tech in lib["techs"]:
        bid = (tech.get("booth_id") or "").strip()
        if bid:
            existing_techs_by_booth.setdefault(bid, []).append(tech)
    departments = set(lib["departments"])
    allocated_ids: set[str] = set(existing_tech_by_id)
    batch_seen_ids: set[str] = set()
    batch_seen_names: set[str] = set()
    # batch_booth_zones[booth_id] = ((zone, sub_zone), is_explicit)
    # 区分显式填写与隐式兜底推断：显式填写可覆盖同批次此前的隐式猜测，且仅非 error 行才登记
    batch_booth_zones: dict[str, tuple[tuple[str, str], bool]] = {}

    rows = []
    summary = {"ok": 0, "error": 0, "warning": 0}
    row_id = 0

    for raw_data in parsed.get("tech", []):
        row_id += 1
        data = dict(raw_data)
        errors = []
        warnings = []
        record_id = (data.get("id") or "").strip()
        tech_name = (data.get("name") or "").strip()
        resolved_id = record_id
        pending_booth_zone: tuple[str, tuple[str, str], bool] | None = None

        if mode == "enrich":
            action = "enrich"
            if not record_id:
                errors.append("必填字段缺失: 技术编号")
            elif record_id not in existing_tech_by_id:
                errors.append(f"未找到目标技术编号「{record_id}」,请改选已有成果或切换为「新建成果」")
            errors.extend(_check_field_lengths("tech", data))
            target = existing_tech_by_id.get(record_id)
            if target and (target.get("media") or []):
                warnings.append("该成果已有关联图示,提交后将按本次勾选结果更新图示")
        else:
            required_fields = UPSERT_REQUIRED["tech"] if mode == "upsert" else REQUIRED["tech"]
            missing = [
                CN_BY_FIELD["tech"][field]
                for field in required_fields
                if _is_missing_required(field, data)
            ]
            if missing:
                errors.append("必填字段缺失: " + "、".join(missing))

            errors.extend(_check_field_lengths("tech", data))

            z_errors, z_warnings, explicit_pair = validate_zone_fields(
                data.get("zone") or "",
                data.get("sub_zone") or "",
            )
            errors.extend(z_errors)
            warnings.extend(z_warnings)

            if mode == "upsert" and not record_id:
                if tech_name:
                    if tech_name in batch_seen_names:
                        errors.append(f"标题「{tech_name}」与本批次数据重复")
                        action = "create"
                    elif tech_name in existing_tech_by_name:
                        matched = existing_tech_by_name[tech_name]
                        resolved_id = matched["id"]
                        if resolved_id in batch_seen_ids:
                            errors.append(f"成果「{tech_name}」（编号 {resolved_id}）与本批次数据重复")
                        else:
                            warnings.append(
                                f"成果「{tech_name}」（编号 {resolved_id}）已存在于成果库,"
                                "导入后将更新台账字段并保留已关联的 PPT 资料与图片"
                            )
                        action = "update"
                    else:
                        action = "create"
                else:
                    action = "create"
            else:
                if record_id and record_id in batch_seen_ids:
                    errors.append(f"编号「{record_id}」与本批次数据重复")
                elif record_id and record_id in existing_tech_by_id:
                    if mode == "create":
                        errors.append(f"编号「{record_id}」已存在于成果库,如需补充请切换为「补充已有成果」")
                    else:
                        warnings.append(
                            f"编号「{record_id}」已存在于成果库,导入后将更新台账字段并保留已关联的 PPT 资料与图片"
                        )
                action = "update" if (mode == "upsert" and record_id in existing_tech_by_id) else "create"

            booth_ref = (data.get("booth_id") or "").strip()
            if booth_ref and booth_ref not in existing_booth_ids:
                warnings.append(f"展台编号「{booth_ref}」不在当前展台库中,导入后将自动创建占位展台")

            if not z_errors:
                prev_entry = batch_booth_zones.get(booth_ref) if booth_ref else None
                prev_pair, prev_explicit = prev_entry if prev_entry is not None else (None, False)

                if explicit_pair is None:
                    if booth_ref and prev_explicit and prev_pair is not None:
                        resolved_pair = prev_pair
                        warnings.append(
                            f"未填写「展区」，兼容旧表将沿用同批次展台「{booth_ref}」的「{format_zone_label(*resolved_pair)}」"
                        )
                    elif (
                        booth_ref
                        and booth_ref in existing_booths_by_id
                        and existing_booths_by_id[booth_ref].get("zone") in MAIN_ZONES
                    ):
                        resolved_pair = normalize_booth_zone(
                            existing_booths_by_id[booth_ref],
                            existing_techs_by_booth.get(booth_ref),
                        )
                        warnings.append(
                            f"未填写「展区」，兼容旧表将沿用展台「{booth_ref}」既有「{format_zone_label(*resolved_pair)}」"
                        )
                    elif booth_ref and prev_pair is not None:
                        resolved_pair = prev_pair
                        warnings.append(
                            f"未填写「展区」，兼容旧表将沿用同批次展台「{booth_ref}」的「{format_zone_label(*resolved_pair)}」"
                        )
                    else:
                        resolved_pair = infer_zone_from_tech(data)
                        warnings.append(
                            f"未填写「展区」，兼容旧表将按技术领域自动归类为「{format_zone_label(*resolved_pair)}」"
                        )
                        if booth_ref:
                            pending_booth_zone = (booth_ref, resolved_pair, False)
                elif booth_ref:
                    if prev_explicit and prev_pair is not None and prev_pair != explicit_pair:
                        warnings.append(
                            f"展台「{booth_ref}」在本批次内存在不同展区配置，将沿用首个「{format_zone_label(*prev_pair)}」"
                        )
                    else:
                        if booth_ref in existing_booths_by_id:
                            existing_pair = normalize_booth_zone(
                                existing_booths_by_id[booth_ref],
                                existing_techs_by_booth.get(booth_ref),
                            )
                            if existing_pair != explicit_pair:
                                warnings.append(
                                    f"展台「{booth_ref}」已有展区为「{format_zone_label(*existing_pair)}」，"
                                    f"提交后将变更为「{format_zone_label(*explicit_pair)}」"
                                )
                        if not prev_explicit:
                            pending_booth_zone = (booth_ref, explicit_pair, True)

            department = data.get("department") or ""
            if department and department not in departments:
                warnings.append(f"部门「{department}」不在部门字典中,导入后将新增该部门")

        status = "error" if errors else ("warning" if warnings else "ok")
        # 只有能入库的行才占用编号、标题与展台展区,error 行不污染后续合法行
        if status != "error" and mode != "enrich":
            if mode == "upsert" and not resolved_id:
                resolved_id = next_tech_id(allocated_ids)
            if resolved_id:
                data["id"] = resolved_id
                batch_seen_ids.add(resolved_id)
                allocated_ids.add(resolved_id)
            if mode == "upsert" and not record_id and tech_name:
                batch_seen_names.add(tech_name)
            if pending_booth_zone is not None:
                b_ref, pair, is_explicit = pending_booth_zone
                existing_entry = batch_booth_zones.get(b_ref)
                if is_explicit or existing_entry is None:
                    batch_booth_zones[b_ref] = (pair, is_explicit)

        summary[status] += 1
        rows.append({
            "row_id": row_id,
            "sheet": "tech",
            "status": status,
            "action": action,
            "errors": errors + warnings,
            "blocking_errors": errors,
            "warnings": warnings,
            "data": data,
        })

    return {"rows": rows, "summary": summary}


def clean_commit_data(sheet: str, data: dict) -> dict:
    """提交入口的字段白名单:只保留允许落库的字段,非字符串强转字符串。

    客户端回传的 data 一律不可信:ignored 字段(分部推荐排序/对哪些技术方向有诉求/技术展联系人)与
    tags/status/evil 等模板外键在这里被剥离,tags/status 由 _normalize_row 补默认值。
    """
    cleaned = {}
    for key in ALLOWED_COMMIT_FIELDS[sheet]:
        if key in data:
            value = data[key]
            cleaned[key] = value if isinstance(value, str) else str(value)
    return cleaned


def check_commit_row(lib: dict, sheet: str, data: dict, mode: str = "upsert") -> list[str]:
    """commit 前的服务端复核:必填、目标存在性(enrich)、展区枚举、字段长度。"""
    errors = []
    if mode == "enrich":
        record_id = (data.get("id") or "").strip()
        if not record_id:
            errors.append("必填字段缺失: 技术编号")
        elif record_id not in {t["id"] for t in lib["techs"]}:
            errors.append(f"未找到目标技术编号「{record_id}」")
    else:
        required_fields = UPSERT_REQUIRED[sheet] if mode == "upsert" else REQUIRED[sheet]
        for field in required_fields:
            if _is_missing_required(field, data):
                errors.append("必填字段缺失: " + CN_BY_FIELD[sheet][field])
        z_errors, _, _ = validate_zone_fields(
            data.get("zone") or "",
            data.get("sub_zone") or "",
        )
        errors.extend(z_errors)
    errors.extend(_check_field_lengths(sheet, data))
    return errors


_PLACEHOLDER_COLS = tuple(4 + i * 14 for i in range(7))  # 4..88, 宽 12 → 最大 100
_PLACEHOLDER_ROWS = (6, 16, 26, 36, 47)                 # 高 8 → 最大 55(< 57.2 底标)
_PLACEHOLDER_W = 12
_PLACEHOLDER_H = 8


def _rects_overlap(a: dict, b: dict, pad: float = 0.5) -> bool:
    ax, ay, aw, ah = a["x"], a["y"], a["w"], a["h"]
    bx, by, bw, bh = b.get("x"), b.get("y"), b.get("w"), b.get("h")
    if not all(isinstance(v, (int, float)) for v in (bx, by, bw, bh)):
        return False
    return not (
        ax + aw + pad <= bx
        or bx + bw + pad <= ax
        or ay + ah + pad <= by
        or by + bh + pad <= ay
    )


def _next_placeholder_rect(existing_booths: list[dict]) -> dict:
    """为自动新建的展台挑选示意图 100×60 坐标系内不重叠的占位矩形。"""
    has_upper_booths = any(
        isinstance(b.get("y"), (int, float)) and b["y"] < 47
        for b in existing_booths
    )
    row_order = (47, 6, 16, 26, 36) if has_upper_booths else _PLACEHOLDER_ROWS
    for y in row_order:
        for x in _PLACEHOLDER_COLS:
            candidate = {"x": x, "y": y, "w": _PLACEHOLDER_W, "h": _PLACEHOLDER_H}
            if not any(_rects_overlap(candidate, b) for b in existing_booths):
                return candidate
    idx = len(existing_booths)
    return {
        "x": _PLACEHOLDER_COLS[idx % len(_PLACEHOLDER_COLS)],
        "y": _PLACEHOLDER_ROWS[(idx // len(_PLACEHOLDER_COLS)) % len(_PLACEHOLDER_ROWS)],
        "w": _PLACEHOLDER_W,
        "h": _PLACEHOLDER_H,
    }


def _build_placeholder_booth(
    booth_id: str,
    tech: dict,
    existing_booths: list[dict],
    zone_pair: tuple[str, str] | None = None,
) -> dict:
    dept = (tech.get("department") or "").strip()
    tech_name = (tech.get("name") or "").strip()
    zone, sub_zone = zone_pair or infer_zone_from_tech(tech)
    rect = _next_placeholder_rect(existing_booths)
    return {
        "id": booth_id,
        "name": f"{booth_id} 展台",
        "department": dept,
        "zone": zone,
        "sub_zone": sub_zone,
        "location": f"{booth_id} 展位",
        "intro": (
            f"展示{dept + ' ' if dept else ''}「{tech_name}」等相关创新技术成果。"
            if tech_name
            else "导入成果时自动创建的展台占位。"
        ),
        **rect,
    }


def next_tech_id(existing_ids: set[str]) -> str:
    max_num = 0
    for tid in existing_ids:
        m = re.fullmatch(r"T(\d+)", tid or "")
        if m:
            max_num = max(max_num, int(m.group(1)))
    num = max_num + 1
    while f"T{num:03d}" in existing_ids:
        num += 1
    return f"T{num:03d}"


def _next_expert_id(existing_ids: set[str]) -> str:
    max_num = 0
    for eid in existing_ids:
        m = re.fullmatch(r"E(\d+)", eid or "")
        if m:
            max_num = max(max_num, int(m.group(1)))
    num = max_num + 1
    while f"E{num:03d}" in existing_ids:
        num += 1
    return f"E{num:03d}"


def _build_expert_from_tech(expert_id: str, name: str, tech: dict) -> dict:
    return {
        "id": expert_id,
        "name": name,
        "department": (tech.get("department") or "").strip(),
        "title": "现场专家",
        "contact": "",
        "specialty": (tech.get("field") or tech.get("name") or "").strip(),
        "booth_id": (tech.get("booth_id") or "").strip(),
        "schedule": "全程在场",
    }


def _normalize_row(sheet: str, data: dict) -> dict:
    """模板不含 tags/media 列,且部分列为选填;入库前统一补默认值,
    保证 data/ 中的记录始终满足消费方(推荐/对话/前端)的完整 schema。"""
    data = dict(data)
    for field in OPTIONAL_TEXT_FIELDS[sheet]:
        data.setdefault(field, "")
    if sheet == "tech":
        data.setdefault("tags", [])
        data.setdefault("status", "published")
        data.setdefault("media", [])
    return data


def _sync_side_entities(
    lib: dict,
    tech_data: dict,
    booth_by_id: dict[str, dict],
    existing_expert_ids: set[str],
    existing_expert_keys: set[tuple[str, str]],
    added: dict,
    zone_pair: tuple[str, str] | None = None,
    explicit_zone: bool = False,
) -> None:
    """同步维护占位展台（含展区归属）、现场专家与部门字典。"""
    booth_id = (tech_data.get("booth_id") or "").strip()
    if booth_id:
        if booth_id not in booth_by_id:
            booth = _build_placeholder_booth(booth_id, tech_data, lib["booths"], zone_pair=zone_pair)
            lib["booths"].append(booth)
            booth_by_id[booth_id] = booth
            added["booths"].append(booth_id)
        elif explicit_zone and zone_pair is not None:
            booth_by_id[booth_id]["zone"] = zone_pair[0]
            booth_by_id[booth_id]["sub_zone"] = zone_pair[1]

    for name in _split_names(tech_data.get("onsite_experts") or ""):
        key = (name, booth_id)
        if key not in existing_expert_keys:
            expert_id = _next_expert_id(existing_expert_ids)
            lib["experts"].append(_build_expert_from_tech(expert_id, name, tech_data))
            existing_expert_ids.add(expert_id)
            existing_expert_keys.add(key)
            added["experts"].append(name)

    department = tech_data.get("department") or ""
    if department and department not in lib["departments"]:
        lib["departments"].append(department)
        added["departments"].append(department)


def _reconcile_updated_booth_experts(
    lib: dict,
    updated_booths: set[str],
    stale_candidates_by_booth: dict[str, set[str]],
) -> list[str]:
    """Upsert 修改成果的现场专家或展台后,清理受影响展台上不再被任何成果引用的旧现场专家记录。"""
    if not updated_booths:
        return []

    techs_by_booth: dict[str, list[dict]] = {}
    for tech in lib["techs"]:
        bid = (tech.get("booth_id") or "").strip()
        if bid in updated_booths:
            techs_by_booth.setdefault(bid, []).append(tech)

    booth_rules: dict[str, tuple[set[str], bool, bool]] = {}
    for bid in updated_booths:
        booth_techs = techs_by_booth.get(bid, [])
        active_names: set[str] = set()
        for tech in booth_techs:
            active_names.update(_split_names(tech.get("onsite_experts") or ""))
        has_techs = bool(booth_techs)
        all_have_onsite = has_techs and all(
            bool(_split_names(tech.get("onsite_experts") or ""))
            for tech in booth_techs
        )
        booth_rules[bid] = (active_names, has_techs, all_have_onsite)

    kept_experts: list[dict] = []
    removed_names: list[str] = []
    for expert in lib["experts"]:
        bid = (expert.get("booth_id") or "").strip()
        if bid not in booth_rules:
            kept_experts.append(expert)
            continue
        active_names, has_techs, all_have_onsite = booth_rules[bid]
        name = (expert.get("name") or "").strip()
        if not has_techs:
            drop = True
        elif all_have_onsite:
            drop = name not in active_names
        else:
            drop = name in stale_candidates_by_booth.get(bid, set()) and name not in active_names
        if drop:
            if name:
                removed_names.append(name)
        else:
            kept_experts.append(expert)

    lib["experts"] = kept_experts
    return removed_names


def _resolve_commit_zone(
    booth_id: str,
    raw_zone: str,
    raw_sub_zone: str,
    tech_data: dict,
    booth_by_id: dict[str, dict],
    batch_booth_zones: dict[str, tuple[tuple[str, str], bool]],
) -> tuple[tuple[str, str] | None, bool]:
    """按批内显式首个优先 > 隐式兜底推断原则解析目标展台应写入的展区。"""
    _, _, explicit_pair = validate_zone_fields(raw_zone, raw_sub_zone)
    if not booth_id:
        return explicit_pair, explicit_pair is not None

    prev = batch_booth_zones.get(booth_id)
    if prev is not None:
        prev_pair, prev_explicit = prev
        if prev_explicit:
            return prev_pair, False
        if explicit_pair is not None:
            batch_booth_zones[booth_id] = (explicit_pair, True)
            return explicit_pair, True
        return prev_pair, False

    if explicit_pair is not None:
        batch_booth_zones[booth_id] = (explicit_pair, True)
        return explicit_pair, True

    if booth_id in booth_by_id:
        return None, False

    inferred = infer_zone_from_tech(tech_data)
    batch_booth_zones[booth_id] = (inferred, False)
    return inferred, False


def commit_rows(lib: dict, rows: list[dict]) -> dict:
    """按 mode 执行新增 / Excel 台账 Upsert / PPT 补充 Enrich 并原子落库。"""
    from app.data_store import save_library
    from app.media_store import cleanup_staging_ids, commit_tech_media

    tech_by_id = {t["id"]: t for t in lib["techs"]}
    tech_by_name: dict[str, dict] = {}
    for tech in lib["techs"]:
        tname = (tech.get("name") or "").strip()
        if tname and tname not in tech_by_name:
            tech_by_name[tname] = tech
    allocated_ids: set[str] = set(tech_by_id)
    booth_by_id = {b["id"]: b for b in lib["booths"]}
    batch_booth_zones: dict[str, tuple[tuple[str, str], bool]] = {}
    existing_expert_ids = {e["id"] for e in lib["experts"]}
    existing_expert_keys = {
        (e.get("name", "").strip(), e.get("booth_id", "").strip())
        for e in lib["experts"]
    }
    added = {"techs": 0, "booths": [], "experts": [], "departments": []}
    updated = {"techs": 0}
    updated_booths: set[str] = set()
    stale_candidates_by_booth: dict[str, set[str]] = {}
    skipped = 0
    used_staging_ids: set[str] = set()

    for row in rows:
        sheet = row["sheet"]
        mode = row.get("mode") or "upsert"
        raw_media = row.get("media")
        data = clean_commit_data(sheet, row["data"])
        record_id = (data.get("id") or "").strip()
        tech_name = (data.get("name") or "").strip()
        if not record_id and mode == "upsert" and tech_name:
            matched = tech_by_name.get(tech_name)
            if matched is not None:
                record_id = matched["id"]
            else:
                record_id = next_tech_id(allocated_ids)
                allocated_ids.add(record_id)
            data["id"] = record_id
        if not record_id:
            skipped += 1
            continue
        allocated_ids.add(record_id)

        existing = tech_by_id.get(record_id)

        if mode == "enrich":
            if existing is None:
                skipped += 1
                continue
            for field in PPT_DETAIL_FIELDS:
                if field in data:
                    existing[field] = data[field]
            for field in PPT_OVERLAP_FIELDS:
                if data.get(field):
                    existing[field] = data[field]
            existing.setdefault("tags", [])
            existing.setdefault("status", "published")
            existing.setdefault("media", [])
            if raw_media is not None:
                persisted_media, row_sids = commit_tech_media(
                    record_id,
                    raw_media,
                    existing.get("media") or [],
                )
                existing["media"] = persisted_media
                used_staging_ids.update(row_sids)
            updated["techs"] += 1
            continue

        raw_zone = data.pop("zone", "")
        raw_sub_zone = data.pop("sub_zone", "")
        booth_id = (data.get("booth_id") or "").strip()

        if existing is not None:
            if mode == "create":
                skipped += 1
                continue
            old_booth_id = (existing.get("booth_id") or "").strip()
            old_onsite_names = _split_names(existing.get("onsite_experts") or "")
            if old_booth_id:
                updated_booths.add(old_booth_id)
                stale_candidates_by_booth.setdefault(old_booth_id, set()).update(old_onsite_names)
            # upsert: 更新 Excel 台账字段,完整保留已有 PPT 细节、标签与图片
            for field in EXCEL_TECH_FIELDS:
                if field != "id" and field in data:
                    existing[field] = data[field]
            for field in OPTIONAL_TEXT_FIELDS[sheet]:
                existing.setdefault(field, "")
            existing.setdefault("tags", [])
            existing.setdefault("status", "published")
            existing.setdefault("media", [])
            new_booth_id = (existing.get("booth_id") or "").strip()
            if new_booth_id:
                updated_booths.add(new_booth_id)
            zone_pair, explicit_zone = _resolve_commit_zone(
                booth_id,
                raw_zone,
                raw_sub_zone,
                existing,
                booth_by_id,
                batch_booth_zones,
            )
            _sync_side_entities(
                lib,
                existing,
                booth_by_id,
                existing_expert_ids,
                existing_expert_keys,
                added,
                zone_pair=zone_pair,
                explicit_zone=explicit_zone,
            )
            updated["techs"] += 1
            continue

        # 新增成果 (upsert 新编号 或 create)
        data = _normalize_row(sheet, data)
        if raw_media is not None:
            persisted_media, row_sids = commit_tech_media(record_id, raw_media, [])
            data["media"] = persisted_media
            used_staging_ids.update(row_sids)
        zone_pair, explicit_zone = _resolve_commit_zone(
            booth_id,
            raw_zone,
            raw_sub_zone,
            data,
            booth_by_id,
            batch_booth_zones,
        )
        lib["techs"].append(data)
        tech_by_id[record_id] = data
        if tech_name and tech_name not in tech_by_name:
            tech_by_name[tech_name] = data
        added["techs"] += 1
        _sync_side_entities(
            lib,
            data,
            booth_by_id,
            existing_expert_ids,
            existing_expert_keys,
            added,
            zone_pair=zone_pair,
            explicit_zone=explicit_zone,
        )

    removed_experts = _reconcile_updated_booth_experts(
        lib,
        updated_booths,
        stale_candidates_by_booth,
    )
    save_library(lib)
    cleanup_staging_ids(used_staging_ids)
    return {
        "added": added,
        "updated": updated,
        "removed": {"experts": removed_experts},
        "skipped": skipped,
    }
