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


@pytest.mark.parametrize(
    "bad_content",
    [
        None,
        "",
        "   \n\t ",
        123,
        "<think>只有思考过程没有结论</think>",
        "<think>思考过程被 max_tokens 截断未闭合",
    ],
)
async def test_chat_once_rejects_none_empty_and_think_only_content(monkeypatch, bad_content):
    """推理模型返回 content=None/非字符串/空白/纯思考块时必须抛 LLMError。"""
    monkeypatch.setattr(
        llm,
        "settings",
        Settings(mock_ai=False, llm_base_url="https://api.example.com/v1", llm_api_key="sk-x", llm_model="glm-5.3-flash"),
    )
    req = httpx.Request("POST", "https://api.example.com/v1/chat/completions")

    class FakeClient:
        async def post(self, url, **kwargs):
            return httpx.Response(200, request=req, json={
                "choices": [{"message": {"content": bad_content, "reasoning_content": "thinking..."}}],
            })

    monkeypatch.setattr(llm, "_get_client", lambda: FakeClient())
    with pytest.raises(llm.LLMError):
        await llm._chat_once([{"role": "user", "content": "hi"}], None)


async def test_chat_once_strips_think_blocks(monkeypatch):
    """_chat_once 应剥离推理模型 <think>...</think> 思考块并保留正文。"""
    monkeypatch.setattr(
        llm,
        "settings",
        Settings(mock_ai=False, llm_base_url="https://api.example.com/v1", llm_api_key="sk-x", llm_model="DeepSeek-R1"),
    )
    req = httpx.Request("POST", "https://api.example.com/v1/chat/completions")

    class FakeClient:
        async def post(self, url, **kwargs):
            return httpx.Response(200, request=req, json={
                "choices": [{"message": {"content": "<THINK>step 1\nstep 2</THINK>\n这是最终回答"}}],
            })

    monkeypatch.setattr(llm, "_get_client", lambda: FakeClient())
    out = await llm._chat_once([{"role": "user", "content": "hi"}], None)
    assert out == "这是最终回答"


def test_strip_json_fence_handles_think_fences_prose_and_none():
    """_strip_json_fence 兼容思考块、代码块、前后说明文字、无效花括号与 None 输入。"""
    import json

    assert llm._strip_json_fence(None) == ""
    assert json.loads(llm._strip_json_fence('{"a": 1}')) == {"a": 1}
    assert json.loads(llm._strip_json_fence('```json\n{"a": 1}\n```')) == {"a": 1}

    with_prose_and_fence = (
        '好的，推荐结果如下：\n'
        '```json\n{"tech_ids": ["T001"], "reasons": {"T001": "匹配"}}\n```\n'
        '希望有帮助！'
    )
    assert json.loads(llm._strip_json_fence(with_prose_and_fence)) == {
        "tech_ids": ["T001"],
        "reasons": {"T001": "匹配"},
    }

    with_braces_in_prose = (
        '注意：{非JSON说明}，最终结果：'
        '{"tech_ids": ["T002"], "reasons": {"T002": "含 {花括号} 的文案"}} '
        '注：{仅供参考}'
    )
    assert json.loads(llm._strip_json_fence(with_braces_in_prose)) == {
        "tech_ids": ["T002"],
        "reasons": {"T002": "含 {花括号} 的文案"},
    }

    with_think_and_draft_json = (
        '<think>先试一个草稿 {"draft": true}，再修正</think>\n'
        '推荐如下：{"tech_ids": ["T003"]}'
    )
    assert json.loads(llm._strip_json_fence(with_think_and_draft_json)) == {"tech_ids": ["T003"]}


async def test_complete_json_reasoning_model_none_content_and_prose_json(monkeypatch):
    """complete_json 对推理模型 content=None 抛 LLMError(非 AttributeError),并能解析带思考块+说明文字的 JSON。"""
    monkeypatch.setattr(
        llm,
        "settings",
        Settings(mock_ai=False, llm_base_url="https://api.example.com/v1", llm_api_key="sk-x", llm_model="glm-5.3-flash"),
    )
    req = httpx.Request("POST", "https://api.example.com/v1/chat/completions")

    class NoneContentClient:
        async def post(self, url, **kwargs):
            return httpx.Response(200, request=req, json={
                "choices": [{"message": {"content": None, "reasoning_content": "思考中"}}],
            })

    monkeypatch.setattr(llm, "_get_client", lambda: NoneContentClient())
    with pytest.raises(llm.LLMError):
        await complete_json("sys", "user", {})

    class ThinkProseClient:
        async def post(self, url, **kwargs):
            return httpx.Response(200, request=req, json={
                "choices": [{
                    "message": {
                        "content": (
                            '<think>分析候选集 {"draft": 1}</think>\n'
                            '根据需求，推荐以下技术：\n'
                            '```json\n{"tech_ids": ["T001"], "scores": {"T001": 92}, "reasons": {"T001": "高度匹配"}}\n```\n'
                            '如需进一步了解请告知。'
                        ),
                    }
                }],
            })

    monkeypatch.setattr(llm, "_get_client", lambda: ThinkProseClient())
    out = await complete_json("sys", "user", {})
    assert out == {"tech_ids": ["T001"], "scores": {"T001": 92}, "reasons": {"T001": "高度匹配"}}
