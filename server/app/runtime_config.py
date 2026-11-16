"""运行时 LLM 配置:gitignored JSON 覆盖 .env 默认值,保存即热生效。

配置文件默认 server/.llm-config.json(已 gitignore);测试用
INNOVATION_LLM_CONFIG_FILE 指向临时文件隔离。settings 单例在每次
请求时被 recommend/llm 实时读取,因此这里直接改写单例即完成热切换。
"""

import ipaddress
import json
import os
from pathlib import Path
from urllib.parse import urlsplit

from app.config import settings

_FIELDS = ("mock_ai", "llm_base_url", "llm_api_key", "llm_model")


def validate_base_url(url: str) -> None:
    """SSRF 防护:强制 https 且拒绝本机/私网/链路本地(含云元数据)地址。

    不做 DNS 解析校验,避免离线环境与测试抖动;已认证攻击者配置自己
    https 域名的残余风险,等厂商确定后再以域名白名单兜底。
    """
    parts = urlsplit(url)
    if parts.scheme != "https":
        raise ValueError("LLM_BASE_URL 必须使用 https://")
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


def validate_effective_llm() -> None:
    """启动红线:生效配置为真实 LLM 模式时必须有 API Key 且 base_url 合规,不静默降级。"""
    eff = effective_settings()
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


def save_runtime(cfg: dict) -> dict:
    """合并保存并热生效;违反红线时抛 ValueError(路由转 400)。

    api_key 为空串表示保留已配置值,避免界面回显掩码后误清空。
    """
    eff = effective_settings()
    merged = {
        "mock_ai": bool(cfg.get("mock_ai", eff["mock_ai"])),
        "llm_base_url": str(cfg.get("llm_base_url") or ""),
        "llm_api_key": str(cfg.get("llm_api_key") or "") or eff["llm_api_key"],
        "llm_model": str(cfg.get("llm_model") or ""),
    }
    if not merged["mock_ai"] and not (
        merged["llm_base_url"] and merged["llm_api_key"] and merged["llm_model"]
    ):
        raise ValueError("真实 LLM 模式需要配置 base_url、api_key 与 model")
    if merged["llm_base_url"]:
        validate_base_url(merged["llm_base_url"])
    config_path().write_text(
        json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    apply_to_settings(merged)
    return merged


def masked_key(key: str) -> str:
    if not key:
        return ""
    return "••••" + key[-4:]
