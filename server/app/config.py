from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # 从 server/.env 读取默认值(uvicorn 以 server/ 为工作目录启动)
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    mock_ai: bool = True
    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_model: str = ""

    # 管理后台单账号(server/.env 可覆盖)
    admin_username: str = "admin"
    admin_password: str = "admin123"


settings = Settings()
