"""展区兜底推理与展台展区规范化单元测试。"""

from app.zones import (
    AI_STACK_ZONE,
    infer_zone_from_tech,
    normalize_booth_zone,
    validate_zone_fields,
)


def test_infer_zone_ai_apps_not_hijacked_by_broad_security_or_collab_words():
    """含“人机安全 / 数据安全 / 端边云协同 / 跨部门合作”的 AI 应用/视觉/机器人成果应准确落入 AI全栈·应用。"""
    cases = [
        {
            "name": "自适应协作机器人系统",
            "department": "智能制造部",
            "field": "人工智能",
            "summary": "力控算法保证人机安全，支持跨部门合作与人机协同柔性装配。",
        },
        {
            "name": "工业视觉大模型质检平台",
            "department": "智能制造部",
            "field": "工业视觉检测 / 智能制造",
            "summary": "面向精密制造产线的端边云协同视觉质检系统，支持私有化部署保障制造数据安全。",
        },
        {
            "name": "多语种智能会议纪要助手",
            "department": "数字办公部",
            "field": "人工智能",
            "summary": "支持跨部门合作评审会语音转写与纪要生成，保障内部数据安全。",
        },
        {
            "name": "RPA+AI 财务与供应链单据自动稽核机器人",
            "department": "数字办公部",
            "field": "数字化转型",
            "summary": "融合 OCR 与大模型语义比对的跨系统流程机器人，支持跨部门协同审核。",
        },
    ]
    for tech in cases:
        assert infer_zone_from_tech(tech) == (AI_STACK_ZONE, "应用"), tech["name"]


def test_infer_zone_real_security_ecosystem_dev_infra_and_general():
    """真正安全、生态、辅助研发、基础设施与未知通用成果分别落入对应展区。"""
    # 安全
    assert infer_zone_from_tech({
        "name": "研发代码与大模型输入敏感信息防泄漏网关",
        "department": "信息安全部",
        "field": "数字化转型",
        "summary": "实时识别 PII、密钥与源码片段脱敏审计。",
    }) == ("安全", "")
    assert infer_zone_from_tech({
        "name": "工业控制网络异常流量感知与微隔离探针",
        "department": "信息安全部",
        "field": "数字化转型",
        "summary": "旁路镜像采集流量并拦截越权指令。",
    }) == ("安全", "")
    assert infer_zone_from_tech({
        "name": "企业软件供应链 SBOM 成分分析与开源漏洞雷达",
        "department": "信息安全部",
        "field": "信息安全",
        "summary": "自动扫描开源依赖漏洞。",
    }) == ("安全", "")
    assert infer_zone_from_tech({
        "name": "量子加密传输网关",
        "department": "网络实验室",
        "field": "量子通信",
        "tags": ["量子通信", "安全"],
        "summary": "面向骨干网的量子加密通信网关。",
    }) == ("安全", "")

    # 生态
    assert infer_zone_from_tech({
        "name": "高效储能技术",
        "department": "能源技术部",
        "field": "新能源",
        "summary": "面向园区削峰填谷的复合储能系统。",
    }) == ("生态", "")
    assert infer_zone_from_tech({
        "name": "多级安全库存动态水位与补货仿真系统",
        "department": "智慧物流部",
        "field": "大数据",
        "summary": "考虑供应商交期波动的动态安全库存计算与补货平台。",
    }) == ("生态", "")
    assert infer_zone_from_tech({
        "name": "厂区碳足迹全生命周期自动核算与绿证看板",
        "department": "能源技术部",
        "field": "新能源",
        "summary": "生成单品碳足迹报告与绿证管理。",
    }) == ("生态", "")

    # AI全栈 · 辅助研发
    assert infer_zone_from_tech({
        "name": "全栈代码生成与存量系统单元测试补全助手",
        "department": "研发效能部",
        "field": "人工智能",
        "summary": "面向老旧系统的代码解释与单测补全。",
    }) == (AI_STACK_ZONE, "辅助研发")

    # AI全栈 · 基础设施
    assert infer_zone_from_tech({
        "name": "异构 GPU 算力池化与 Serverless 推理调度平台",
        "department": "AI 平台部",
        "field": "人工智能",
        "summary": "统一纳管多卡算力并提供弹性推理调度。",
    }) == (AI_STACK_ZONE, "基础设施")

    # 未知通用成果即使含“人机安全 / 协同 / 合作”也不误落入安全或生态
    assert infer_zone_from_tech({
        "name": "新型复合陶瓷实验装置",
        "department": "新材料研究院",
        "field": "材料",
        "summary": "具备人机安全防护机制，支持跨部门协同合作验证。",
    }) == ("综合", "")


def test_normalize_booth_zone_ai_stack_missing_sub_zone_stays_in_ai_stack():
    """zone=='AI全栈' 但 sub_zone 缺失时，仅在 AI_STACK_SUB_ZONES 内推断，不因 intro 含安全/协同/能源误跳出。"""
    dev_booth = {
        "id": "X01",
        "name": "研发效能展台",
        "zone": "AI全栈",
        "sub_zone": "",
        "intro": "聚焦信息安全防泄漏与跨部门协同下的代码生成与单元测试补全。",
    }
    assert normalize_booth_zone(dev_booth) == (AI_STACK_ZONE, "辅助研发")

    infra_booth = {
        "id": "X02",
        "name": "算力底座展台",
        "zone": "AI全栈",
        "sub_zone": "",
        "intro": "面向园区能源协同与安全审计的异构 GPU 算力池化与 RAG 知识库底座。",
    }
    assert normalize_booth_zone(infra_booth) == (AI_STACK_ZONE, "基础设施")

    fallback_booth = {
        "id": "X03",
        "name": "AI 创新展台",
        "zone": "AI全栈",
        "sub_zone": "",
        "intro": "展示跨部门安全协同与绿色园区相关方案。",
    }
    assert normalize_booth_zone(fallback_booth) == (AI_STACK_ZONE, "应用")


def test_validate_zone_fields_contract():
    assert validate_zone_fields("", "") == ([], [], None)
    assert validate_zone_fields("AI全栈", "应用") == ([], [], ("AI全栈", "应用"))
    errors, _, pair = validate_zone_fields("AI全栈", "")
    assert errors and pair is None
    errors, warnings, pair = validate_zone_fields("安全", "应用")
    assert errors == [] and warnings and pair == ("安全", "")
