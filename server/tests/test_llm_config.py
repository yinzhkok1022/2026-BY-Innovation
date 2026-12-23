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
        "llm_allow_private_network", "llm_allowed_hosts", "llm_verify_ssl",
        "llm_proxy_mode", "llm_timeout_seconds",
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
    "ftp://api.example.com/v1",                 # 非 http/https
    "http://127.0.0.1:8000/v1",                 # 默认拒绝环回地址
    "https://localhost/v1",                     # 默认拒绝本机主机名
    "https://169.254.169.254/v1",               # 云元数据地址
    "http://[::ffff:169.254.169.254]/v1",       # IPv4-mapped IPv6 云元数据
    "http://[fe80::1]:8000/v1",                 # IPv6 链路本地地址
    "http://[fd00:ec2::254]/v1",                # AWS IPv6 IMDS
    "http://metadata.google.internal/v1",       # GCP 云元数据主机名
    "http://0.0.0.0:8000/v1",                   # 未指定地址
    "http://10.1.2.3:notaport/v1",              # 非法端口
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
    "http://10.10.20.30:8000/v1",               # RFC 1918 10/8 内网固定 IP
    "http://172.16.8.9:8080/v1",                # RFC 1918 172.16/12 内网固定 IP
    "https://192.168.1.100:8443/v1",            # RFC 1918 192.168/16 内网固定 IP
    "http://100.64.10.20:8000/v1",              # RFC 6598 CGNAT 企业内网 IP
    "http://[fd00::10]:8000/v1",                # IPv6 ULA 内网地址
    "http://llm.corp.internal:8000/v1",         # 公司内网域名
    "  http://10.10.20.30:8000/v1  ",           # 前后空白自动裁剪
])
async def test_save_accepts_public_and_intranet_urls(client, isolated_config, admin_headers, ok_url):
    resp = await client.post(
        "/api/admin/llm-config", json={**REAL_PAYLOAD, "llm_base_url": ok_url},
        headers=admin_headers,
    )
    assert resp.status_code == 200
    assert resp.json()["llm_base_url"] == ok_url.strip()


async def test_private_network_can_be_disabled_via_setting(
    client, isolated_config, admin_headers, monkeypatch
):
    """公有云部署可把 LLM_ALLOW_PRIVATE_NETWORK 设为 false,关闭私网放行。"""
    monkeypatch.setattr(settings, "llm_allow_private_network", False)
    for blocked in ("http://10.10.20.30:8000/v1", "https://192.168.1.1/v1", "http://llm.corp.internal/v1"):
        resp = await client.post(
            "/api/admin/llm-config", json={**REAL_PAYLOAD, "llm_base_url": blocked},
            headers=admin_headers,
        )
        assert resp.status_code == 400
        assert not isolated_config.exists()


async def test_allowed_hosts_whitelist_and_loopback_opt_in(
    client, isolated_config, admin_headers, monkeypatch
):
    """配置 LLM_ALLOWED_HOSTS 后仅放行白名单内 IP/CIDR/域名(含显式放行的同机环回),仍拦截云元数据。"""
    monkeypatch.setattr(
        settings,
        "llm_allowed_hosts",
        "10.10.20.30, 192.168.8.0/24, 127.0.0.1, localhost, *.llm.corp, 169.254.169.254",
    )
    for ok in (
        "http://10.10.20.30:8000/v1",
        "http://192.168.8.55:11434/v1",
        "http://127.0.0.1:11434/v1",
        "http://localhost:8000/v1",
        "https://qwen.llm.corp/v1",
    ):
        resp = await client.post(
            "/api/admin/llm-config", json={**REAL_PAYLOAD, "llm_base_url": ok},
            headers=admin_headers,
        )
        assert resp.status_code == 200, ok

    # 白名单外地址以及云元数据(即使误填进白名单)一律拒绝
    for bad in (
        "https://api.example.com/v1",
        "http://10.10.20.31:8000/v1",
        "http://169.254.169.254/v1",
        "http://metadata.google.internal/v1",
    ):
        resp = await client.post(
            "/api/admin/llm-config", json={**REAL_PAYLOAD, "llm_base_url": bad},
            headers=admin_headers,
        )
        assert resp.status_code == 400, bad


