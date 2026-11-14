from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    mock_ai: bool = True


settings = Settings()
