"""运行时 LLM 配置的契约测试(掩码/热生效/持久化/启动校验)。"""

import json

import pytest

from app import runtime_config
from app.config import settings


@pytest.fixture
def isolated_config(tmp_path, monkeypatch):
    """LLM 运行时配置文件指向临时目录;并保护 settings 单例免被持久污染。"""
    monkeypatch.setenv("INNOVATION_LLM_CONFIG_FILE", str(tmp_path / "llm.json"))
    for field in (
        "mock_ai", "llm_base_url", "llm_api_key", "llm_model",
        "vision_base_url", "vision_api_key", "vision_model",
    ):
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
    "ftp://api.example.com/v1",           # 非 http/https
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


@pytest.mark.parametrize("ok_url", [
    "https://api.example.com/v1",
    "http://api.example.com/v1",
])
async def test_save_accepts_public_http_and_https_url(client, isolated_config, admin_headers, ok_url):
    resp = await client.post(
        "/api/admin/llm-config", json={**REAL_PAYLOAD, "llm_base_url": ok_url},
        headers=admin_headers,
    )
    assert resp.status_code == 200


async def test_short_key_fully_masked(client, isolated_config, admin_headers):
    """短 key 不得经 GET 回显任何明文片段(长度 ≤4 时旧实现会整段吐出)。"""
    await client.post("/api/admin/llm-config", json={
        **REAL_PAYLOAD, "llm_api_key": "sk12",
    }, headers=admin_headers)
    body = (await client.get("/api/admin/llm-config", headers=admin_headers)).json()
    assert body["llm_api_key"] == "••••"
    assert "sk12" not in body["llm_api_key"]