async def test_llm_verify_ssl_save_and_probe_override(
    client, isolated_config, admin_headers, monkeypatch
):
    """内网自签名 HTTPS 可关闭证书校验,保存后持久化并在测试连接时支持未保存前预览。"""
    captured = {}

    async def fake_probe(base_url, api_key, model, **kwargs):
        captured.update(base_url=base_url, api_key=api_key, model=model, kwargs=kwargs)
        return {"ok": True, "latency_ms": 42, "reply": "OK"}

    monkeypatch.setattr("app.llm.probe_connection", fake_probe)
    # 保存前先在表单里关闭证书校验并测试
    probe_resp = await client.post("/api/admin/llm-config/test", json={
        "llm_base_url": "https://10.10.20.30:8443/v1",
        "llm_api_key": "EMPTY",
        "llm_model": "qwen2.5-72b",
        "llm_verify_ssl": False,
    }, headers=admin_headers)
    assert probe_resp.status_code == 200
    assert captured["kwargs"] == {"verify_ssl": False}

    # 保存关闭证书校验并校验持久化与热生效
    save_resp = await client.post("/api/admin/llm-config", json={
        "mock_ai": False,
        "llm_base_url": "https://10.10.20.30:8443/v1",
        "llm_api_key": "EMPTY",
        "llm_model": "qwen2.5-72b",
        "llm_verify_ssl": False,
    }, headers=admin_headers)
    assert save_resp.status_code == 200
    assert save_resp.json()["llm_verify_ssl"] is False
    assert settings.llm_verify_ssl is False
    saved = json.loads(isolated_config.read_text(encoding="utf-8"))
    assert saved["llm_verify_ssl"] is False


async def test_direct_ip_and_domain_proxy_routing(monkeypatch):
    """auto 模式下固定 IP(含私网与公网段固定 IP)及内网域名自动直连,公网域名跟随系统/环境代理;direct/system 可显式覆盖。"""
    from app import llm

    monkeypatch.setenv("HTTP_PROXY", "http://corp-proxy.example.com:8080")
    monkeypatch.setattr(settings, "llm_proxy_mode", "auto")
    await llm.aclose_client()
    try:
        private_ip_client = llm._select_client("http://10.10.20.30:8000/v1/chat/completions")
        fixed_public_ip_client = llm._select_client("http://118.145.229.115:8091/v1/chat/completions")
        internal_domain_client = llm._select_client("http://llm.corp.internal:8000/v1/chat/completions")
        public_domain_client = llm._select_client("https://api.example.com/v1/chat/completions")

        assert private_ip_client._trust_env is False
        assert fixed_public_ip_client._trust_env is False
        assert internal_domain_client._trust_env is False
        assert public_domain_client._trust_env is True

        # 显式覆盖
        assert llm._select_client("https://api.example.com/v1/chat/completions", proxy_mode="direct")._trust_env is False
        assert llm._select_client("http://118.145.229.115:8091/v1/chat/completions", proxy_mode="system")._trust_env is True
    finally:
        await llm.aclose_client()


async def test_auto_proxy_mode_falls_back_to_direct_on_503(monkeypatch):
    """auto 模式下公网/内网域名经系统代理返回 503 时,自动回退直连(trust_env=False)并成功返回。"""
    import httpx
    from app import llm

    req = httpx.Request("POST", "https://llm.company.com/v1/chat/completions")
    calls = []

    class FakeProxyClient:
        _trust_env = True

        async def post(self, url, **kwargs):
            calls.append("proxy")
            return httpx.Response(503, request=req)

    class FakeDirectClient:
        _trust_env = False

        async def post(self, url, **kwargs):
            calls.append("direct")
            return httpx.Response(200, request=req, json={
                "choices": [{"message": {"content": "OK"}}],
            })

    def fake_select(url, *, verify_ssl=None, proxy_mode=None, force_trust_env=None):
        if force_trust_env is False:
            return FakeDirectClient()
        return FakeProxyClient()

    monkeypatch.setattr(settings, "llm_proxy_mode", "auto")
    monkeypatch.setattr(llm, "_has_active_proxy", lambda: True)
    monkeypatch.setattr(llm, "_select_client", fake_select)
    out = await llm.probe_connection("https://llm.company.com/v1", "sk-x", "m")
    assert out["ok"] is True
    assert out["reply"] == "OK"
    assert calls == ["proxy", "direct"]


