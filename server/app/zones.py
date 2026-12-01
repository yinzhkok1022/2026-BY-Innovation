"""展馆展区与子分类规范、校验与兼容兜底推理。"""

MAIN_ZONES: tuple[str, ...] = ("AI全栈", "安全", "生态", "综合")
AI_STACK_ZONE = "AI全栈"
AI_STACK_SUB_ZONES: tuple[str, ...] = ("辅助研发", "基础设施", "应用")

_SECURITY_KEYWORDS = (
    "信息安全", "网络安全", "数据安全", "工控安全", "安全网关",
    "安全审计", "安全加固", "等保", "零信任", "防泄漏", "脱敏", "微隔离",
    "sbom", "漏洞", "隐私计算", "加密", "量子密钥", "风控",
    "异常流量", "入侵检测", "探针", "安防", "涉密",
)
_ECOSYSTEM_KEYWORDS = (
    "生态", "供应链", "物流", "冷链", "仓储", "库存", "补货",
    "园区", "零碳", "碳足迹", "绿证", "微电网", "储能", "光伏",
    "能源", "节能", "减排", "空压机", "暖通", "撮合",
    "物联网", "采集网关",
)
_DEV_ASSIST_KEYWORDS = (
    "辅助研发", "代码", "单元测试", "单测", "研发效能", "hil", "硬件在环",
    "离线编程", "评测基准", "幻觉", "工时效能", "技术债", "虚拟调试",
    "研发助手", "编程", "静态扫描",
)
_INFRA_KEYWORDS = (
    "基础设施", "算力", "gpu", "知识库", "rag", "检索增强", "指标中台",
    "取数", "主数据", "数据治理", "血缘", "数字大屏", "大模型底座",
    "问答底座", "ai 平台", "ai平台", "数据智能", "数据中台", "推理调度",
    "模型底座", "数据中心", "液冷", "sdk",
)
_APP_KEYWORDS = (
    "人工智能", "大模型", "视觉", "质检", "缺陷检测", "aoi", "机器人",
    "数字员工", "客服", "会议纪要", "rpa", "合同", "ocr", "预测性维护",
    "排产", "数字孪生", "声光", "声学", "营销", "舆情", "voc", "抓取",
    "bin-picking", "焊缝", "清洗", "喷码", "三坐标", "注塑", "低代码",
    "智能制造", "语音转写", "智能助手", "深度学习", "目标检测",
)

_FIELD_WEIGHTS: tuple[tuple[str, int], ...] = (
    ("zone", 3),
    ("field", 3),
    ("name", 3),
    ("department", 2),
    ("summary", 1),
    ("intro", 1),
)

_ALL_ZONE_BUCKETS: tuple[tuple[tuple[str, str], tuple[str, ...]], ...] = (
    (("安全", ""), _SECURITY_KEYWORDS),
    ((AI_STACK_ZONE, "辅助研发"), _DEV_ASSIST_KEYWORDS),
    ((AI_STACK_ZONE, "基础设施"), _INFRA_KEYWORDS),
    (("生态", ""), _ECOSYSTEM_KEYWORDS),
    ((AI_STACK_ZONE, "应用"), _APP_KEYWORDS),
)

_AI_SUB_ZONE_BUCKETS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("辅助研发", _DEV_ASSIST_KEYWORDS),
    ("基础设施", _INFRA_KEYWORDS),
    ("应用", _APP_KEYWORDS),
)


def format_zone_label(zone: str, sub_zone: str = "") -> str:
    return f"{zone} · {sub_zone}" if zone == AI_STACK_ZONE and sub_zone else zone


def _extract_weighted_fields(tech: dict) -> tuple[list[tuple[str, int]], list[str]]:
    fields: list[tuple[str, int]] = []
    for key, weight in _FIELD_WEIGHTS:
        val = str(tech.get(key) or "").strip().lower()
        if val:
            fields.append((val, weight))
    tags = [str(t).strip().lower() for t in (tech.get("tags") or []) if str(t).strip()]
    if tags:
        fields.append((" ".join(tags), 3))
    return fields, tags


def _score_keywords(weighted_fields: list[tuple[str, int]], keywords: tuple[str, ...]) -> int:
    score = 0
    for text, weight in weighted_fields:
        for kw in keywords:
            if kw in text:
                score += weight
    return score