async def test_partial_post_keeps_other_fields(client, isolated_config, admin_headers):
    """只改一个开关的 POST 不得把 base_url/model/key 覆盖回空(部分字段语义)。"""
    await client.post("/api/admin/llm-config", json=REAL_PAYLOAD, headers=admin_headers)
    resp = await client.post("/api/admin/llm-config", json={"mock_ai": True},
                             headers=admin_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["mock_ai"] is True
    assert body["llm_base_url"] == "https://api.example.com/v1"
    assert body["llm_model"] == "gpt-4o-mini"
    assert body["llm_api_key_set"] is True
    data = json.loads(isolated_config.read_text(encoding="utf-8"))
    assert data["llm_api_key"] == "sk-1234567890"


async def test_clear_api_key_revokes_existing(client, isolated_config, admin_headers):
    """密钥误配/泄露后必须能通过 API 显式吊销(切回 MOCK 后允许清空)。"""
    await client.post("/api/admin/llm-config", json=REAL_PAYLOAD, headers=admin_headers)
    resp = await client.post("/api/admin/llm-config", json={
        "mock_ai": True, "clear_api_key": True,
    }, headers=admin_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["llm_api_key"] == ""
    assert body["llm_api_key_set"] is False
    assert settings.llm_api_key == ""
    data = json.loads(isolated_config.read_text(encoding="utf-8"))
    assert data["llm_api_key"] == ""


async def test_llm_probe_success_and_uses_saved_key(client, isolated_config, admin_headers, monkeypatch):
    """测试连接支持直接测表单值,且 API Key 留空时自动沿用已保存密钥,不改写当前配置。"""
    await client.post("/api/admin/llm-config", json={**REAL_PAYLOAD, "mock_ai": True}, headers=admin_headers)
    captured = {}

    async def fake_probe(base_url, api_key, model):
        captured.update(base_url=base_url, api_key=api_key, model=model)
        return {"ok": True, "latency_ms": 123, "reply": "OK"}

    monkeypatch.setattr("app.llm.probe_connection", fake_probe)
    resp = await client.post(
        "/api/admin/llm-config/test",
        json={"llm_base_url": "http://api.example.com/v1", "llm_api_key": "", "llm_model": "gpt-4o-mini"},
        headers=admin_headers,
    )
    assert resp.status_code == 200
    assert resp.json() == {"ok": True, "latency_ms": 123, "reply": "OK"}
    assert captured == {
        "base_url": "http://api.example.com/v1",
        "api_key": "sk-1234567890",
        "model": "gpt-4o-mini",
    }
    # 测试连接不得覆盖已保存的配置
    assert settings.llm_base_url == "https://api.example.com/v1"


async def test_llm_probe_validates_fields_and_url(client, isolated_config, admin_headers):
    missing = await client.post(
        "/api/admin/llm-config/test",
        json={"llm_base_url": "", "llm_api_key": "", "llm_model": ""},
        headers=admin_headers,
    )
    assert missing.status_code == 400
    unsafe = await client.post(
        "/api/admin/llm-config/test",
        json={"llm_base_url": "http://127.0.0.1:8000/v1", "llm_api_key": "sk-test", "llm_model": "m"},
        headers=admin_headers,
    )
    assert unsafe.status_code == 400


async def test_llm_probe_handles_http_errors_and_timeout(monkeypatch):
    import httpx
    from app.llm import probe_connection

    req = httpx.Request("POST", "https://api.example.com/v1/chat/completions")
    resp_401 = httpx.Response(401, request=req, json={"error": {"message": "Invalid API key"}})

    class FakeClient:
        def __init__(self, result):
            self._result = result

        async def post(self, *args, **kwargs):
            if isinstance(self._result, Exception):
                raise self._result
            return self._result

    monkeypatch.setattr("app.llm._get_client", lambda: FakeClient(resp_401))
    out = await probe_connection("https://api.example.com/v1", "sk-bad", "m")
    assert out["ok"] is False
    assert "401" in out["detail"]
    assert "Invalid API key" in out["detail"]

    monkeypatch.setattr("app.llm._get_client", lambda: FakeClient(httpx.ReadTimeout("timeout")))
    out2 = await probe_connection("https://api.example.com/v1", "sk-bad", "m")
    assert out2["ok"] is False
    assert "超时" in out2["detail"]


async def test_llm_probe_supports_reasoning_model_and_larger_max_tokens(monkeypatch):
    """推理模型(如 glm-5.3-flash)会输出 reasoning_content,探测预算需足够且兼容无 content 截断。"""
    import httpx
    from app.llm import probe_connection

    req = httpx.Request("POST", "https://api.example.com/v1/chat/completions")
    captured_payloads = []

    class FakeClient:
        def __init__(self, response):
            self._response = response

        async def post(self, url, **kwargs):
            captured_payloads.append(kwargs.get("json"))
            return self._response

    # 1. 推理模型正常返回 content + reasoning_content
    resp_ok = httpx.Response(200, request=req, json={
        "choices": [{
            "message": {
                "role": "assistant",
                "content": "OK",
                "reasoning_content": "User wants OK",
            },
        }],
    })
    monkeypatch.setattr("app.llm._get_client", lambda: FakeClient(resp_ok))
    out = await probe_connection("https://api.example.com/v1", "sk-ok", "glm-5.3-flash")
    assert out["ok"] is True
    assert out["reply"] == "OK"
    assert captured_payloads[0]["max_tokens"] >= 256

    # 2. 即使推理模型因 max_tokens 仅返回 reasoning_content 未返回 content,也不误判协议不兼容
    resp_reasoning_only = httpx.Response(200, request=req, json={
        "choices": [{
            "message": {
                "role": "assistant",
                "reasoning_content": "Thinking about OK...",
            },
            "finish_reason": "length",
        }],
    })
    monkeypatch.setattr("app.llm._get_client", lambda: FakeClient(resp_reasoning_only))
    out2 = await probe_connection("https://api.example.com/v1", "sk-ok", "glm-5.3-flash")
    assert out2["ok"] is True
    assert "推理模型已连通" in out2["reply"]


async def test_vision_config_save_reuse_and_clear(client, isolated_config, admin_headers):
    """独立视觉模型配置支持掩码、复用主模型地址/Key 与单独清除视觉密钥。"""
    resp = await client.post("/api/admin/llm-config", json={
        **REAL_PAYLOAD,
        "vision_model": "qwen-vl-max",
        "vision_base_url": "",
        "vision_api_key": "",
    }, headers=admin_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["vision_model"] == "qwen-vl-max"
    assert body["vision_api_key_set"] is False
    # 留空 vision_base_url / vision_api_key 时自动复用主模型配置
    eff_v = runtime_config.effective_vision_connection()
    assert eff_v == {
        "base_url": "https://api.example.com/v1",
        "api_key": "sk-1234567890",
        "model": "qwen-vl-max",
    }

    # 覆盖为独立视觉网关与独立密钥
    resp2 = await client.post("/api/admin/llm-config", json={
        "vision_base_url": "https://vision.example.com/v1",
        "vision_api_key": "sk-vision-9988",
        "vision_model": "glm-4v-flash",
    }, headers=admin_headers)
    assert resp2.status_code == 200
    body2 = resp2.json()
    assert body2["vision_api_key"] == "••••9988"
    assert body2["vision_api_key_set"] is True
    assert runtime_config.effective_vision_connection() == {
        "base_url": "https://vision.example.com/v1",
        "api_key": "sk-vision-9988",
        "model": "glm-4v-flash",
    }

    # 仅清除视觉密钥不影响主模型密钥
    resp3 = await client.post("/api/admin/llm-config", json={
        "clear_vision_api_key": True,
    }, headers=admin_headers)
    assert resp3.status_code == 200
    assert resp3.json()["vision_api_key_set"] is False
    assert resp3.json()["llm_api_key_set"] is True
    assert settings.vision_api_key == ""
    assert settings.llm_api_key == "sk-1234567890"


async def test_vision_base_url_rejects_unsafe_ssrf(client, isolated_config, admin_headers):
    resp = await client.post("/api/admin/llm-config", json={
        "mock_ai": True,
        "vision_base_url": "http://127.0.0.1:8080/v1",
        "vision_model": "qwen-vl-max",
    }, headers=admin_headers)
    assert resp.status_code == 400
    assert not isolated_config.exists()


async def test_vision_probe_reuses_main_credentials_and_sends_image(
    client, isolated_config, admin_headers, monkeypatch
):
    await client.post("/api/admin/llm-config", json={**REAL_PAYLOAD, "mock_ai": True}, headers=admin_headers)
    captured = {}

    async def fake_probe(base_url, api_key, model, *, with_image=False):
        captured.update(base_url=base_url, api_key=api_key, model=model, with_image=with_image)
        return {"ok": True, "latency_ms": 88, "reply": "OK"}

    monkeypatch.setattr("app.llm.probe_connection", fake_probe)
    resp = await client.post("/api/admin/llm-config/test", json={
        "target": "vision",
        "vision_model": "qwen-vl-max",
    }, headers=admin_headers)
    assert resp.status_code == 200
    assert captured == {
        "base_url": "https://api.example.com/v1",
        "api_key": "sk-1234567890",
        "model": "qwen-vl-max",
        "with_image": True,
    }


async def test_probe_connection_with_image_sends_multimodal_payload(monkeypatch):
    import httpx
    from app.llm import probe_connection

    req = httpx.Request("POST", "https://vision.example.com/v1/chat/completions")
    sent_payloads = []

    class FakeClient:
        async def post(self, url, **kwargs):
            sent_payloads.append(kwargs["json"])
            return httpx.Response(200, request=req, json={
                "choices": [{"message": {"role": "assistant", "content": "OK"}}],
            })

    monkeypatch.setattr("app.llm._get_client", lambda: FakeClient())
    out = await probe_connection("https://vision.example.com/v1", "sk-v", "qwen-vl-max", with_image=True)
    assert out["ok"] is True
    content = sent_payloads[0]["messages"][0]["content"]
    assert isinstance(content, list)
    assert any(b.get("type") == "image_url" and b["image_url"]["url"].startswith("data:image/png;base64,") for b in content)


