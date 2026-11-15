from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    mock_ai: bool = True
    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_model: str = ""

    # 管理后台单账号(server/.env 可覆盖)
    admin_username: str = "admin"
    admin_password: str = "admin123"

    def validate_llm_ready(self) -> None:
        """真实 LLM 模式必须有 API Key,否则启动时明确报错。"""
        if not self.mock_ai and not self.llm_api_key:
            raise RuntimeError("LLM_API_KEY 未配置")


settings = Settings()
