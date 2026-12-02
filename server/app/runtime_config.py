"""运行时 LLM 配置:gitignored JSON 覆盖 .env 默认值,保存即热生效。

配置文件默认 server/.llm-config.json(已 gitignore);测试用
INNOVATION_LLM_CONFIG_FILE 指向临时文件隔离。settings 单例在每次
请求时被 recommend/llm 实时读取,因此这里直接改写单例即完成热切换。
"""

import ipaddress
import json
import math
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
    "llm_verify_ssl",
    "llm_proxy_mode",
    "llm_timeout_seconds",
    "vision_base_url",
    "vision_api_key",
    "vision_model",
)

_VALID_PROXY_MODES = frozenset({"auto", "direct", "system"})
_MIN_LLM_TIMEOUT_SECONDS = 10.0
_MAX_LLM_TIMEOUT_SECONDS = 120.0
_DEFAULT_LLM_TIMEOUT_SECONDS = 45.0


def _parse_timeout_seconds(value) -> float:
    if isinstance(value, bool):
        raise ValueError("单次请求超时必须为 10 到 120 之间的数字")
    try:
        parsed = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("单次请求超时必须为 10 到 120 之间的数字") from exc
    if not math.isfinite(parsed) or parsed < _MIN_LLM_TIMEOUT_SECONDS or parsed > _MAX_LLM_TIMEOUT_SECONDS:
        raise ValueError("单次请求超时需在 10 到 120 秒之间")
    return parsed

# 并发保存串行化:防止两个保存请求交错写坏配置文件
_SAVE_LOCK = threading.Lock()

# 公司内网自部署大模型常见私有网段(RFC 1918 + RFC 6598 CGNAT + IPv6 ULA)
_INTRANET_NETWORKS = (
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("100.64.0.0/10"),
    ipaddress.ip_network("fc00::/7"),
)

# 始终禁止的云元数据主机名与特殊 IP(即使允许内网/配置白名单也不可访问)
_BLOCKED_METADATA_HOSTS = frozenset({
    "metadata.google.internal",
    "metadata.goog",
    "metadata.azure.com",
    "instance-data",
})
_BLOCKED_METADATA_IPS = frozenset({
    ipaddress.ip_address("fd00:ec2::254"),
})


def _unwrap_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address):
    """还原 IPv4-mapped IPv6(::ffff:169.254.169.254 -> 169.254.169.254),防止绕过网段检查。"""
    mapped = getattr(ip, "ipv4_mapped", None)
    return mapped if mapped is not None else ip


def _is_intranet_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return any(ip in net for net in _INTRANET_NETWORKS)


def _allowed_host_entries() -> list[str]:
    raw = settings.llm_allowed_hosts or ""
    return [item.strip().lower().rstrip(".") for item in raw.split(",") if item.strip()]


def _host_matches_allowlist(
    lowered_host: str,
    ip: ipaddress.IPv4Address | ipaddress.IPv6Address | None,
    entries: list[str],
) -> bool:
    for entry in entries:
        if ip is not None:
            if "/" in entry:
                try:
                    net = ipaddress.ip_network(entry, strict=False)
                except ValueError:
                    continue
                if ip.version == net.version and ip in net:
                    return True
            else:
                try:
                    entry_ip = _unwrap_ip(ipaddress.ip_address(entry))
                except ValueError:
                    continue
                if ip == entry_ip:
                    return True
        else:
            if entry.startswith("*."):
                suffix = entry[1:]  # 含前导点,如 .corp.local
                bare = entry[2:]
                if lowered_host == bare or lowered_host.endswith(suffix):
                    return True
            elif lowered_host == entry:
                return True
    return False


_DIRECT_HOST_SUFFIXES = (".localhost", ".local", ".internal", ".lan", ".intra", ".corp")


def is_direct_host_url(url: str) -> bool:
    """判断目标 URL 是否适合直连(任意固定 IP 地址或内网/本机后缀域名)。

    无论固定 IP 属于 RFC1918 私网段(10/8, 172.16/12, 192.168/16)还是企业自建
    固定公网段(如 118.x.x.x:8091),走系统/外网代理(如 127.0.0.1:10808)常返回 503,
    因此 auto 模式下固定 IP 默认直连。
    """
    host = urlsplit((url or "").strip()).hostname
    if not host:
        return False
    lowered = host.lower().rstrip(".")
    if lowered == "localhost" or lowered.endswith(_DIRECT_HOST_SUFFIXES):
        return True
    try:
        ipaddress.ip_address(lowered)
        return True
    except ValueError:
        return False


def is_direct_intranet_url(url: str) -> bool:
    """向后兼容别名:判断目标 URL 是否为直连 IP/内网地址。"""
    return is_direct_host_url(url)


