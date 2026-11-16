"""运行时 LLM 配置的契约测试(掩码/热生效/持久化/启动校验)。"""

import json

import pytest

from app import runtime_config
from app.config import settings


@pytest.fixture
def isolated_config(tmp_path, monkeypatch):
    """LLM 运行时配置文件指向临时目录;并保护 settings 单例免被持久污染。"""
    monkeypatch.setenv("INNOVATION_LLM_CONFIG_FILE", str(tmp_path / "llm.json"))
    for field in ("mock_ai", "llm_base_url", "llm_api_key", "llm_model"):
        monkeypatch.setattr(settings, field, getattr(settings, field))
    return tmp_path / "llm.json"


REAL_PAYLOAD = {
    "mock_ai": False,
    "llm_base_url": "https://api.example.com/v1",
    "llm_api_key": "sk-1234567890",
    "llm_model": "gpt-4o-mini",
}


async def test_get_masks_key(client, isolated_config, admin_headers):
    await client.post("/api/admin/llm-config", json=REAL_PAYLOAD,
                      headers=admin_headers)
    body = (await client.get("/api/admin/llm-config", headers=admin_headers)).json()
    assert body["llm_api_key"] == "••••7890"
    assert body["llm_api_key_set"] is True
    assert body["mock_ai"] is False


async def test_save_updates_settings_and_persists(client, isolated_config, admin_headers):
    resp = await client.post("/api/admin/llm-config", json=REAL_PAYLOAD,
                             headers=admin_headers)
    assert resp.status_code == 200
    assert settings.mock_ai is False  # 热生效,无需重启
    data = json.loads(isolated_config.read_text(encoding="utf-8"))
    assert data["llm_api_key"] == "sk-1234567890"


async def test_save_invalid_rejected_400(client, isolated_config, admin_headers):
    resp = await client.post("/api/admin/llm-config", json={
        "mock_ai": False, "llm_base_url": "", "llm_api_key": "", "llm_model": "",
    }, headers=admin_headers)
    assert resp.status_code == 400


async def test_save_empty_key_keeps_existing(client, isolated_config, admin_headers):
    await client.post("/api/admin/llm-config", json=REAL_PAYLOAD, headers=admin_headers)
    resp = await client.post("/api/admin/llm-config", json={
        "mock_ai": False, "llm_base_url": "https://api.example.com/v1",
        "llm_api_key": "", "llm_model": "gpt-4o-mini",
    }, headers=admin_headers)
    assert resp.status_code == 200
    assert resp.json()["llm_api_key"] == "••••7890"


def test_validate_effective_llm(isolated_config, monkeypatch):
    # MOCK 模式(默认)放行
    runtime_config.validate_effective_llm()
    # 真实模式无 key → 启动报错
    monkeypatch.setattr(settings, "mock_ai", False)
    with pytest.raises(RuntimeError):
        runtime_config.validate_effective_llm()
    # 写入带 key 的运行时配置 → 通过
    isolated_config.write_text(json.dumps({
        "mock_ai": False, "llm_base_url": "https://api.example.com/v1",
        "llm_api_key": "sk-x", "llm_model": "m",
    }, ensure_ascii=False), encoding="utf-8")
    runtime_config.validate_effective_llm()


def test_startup_applies_runtime_file(isolated_config, monkeypatch):
    """重启后运行时配置必须应用回 settings 单例(否则 UI 显示真实调用而请求仍走 MOCK)。"""
    isolated_config.write_text(json.dumps({
        "mock_ai": False, "llm_base_url": "https://api.example.com/v1",
        "llm_api_key": "sk-restart", "llm_model": "m",
    }, ensure_ascii=False), encoding="utf-8")
    # 模拟重启:单例回到 env 默认(MOCK、无 key)
    monkeypatch.setattr(settings, "mock_ai", True)
    monkeypatch.setattr(settings, "llm_api_key", "")
    runtime_config.apply_runtime_on_startup()
    assert settings.mock_ai is False
    assert settings.llm_api_key == "sk-restart"


@pytest.mark.parametrize("bad_url", [
    "http://api.example.com/v1",          # 非 https
    "http://127.0.0.1:8000/v1",           # 环回地址
    "https://localhost/v1",               # 本机主机名
    "https://192.168.1.1/v1",             # 私网地址
    "https://169.254.169.254/v1",         # 云元数据地址
])
async def test_save_rejects_unsafe_base_url(client, isolated_config, admin_headers, bad_url):
    resp = await client.post(
        "/api/admin/llm-config", json={**REAL_PAYLOAD, "llm_base_url": bad_url},
        headers=admin_headers,
    )
    assert resp.status_code == 400
    assert not isolated_config.exists()  # 拒绝时不得写盘


async def test_save_accepts_public_https_url(client, isolated_config, admin_headers):
    resp = await client.post("/api/admin/llm-config", json=REAL_PAYLOAD, headers=admin_headers)
    assert resp.status_code == 200
