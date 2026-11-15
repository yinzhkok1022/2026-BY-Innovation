import pytest
from app.config import Settings, settings
from app.llm import complete_json
from app.runtime_config import validate_effective_llm

async def test_mock_returns_verbatim(monkeypatch):
    monkeypatch.setattr("app.llm.settings", Settings(mock_ai=True))
    assert await complete_json("s", "u", {"k": 1}) == {"k": 1}

def test_real_mode_requires_key(tmp_path, monkeypatch):
    """启动红线:真实 LLM 模式无 key 必须显式报错(runtime_config 为权威入口)。"""
    monkeypatch.setenv("INNOVATION_LLM_CONFIG_FILE", str(tmp_path / "llm.json"))
    monkeypatch.setattr(settings, "mock_ai", False)
    with pytest.raises(RuntimeError, match="LLM_API_KEY"):
        validate_effective_llm()