def _infer_ai_stack_sub_zone(probe: dict) -> str:
    """仅在 AI_STACK_SUB_ZONES（辅助研发/基础设施/应用）内按权重打分推断子分类。"""
    weighted_fields, _ = _extract_weighted_fields(probe)
    best_sub = "应用"
    best_score = 0
    for sub_zone, keywords in _AI_SUB_ZONE_BUCKETS:
        score = _score_keywords(weighted_fields, keywords)
        if score > best_score:
            best_score = score
            best_sub = sub_zone
    return best_sub


def infer_zone_from_tech(tech: dict) -> tuple[str, str]:
    """根据成果/展台字段权重与领域关键词打分兜底推断 (zone, sub_zone)，用于兼容旧表与历史数据。"""
    weighted_fields, tags = _extract_weighted_fields(tech)
    exact_field = str(tech.get("field") or "").strip().lower()

    best_pair: tuple[str, str] = ("综合", "")
    best_score = 0
    for pair, keywords in _ALL_ZONE_BUCKETS:
        score = _score_keywords(weighted_fields, keywords)
        if pair == ("安全", "") and (exact_field == "安全" or "安全" in tags):
            score += 3
        if score > best_score:
            best_score = score
            best_pair = pair
    return best_pair


def _build_booth_probe(booth: dict, related_techs: list[dict] | None) -> dict:
    probe = dict(booth)
    if related_techs:
        probe["field"] = " ".join(str(t.get("field") or "") for t in related_techs)
        probe["name"] = " ".join(
            part
            for part in [str(booth.get("name") or ""), *(str(t.get("name") or "") for t in related_techs)]
            if part
        )
        probe["summary"] = " ".join(str(t.get("summary") or "") for t in related_techs)
        probe["tags"] = [tag for t in related_techs for tag in (t.get("tags") or [])]
    return probe


def normalize_booth_zone(
    booth: dict,
    related_techs: list[dict] | None = None,
) -> tuple[str, str]:
    """将展台规范化为 (zone, sub_zone)，兼容尚未迁移的旧展区名称。"""
    zone = str(booth.get("zone") or "").strip()
    sub_zone = str(booth.get("sub_zone") or "").strip()

    if zone in MAIN_ZONES:
        if zone == AI_STACK_ZONE:
            if sub_zone in AI_STACK_SUB_ZONES:
                return (AI_STACK_ZONE, sub_zone)
            probe = _build_booth_probe(booth, related_techs)
            probe["zone"] = ""
            return (AI_STACK_ZONE, _infer_ai_stack_sub_zone(probe))
        return (zone, "")

    return infer_zone_from_tech(_build_booth_probe(booth, related_techs))


def validate_zone_fields(
    raw_zone: str,
    raw_sub_zone: str,
) -> tuple[list[str], list[str], tuple[str, str] | None]:
    """校验传入的展区与展区分类；返回 (errors, warnings, 显式规范化结果或 None)。"""
    zone = (raw_zone or "").strip()
    sub_zone = (raw_sub_zone or "").strip()

    if not zone and not sub_zone:
        return [], [], None

    if not zone and sub_zone:
        return [
            f"填写了展区分类「{sub_zone}」但未填写「展区」，请补全展区（{' / '.join(MAIN_ZONES)}）"
        ], [], None

    if zone not in MAIN_ZONES:
        return [
            f"展区「{zone}」无效，仅支持：{' / '.join(MAIN_ZONES)}"
        ], [], None

    if zone == AI_STACK_ZONE:
        if not sub_zone:
            return [
                f"展区为「{AI_STACK_ZONE}」时必须填写展区分类（{' / '.join(AI_STACK_SUB_ZONES)}）"
            ], [], None
        if sub_zone not in AI_STACK_SUB_ZONES:
            return [
                f"AI全栈展区分类「{sub_zone}」无效，仅支持：{' / '.join(AI_STACK_SUB_ZONES)}"
            ], [], None
        return [], [], (AI_STACK_ZONE, sub_zone)

    warnings: list[str] = []
    if sub_zone:
        warnings.append(f"展区「{zone}」无需填写展区分类「{sub_zone}」，导入时将自动忽略")
    return [], warnings, (zone, "")