async def test_llm_proxy_mode_save_and_probe_override(
    client, isolated_config, admin_headers, monkeypatch
):
    """代理策略支持保存持久化与测试连接前表单预览。"""
    captured = {}

    async def fake_probe(base_url, api_key, model, **kwargs):
        captured.update(base_url=base_url, kwargs=kwargs)
        return {"ok": True, "latency_ms": 30, "reply": "OK"}

    monkeypatch.setattr("app.llm.probe_connection", fake_probe)
    probe_resp = await client.post("/api/admin/llm-config/test", json={
        "llm_base_url": "http://118.145.229.115:8091/v1",
        "llm_api_key": "sk-test",
        "llm_model": "glm-5.3-flash",
        "llm_proxy_mode": "direct",
    }, headers=admin_headers)
    assert probe_resp.status_code == 200
    assert captured["kwargs"] == {"proxy_mode": "direct"}

    save_resp = await client.post("/api/admin/llm-config", json={
        "mock_ai": False,
        "llm_base_url": "http://118.145.229.115:8091/v1",
        "llm_api_key": "sk-test",
        "llm_model": "glm-5.3-flash",
        "llm_proxy_mode": "direct",
    }, headers=admin_headers)
    assert save_resp.status_code == 200
    assert save_resp.json()["llm_proxy_mode"] == "direct"
    assert settings.llm_proxy_mode == "direct"
    assert json.loads(isolated_config.read_text(encoding="utf-8"))["llm_proxy_mode"] == "direct"


async def test_probe_ssl_error_and_completions_url_normalization(monkeypatch):
    """自签名证书失败给出明确提示;用户粘贴完整 /chat/completions 地址时不重复拼接。"""
    import ssl
    import httpx
    from app import llm

    seen_urls = []

    class FakeSSLClient:
        async def post(self, url, **kwargs):
            seen_urls.append(url)
            raise httpx.ConnectError("handshake failed") from ssl.SSLCertVerificationError("self-signed")

    monkeypatch.setattr("app.llm._get_client", lambda: FakeSSLClient())
    out = await llm.probe_connection("https://10.10.20.30:8443/v1/chat/completions", "EMPTY", "qwen")
    assert seen_urls == ["https://10.10.20.30:8443/v1/chat/completions"]
    assert out["ok"] is False
    assert "证书" in out["detail"]


async def test_complete_json_text_retries_without_json_mode_on_400(monkeypatch):
    """部分自部署纯文本模型不支持 response_format=json_object(返回 400),自动退回普通模式解析 JSON。"""
    import httpx
    from app import llm

    llm.clear_capability_cache()
    monkeypatch.setattr(settings, "mock_ai", False)
    monkeypatch.setattr(settings, "llm_base_url", "http://10.10.20.30:8000/v1")
    monkeypatch.setattr(settings, "llm_api_key", "EMPTY")
    monkeypatch.setattr(settings, "llm_model", "qwen2.5-72b")
    req = httpx.Request("POST", "http://10.10.20.30:8000/v1/chat/completions")
    payloads = []

    class FakeClient:
        async def post(self, url, **kwargs):
            payloads.append(kwargs["json"])
            if "response_format" in kwargs["json"]:
                return httpx.Response(400, request=req, json={"error": {"message": "unsupported response_format"}})
            return httpx.Response(200, request=req, json={
                "choices": [{"message": {"content": '{"tech_ids": ["T001"], "reasons": {}}'}}],
            })

    monkeypatch.setattr(llm, "_get_client", lambda: FakeClient())
    out = await llm.complete_json("sys", "user query", {})
    assert out == {"tech_ids": ["T001"], "reasons": {}}
    assert len(payloads) == 2
    assert "response_format" in payloads[0]
    assert "response_format" not in payloads[1]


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


