import pytest
from app.config import Settings
from app.llm import complete_json

async def test_mock_returns_verbatim(monkeypatch):
    monkeypatch.setattr("app.llm.settings", Settings(mock_ai=True))
    assert await complete_json("s", "u", {"k": 1}) == {"k": 1}

def test_real_mode_requires_key():
    with pytest.raises(RuntimeError, match="LLM_API_KEY"):
        Settings(mock_ai=False, llm_api_key="").validate_llm_ready()
