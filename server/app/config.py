from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # 从 server/.env 读取默认值(uvicorn 以 server/ 为工作目录启动)
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    mock_ai: bool = True
    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_model: str = ""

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
