import asyncio
import time

import httpx
import pytest

from app import llm
from app.config import Settings, settings
from app.llm import LLMTimeoutError, complete_json, timeout_budget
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


async def test_timeout_budget_clamps_retry_and_raises_llm_timeout(monkeypatch):
    """预算内允许在首次超时后重试一次,但总耗时与第二次超时均受总预算严格钳位。"""
    monkeypatch.setattr(llm, "settings", Settings(mock_ai=False, llm_base_url="https://api.example.com/v1", llm_api_key="sk-x", llm_model="m"))
    monkeypatch.setattr(llm, "_RETRY_BACKOFF_SECONDS", 0.01)
    monkeypatch.setattr(llm, "_MIN_CALL_TIMEOUT_SECONDS", 0.02)

    seen_timeouts: list[float] = []

    class HangingClient:
        async def post(self, url, **kwargs):
            seen_timeouts.append(kwargs.get("timeout"))
            await asyncio.sleep(0.5)
            raise AssertionError("should have timed out")

    monkeypatch.setattr(llm, "_get_client", lambda: HangingClient())

    start = time.monotonic()
    with pytest.raises(LLMTimeoutError):
        with timeout_budget(0.14, attempt_seconds=0.06):
            await complete_json("sys", "user", {})
    elapsed = time.monotonic() - start

    assert elapsed < 0.35
    assert len(seen_timeouts) == 2
    assert seen_timeouts[0] <= 0.061
    # 第二次重试只能拿剩余预算(约 0.07s),若无钳位则仍会再等满 0.06s 以上甚至 30s
    assert seen_timeouts[1] < 0.14


async def test_complete_json_does_not_fallback_after_timeout(monkeypatch):
    """即使是多模态请求,遇到 LLMTimeoutError 也不得再退回普通模式重复等待。"""
    monkeypatch.setattr(llm, "settings", Settings(mock_ai=False, llm_base_url="https://api.example.com/v1", llm_api_key="sk-x", llm_model="m"))
    monkeypatch.setattr(llm, "_RETRY_BACKOFF_SECONDS", 0.01)
    monkeypatch.setattr(llm, "_MIN_CALL_TIMEOUT_SECONDS", 0.02)

    calls = 0

    class HangingClient:
        async def post(self, url, **kwargs):
            nonlocal calls
            calls += 1
            await asyncio.sleep(0.5)
            raise AssertionError("should have timed out")

    monkeypatch.setattr(llm, "_get_client", lambda: HangingClient())

    with pytest.raises(LLMTimeoutError):
        with timeout_budget(0.08, attempt_seconds=0.06):
            await complete_json(
                "sys",
                [{"type": "text", "text": "hi"}, {"type": "image_url", "image_url": {"url": "data:image/png;base64,AA=="}}],
                {},
            )
    # 预算 0.08s,首次 0.06s 超时后剩余 <= backoff+min_call,直接终止且不触发第二次非 json_object 重试
    assert calls == 1


async def test_proxy_fallback_skips_or_clamps_within_budget(monkeypatch):
    """auto 代理模式下若代理消耗接近预算上限,直连回退不得突破总预算。"""
    monkeypatch.setattr(llm, "settings", Settings(mock_ai=False, llm_proxy_mode="auto"))
    monkeypatch.setattr(llm, "_MIN_CALL_TIMEOUT_SECONDS", 0.03)
    monkeypatch.setattr(llm, "_has_active_proxy", lambda: True)

    req = httpx.Request("POST", "https://llm.company.com/v1/chat/completions")
    calls: list[str] = []

    class SlowProxyClient:
        _trust_env = True

        async def post(self, url, **kwargs):
            calls.append("proxy")
            await asyncio.sleep(0.07)
            return httpx.Response(503, request=req)

    class DirectClient:
        _trust_env = False

        async def post(self, url, **kwargs):
            calls.append("direct")
            await asyncio.sleep(0.5)
            return httpx.Response(200, request=req)

    def fake_select(url, *, verify_ssl=None, proxy_mode=None, force_trust_env=None):
        return DirectClient() if force_trust_env is False else SlowProxyClient()

    monkeypatch.setattr(llm, "_select_client", fake_select)

    with timeout_budget(0.08, attempt_seconds=0.08):
        resp, used_proxy = await llm._post_with_proxy_fallback(
            "https://llm.company.com/v1/chat/completions",
            {"json": {}, "timeout": 0.08},
        )
    assert resp.status_code == 503
    assert used_proxy is True
    assert calls == ["proxy"]


async def test_probe_connection_uses_single_budget_across_proxy_fallback(monkeypatch):
    """连通性测试在代理超时后不应再叠加完整探测超时(不突破 20s 预算)。"""
    monkeypatch.setattr(llm, "_PROBE_TIMEOUT_SECONDS", 0.08)
    monkeypatch.setattr(llm, "_MIN_CALL_TIMEOUT_SECONDS", 0.02)
    monkeypatch.setattr(llm, "_has_active_proxy", lambda: True)

    seen_timeouts: list[float] = []

    class SlowProxyClient:
        _trust_env = True

        async def post(self, url, **kwargs):
            seen_timeouts.append(kwargs["timeout"])
            await asyncio.sleep(0.04)
            raise httpx.ConnectError("proxy refused")

    class HangingDirectClient:
        _trust_env = False

        async def post(self, url, **kwargs):
            seen_timeouts.append(kwargs["timeout"])
            await asyncio.sleep(0.5)
            raise AssertionError("should have timed out")

    def fake_select(url, *, verify_ssl=None, proxy_mode=None, force_trust_env=None):
        return HangingDirectClient() if force_trust_env is False else SlowProxyClient()

    monkeypatch.setattr(llm, "_select_client", fake_select)

    start = time.monotonic()
    out = await llm.probe_connection("https://llm.company.com/v1", "sk-x", "m")
    elapsed = time.monotonic() - start

    assert out["ok"] is False
    assert "超时" in out["detail"]
    assert elapsed < 0.25
    assert len(seen_timeouts) == 2
    assert seen_timeouts[1] < seen_timeouts[0]