def validate_base_url(url: str) -> None:
    """URL 与 SSRF 校验:兼容公司内网固定 IP/内网域名直连,同时阻断云元数据与未授权环回。

    规则:
    1. 仅允许 http:// 或 https:// 且必须包含合法主机名与端口;
    2. 始终拦截云元数据主机/链路本地(169.254.0.0/16, fe80::/10, fd00:ec2::254)、
       未指定(0.0.0.0/::)与组播地址;
    3. 若 server/.env 配置了 LLM_ALLOWED_HOSTS(支持域名/*.后缀/IP/CIDR),仅放行命中白名单的目标
       (包括白名单中显式列出的 127.0.0.1/localhost);
    4. 未配置白名单时:
       - 本机环回(127.0.0.0/8, ::1, localhost)默认拒绝,防止打向平台自身或本机服务;
       - 内网私有 IP(10/8, 172.16/12, 192.168/16, 100.64/10, fc00::/7)与 .local/.internal
         在 LLM_ALLOW_PRIVATE_NETWORK=true(默认)时放行,关闭时拒绝。
    """
    cleaned = (url or "").strip()
    parts = urlsplit(cleaned)
    if parts.scheme not in ("http", "https"):
        raise ValueError("接口地址必须使用 http:// 或 https://")
    host = parts.hostname
    if not host:
        raise ValueError("接口地址缺少主机名")
    try:
        _ = parts.port
    except ValueError as exc:
        raise ValueError("接口地址端口号格式不正确") from exc

    lowered = host.lower().rstrip(".")
    if lowered in _BLOCKED_METADATA_HOSTS:
        raise ValueError("接口地址不允许指向云元数据主机")

    ip = None
    try:
        ip = _unwrap_ip(ipaddress.ip_address(lowered))
    except ValueError:
        ip = None

    if ip is not None:
        if (
            ip.is_link_local
            or ip.is_unspecified
            or ip.is_multicast
            or ip in _BLOCKED_METADATA_IPS
        ):
            raise ValueError("接口地址不允许指向链路本地/云元数据/无效地址")

    allowlist = _allowed_host_entries()
    if allowlist:
        if _host_matches_allowlist(lowered, ip, allowlist):
            return
        raise ValueError("接口地址不在 LLM_ALLOWED_HOSTS 白名单允许范围内")

    if ip is not None:
        if ip.is_loopback:
            raise ValueError(
                "接口地址不允许指向本机环回地址(如同机部署请在 server/.env 配置 LLM_ALLOWED_HOSTS=127.0.0.1)"
            )
        if _is_intranet_ip(ip):
            if settings.llm_allow_private_network:
                return
            raise ValueError(
                "接口地址不允许指向私网地址(内网部署请在 server/.env 设置 LLM_ALLOW_PRIVATE_NETWORK=true)"
            )
        if not ip.is_global:
            raise ValueError("接口地址不允许指向保留或非公网地址")
        return

    if lowered == "localhost" or lowered.endswith(".localhost"):
        raise ValueError(
            "接口地址不允许指向本机主机名(如同机部署请在 server/.env 配置 LLM_ALLOWED_HOSTS=localhost)"
        )
    if lowered.endswith((".local", ".internal")) and not settings.llm_allow_private_network:
        raise ValueError(
            "接口地址不允许指向内网主机名(内网部署请在 server/.env 设置 LLM_ALLOW_PRIVATE_NETWORK=true)"
        )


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
    loaded = {field: data[field] for field in _FIELDS if field in data}
    if "llm_timeout_seconds" in loaded:
        try:
            loaded["llm_timeout_seconds"] = _parse_timeout_seconds(loaded["llm_timeout_seconds"])
        except ValueError:
            loaded.pop("llm_timeout_seconds", None)
    return loaded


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

    raw_proxy_mode = cfg.get("llm_proxy_mode")
    proxy_mode = (
        eff["llm_proxy_mode"]
        if raw_proxy_mode is None
        else str(raw_proxy_mode).strip().lower()
    ) or "auto"
    if proxy_mode not in _VALID_PROXY_MODES:
        raise ValueError("LLM 代理策略仅支持 auto / direct / system")

    raw_timeout = cfg.get("llm_timeout_seconds")
    if raw_timeout is None:
        try:
            timeout_seconds = _parse_timeout_seconds(eff.get("llm_timeout_seconds"))
        except ValueError:
            timeout_seconds = _DEFAULT_LLM_TIMEOUT_SECONDS
    else:
        timeout_seconds = _parse_timeout_seconds(raw_timeout)

    merged = {
        "mock_ai": bool(cfg["mock_ai"]) if cfg.get("mock_ai") is not None else eff["mock_ai"],
        "llm_base_url": merge("llm_base_url").strip(),
        "llm_api_key": merge("llm_api_key").strip(),
        "llm_model": merge("llm_model").strip(),
        "llm_verify_ssl": (
            bool(cfg["llm_verify_ssl"])
            if cfg.get("llm_verify_ssl") is not None
            else bool(eff["llm_verify_ssl"])
        ),
        "llm_proxy_mode": proxy_mode,
        "llm_timeout_seconds": timeout_seconds,
        "vision_base_url": merge("vision_base_url").strip(),
        "vision_api_key": merge("vision_api_key").strip(),
        "vision_model": merge("vision_model").strip(),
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
