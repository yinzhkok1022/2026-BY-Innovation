"""运行时 LLM 配置:gitignored JSON 覆盖 .env 默认值,保存即热生效。

配置文件默认 server/.llm-config.json(已 gitignore);测试用
INNOVATION_LLM_CONFIG_FILE 指向临时文件隔离。settings 单例在每次
请求时被 recommend/llm 实时读取,因此这里直接改写单例即完成热切换。
"""

import ipaddress
import json
import os
import threading
from pathlib import Path
from urllib.parse import urlsplit

from app.config import settings

_FIELDS = (
    "mock_ai",
    "llm_base_url",
    "llm_api_key",
    "llm_model",
    "vision_base_url",
    "vision_api_key",
    "vision_model",
)

# 并发保存串行化:防止两个保存请求交错写坏配置文件
_SAVE_LOCK = threading.Lock()


def validate_base_url(url: str) -> None:
    """SSRF 防护:仅允许 http/https 且拒绝本机/私网/链路本地(含云元数据)地址。

    不做 DNS 解析校验,避免离线环境与测试抖动;已认证攻击者配置自己
    域名的残余风险,等厂商确定后再以域名白名单兜底。
    """
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https"):
        raise ValueError("LLM_BASE_URL 必须使用 http:// 或 https://")
    host = parts.hostname
    if not host:
        raise ValueError("LLM_BASE_URL 缺少主机名")
    lowered = host.lower().rstrip(".")
    if lowered == "localhost" or lowered.endswith((".localhost", ".local", ".internal")):
        raise ValueError("LLM_BASE_URL 不允许指向本机/内网主机名")
    try:
        ip = ipaddress.ip_address(lowered)
    except ValueError:
        return  # 普通域名,此处不做解析
    if not ip.is_global:
        raise ValueError("LLM_BASE_URL 不允许指向私网/环回/链路本地地址")


def config_path() -> Path:
    env = os.environ.get("INNOVATION_LLM_CONFIG_FILE")
    if env:
        return Path(env)
    return Path(__file__).parents[1] / ".llm-config.json"


def load_runtime() -> dict:
    """损坏的配置文件按不存在处理,不让启动或请求崩溃。"""
    path = config_path()
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {field: data[field] for field in _FIELDS if field in data}


def effective_settings() -> dict:
    merged = {field: getattr(settings, field) for field in _FIELDS}
    merged.update(load_runtime())
    return merged


def apply_to_settings(cfg: dict) -> None:
    for field in _FIELDS:
        if field in cfg:
            setattr(settings, field, cfg[field])


def apply_runtime_on_startup() -> None:
    """启动时把持久化的运行时配置应用回 settings 单例,保证重启不丢。"""
    apply_to_settings(load_runtime())


def effective_vision_connection() -> dict | None:
    """解析生效的 PPT 视觉模型连接参数;未配置 vision_model 返回 None。

    vision_base_url / vision_api_key 留空时自动复用主 LLM 配置,方便同网关仅切换模型名。
    """
    eff = effective_settings()
    model = (eff["vision_model"] or "").strip()
    if not model:
        return None
    base_url = (eff["vision_base_url"] or "").strip() or (eff["llm_base_url"] or "").strip()
    api_key = (eff["vision_api_key"] or "").strip() or (eff["llm_api_key"] or "").strip()
    return {"base_url": base_url, "api_key": api_key, "model": model}


def validate_effective_llm() -> None:
    """启动红线:生效配置为真实 LLM 模式时必须有 API Key 且 base_url 合规,不静默降级。"""
    eff = effective_settings()
    if eff["vision_base_url"]:
        try:
            validate_base_url(eff["vision_base_url"])
        except ValueError as exc:
            raise RuntimeError(f"VISION_BASE_URL 不合规:{exc}") from exc
    if eff["mock_ai"]:
        return
    if not eff["llm_api_key"]:
        raise RuntimeError("LLM_API_KEY 未配置")
    if not eff["llm_base_url"]:
        raise RuntimeError("LLM_BASE_URL 未配置")
    try:
        validate_base_url(eff["llm_base_url"])
    except ValueError as exc:
        raise RuntimeError(f"LLM_BASE_URL 不合规:{exc}") from exc


def _atomic_write_json(path: Path, data: dict) -> None:
    """临时文件 + os.replace 原子替换,任何时刻磁盘上不会有半截配置。"""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.chmod(tmp, 0o600)  # 含明文 API key,仅属主可读;Windows 上为尽力而为
    os.replace(tmp, path)


def save_runtime(cfg: dict) -> dict:
    """合并保存并热生效;违反红线时抛 ValueError(路由转 400)。

    部分字段语义:字段值为 None 表示"本次未提供",保留当前生效值,
    防止只改一个开关的 POST 把其余配置静默覆盖回默认;
    llm_api_key 额外约定空串同样保留(前端密码框回显掩码不能反灌),
    需要吊销密钥时显式传 clear_api_key=True。
    """
    eff = effective_settings()

    def merge(field: str) -> str:
        value = cfg.get(field)
        if value is None:
            return eff[field]
        return value if isinstance(value, str) else str(value)

    merged = {
        "mock_ai": bool(cfg["mock_ai"]) if cfg.get("mock_ai") is not None else eff["mock_ai"],
        "llm_base_url": merge("llm_base_url"),
        "llm_api_key": merge("llm_api_key"),
        "llm_model": merge("llm_model"),
        "vision_base_url": merge("vision_base_url"),
        "vision_api_key": merge("vision_api_key"),
        "vision_model": merge("vision_model"),
    }
    if cfg.get("clear_api_key"):
        merged["llm_api_key"] = ""
    else:
        merged["llm_api_key"] = merged["llm_api_key"] or eff["llm_api_key"]
    if cfg.get("clear_vision_api_key"):
        merged["vision_api_key"] = ""
    else:
        merged["vision_api_key"] = merged["vision_api_key"] or eff["vision_api_key"]
    if not merged["mock_ai"] and not (
        merged["llm_base_url"] and merged["llm_api_key"] and merged["llm_model"]
    ):
        raise ValueError("真实 LLM 模式需要配置 base_url、api_key 与 model")
    if merged["llm_base_url"]:
        validate_base_url(merged["llm_base_url"])
    if merged["vision_base_url"]:
        validate_base_url(merged["vision_base_url"])
    if not merged["mock_ai"] and merged["vision_model"].strip():
        eff_v_url = merged["vision_base_url"].strip() or merged["llm_base_url"].strip()
        eff_v_key = merged["vision_api_key"].strip() or merged["llm_api_key"].strip()
        if not (eff_v_url and eff_v_key):
            raise ValueError("视觉模型需要可用的接口地址与 API Key(可填写独立值或复用主模型配置)")
    with _SAVE_LOCK:
        _atomic_write_json(config_path(), merged)
    apply_to_settings(merged)
    return merged


def masked_key(key: str) -> str:
    if not key:
        return ""
    # 短 key(测试/临时凭据)不回显任何明文片段,否则 4 字符会被整段吐出
    if len(key) <= 8:
        return "••••"
    return "••••" + key[-4:]
