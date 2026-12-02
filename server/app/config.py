from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # 从 server/.env 读取默认值(uvicorn 以 server/ 为工作目录启动)
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    mock_ai: bool = True
    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_model: str = ""
    # 是否允许内网私有 IP / 内网域名作为大模型接口地址(公司内网固定 IP 自部署模型直连场景);
    # 始终拦截云元数据/链路本地(169.254.0.0/16, fe80::/10)、未指定与组播地址;
    # 本机环回(127.0.0.1/localhost)默认拦截,同机部署可通过 llm_allowed_hosts 显式放行
    llm_allow_private_network: bool = True
    # 可选主机/网段白名单(逗号分隔,支持域名/*.后缀/IP/CIDR,如 10.10.20.30,192.168.1.0/24,127.0.0.1);
    # 非空时仅放行命中白名单的地址(并放行白名单中显式列出的环回地址)
    llm_allowed_hosts: str = ""
    # 是否校验大模型 HTTPS 服务端 TLS 证书(内网固定 IP 使用自签名 HTTPS 证书时可关闭)
    llm_verify_ssl: bool = True
    # 代理连接策略:auto(默认,固定 IP 与内网域名自动直连,公网域名跟随系统/环境代理且 502/503/代理失败时自动回退直连)
    # / direct(始终直连,忽略系统代理与 HTTP_PROXY) / system(始终跟随系统/环境代理)
    llm_proxy_mode: str = "auto"
    # 单次 LLM 请求超时(秒,范围 10~120;推理模型如 MiniMax-M2.7 建议 45~60s,超时不重试)
    llm_timeout_seconds: float = 45.0

    # PPT 导入专用视觉模型(可选;base_url/api_key 留空时自动复用主 LLM 配置)
    vision_base_url: str = ""
    vision_api_key: str = ""
    vision_model: str = ""

    # 管理后台单账号(server/.env 可覆盖)
    admin_username: str = "admin"
    admin_password: str = "admin123"
    # 口令哈希(pbkdf2_sha256$迭代$盐$摘要,python scripts/hash_password.py 生成);
    # 配置后优先于 admin_password 生效,明文口令可从 .env 移除
    admin_password_hash: str = ""

    # 跨域白名单(逗号分隔);仅前端开发源默认放行,生产按部署域配置
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"


settings = Settings()