async def test_llm_timeout_seconds_persistence_and_validation(client, isolated_config, admin_headers, monkeypatch):
    """单次请求超时支持热保存、持久化、重启恢复、部分更新保留与 [10, 120] 校验。"""
    # 默认值为 45.0
    initial = (await client.get("/api/admin/llm-config", headers=admin_headers)).json()
    assert initial["llm_timeout_seconds"] == 45.0

    # 保存 60 秒并持久化
    resp = await client.post("/api/admin/llm-config", json={
        **REAL_PAYLOAD,
        "llm_timeout_seconds": 60,
    }, headers=admin_headers)
    assert resp.status_code == 200
    assert resp.json()["llm_timeout_seconds"] == 60.0
    assert settings.llm_timeout_seconds == 60.0
    saved = json.loads(isolated_config.read_text(encoding="utf-8"))
    assert saved["llm_timeout_seconds"] == 60.0

    # 未传 llm_timeout_seconds 的部分更新应保留已保存的 60.0
    resp2 = await client.post("/api/admin/llm-config", json={"mock_ai": True}, headers=admin_headers)
    assert resp2.status_code == 200
    assert resp2.json()["llm_timeout_seconds"] == 60.0
    assert settings.llm_timeout_seconds == 60.0

    # 模拟重启后恢复
    monkeypatch.setattr(settings, "llm_timeout_seconds", 45.0)
    runtime_config.apply_runtime_on_startup()
    assert settings.llm_timeout_seconds == 60.0

    # API 越界校验 (Pydantic 422)
    for bad in (5, 9.9, 120.1, 300):
        r_bad = await client.post(
            "/api/admin/llm-config",
            json={"llm_timeout_seconds": bad},
            headers=admin_headers,
        )
        assert r_bad.status_code == 422, bad

    # runtime_config.save_runtime 直接校验边界与非数值/bool/NaN
    for bad in (9.5, 121, True, False, "abc", float("nan"), float("inf")):
        with pytest.raises(ValueError):
            runtime_config.save_runtime({"llm_timeout_seconds": bad})

    # 磁盘损坏值被 load_runtime 忽略,不影响启动
    isolated_config.write_text(json.dumps({"llm_timeout_seconds": 999}), encoding="utf-8")
    assert "llm_timeout_seconds" not in runtime_config.load_runtime()


async def test_probe_uses_form_timeout_override(
    client, isolated_config, admin_headers, monkeypatch
):
    """未保存前在表单调整超时,测试连接(主模型 & 视觉模型)应将超时透传给 probe_connection。"""
    captured_calls = []

    async def fake_probe(base_url, api_key, model, **kwargs):
        captured_calls.append({"base_url": base_url, "model": model, "kwargs": kwargs})
        return {"ok": True, "latency_ms": 50, "reply": "OK"}

    monkeypatch.setattr("app.llm.probe_connection", fake_probe)
    resp = await client.post("/api/admin/llm-config/test", json={
        "target": "llm",
        "llm_base_url": "https://api.example.com/v1",
        "llm_api_key": "sk-test",
        "llm_model": "MiniMax-M2.7",
        "llm_timeout_seconds": 120,
    }, headers=admin_headers)
    assert resp.status_code == 200
    assert captured_calls[-1]["kwargs"] == {"timeout": 120.0}

    resp_v = await client.post("/api/admin/llm-config/test", json={
        "target": "vision",
        "llm_base_url": "https://api.example.com/v1",
        "llm_api_key": "sk-test",
        "vision_model": "qwen-vl-max",
        "llm_timeout_seconds": 90,
    }, headers=admin_headers)
    assert resp_v.status_code == 200
    assert captured_calls[-1]["kwargs"] == {"with_image": True, "timeout": 90.0}

    # 越界值被 Pydantic 拒绝(422)
    resp_bad = await client.post("/api/admin/llm-config/test", json={
        "llm_base_url": "https://api.example.com/v1",
        "llm_api_key": "sk-test",
        "llm_model": "m",
        "llm_timeout_seconds": 300,
    }, headers=admin_headers)
    assert resp_bad.status_code == 422


async def test_probe_uses_saved_timeout_and_reports_effective_seconds(
    client, isolated_config, admin_headers, monkeypatch
):
    """保存 120s 后,probe_connection 默认按 120s 发请求且超时提示准确反映 120s。"""
    import httpx
    from app import llm

    save_resp = await client.post("/api/admin/llm-config", json={
        **REAL_PAYLOAD,
        "llm_timeout_seconds": 120,
    }, headers=admin_headers)
    assert save_resp.status_code == 200
    assert settings.llm_timeout_seconds == 120.0

    seen_timeouts: list[float] = []

    class TimeoutClient:
        async def post(self, url, **kwargs):
            seen_timeouts.append(kwargs.get("timeout"))
            raise httpx.ReadTimeout("slow reasoning")

    monkeypatch.setattr(llm, "_get_client", lambda: TimeoutClient())
    probe_resp = await client.post("/api/admin/llm-config/test", json={
        "llm_base_url": "https://api.example.com/v1",
        "llm_api_key": "",
        "llm_model": "gpt-4o-mini",
        "llm_timeout_seconds": 120,
    }, headers=admin_headers)
    assert probe_resp.status_code == 200
    body = probe_resp.json()
    assert body["ok"] is False
    assert "120s" in body["detail"]
    assert seen_timeouts and 119.0 <= seen_timeouts[0] <= 120.0



