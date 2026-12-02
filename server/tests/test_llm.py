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


async def test_timeout_budget_does_not_retry_on_timeout_and_gives_full_budget(monkeypatch):
    """超时不重试:将完整超时预算交给单次请求,超时即抛 LLMTimeoutError。"""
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
        with timeout_budget(0.12):
            await complete_json("sys", "user", {})
    elapsed = time.monotonic() - start

    assert elapsed < 0.35
    assert len(seen_timeouts) == 1
    assert 0.08 <= seen_timeouts[0] <= 0.125


async def test_retryable_http_and_transport_errors_retry_once_within_budget(monkeypatch):
    """429/5xx 与非超时 TransportError 仍做一次退避重试并受总预算钳位;ReadTimeout 不重试。"""
    monkeypatch.setattr(llm, "settings", Settings(mock_ai=False, llm_base_url="https://api.example.com/v1", llm_api_key="sk-x", llm_model="m"))
    monkeypatch.setattr(llm, "_RETRY_BACKOFF_SECONDS", 0.01)
    monkeypatch.setattr(llm, "_MIN_CALL_TIMEOUT_SECONDS", 0.02)
    req = httpx.Request("POST", "https://api.example.com/v1/chat/completions")

    # 1. 503 后第二次重试成功
    calls_503 = 0

    class Flaky503Client:
        async def post(self, url, **kwargs):
            nonlocal calls_503
            calls_503 += 1
            if calls_503 == 1:
                return httpx.Response(503, request=req)
            return httpx.Response(200, request=req, json={"choices": [{"message": {"content": "ok-after-503"}}]})

    monkeypatch.setattr(llm, "_get_client", lambda: Flaky503Client())
    assert await llm.chat_text([{"role": "user", "content": "hi"}], "") == "ok-after-503"
    assert calls_503 == 2

    # 2. 非超时 ConnectError 重试一次并成功
    calls_conn = 0

    class FlakyConnClient:
        async def post(self, url, **kwargs):
            nonlocal calls_conn
            calls_conn += 1
            if calls_conn == 1:
                raise httpx.ConnectError("reset")
            return httpx.Response(200, request=req, json={"choices": [{"message": {"content": "ok-after-conn"}}]})

    monkeypatch.setattr(llm, "_get_client", lambda: FlakyConnClient())
    assert await llm.chat_text([{"role": "user", "content": "hi"}], "") == "ok-after-conn"
    assert calls_conn == 2

    # 3. httpx.ReadTimeout(虽为 TransportError 子类)绝对不重试
    calls_timeout = 0

    class ReadTimeoutClient:
        async def post(self, url, **kwargs):
            nonlocal calls_timeout
            calls_timeout += 1
            raise httpx.ReadTimeout("slow reasoning")

    monkeypatch.setattr(llm, "_get_client", lambda: ReadTimeoutClient())
    with pytest.raises(LLMTimeoutError):
        await llm.chat_text([{"role": "user", "content": "hi"}], "")
    assert calls_timeout == 1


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


async def test_complete_json_caches_unsupported_json_object_and_clears(monkeypatch):
    """拒绝 response_format=json_object(400/422) 的 (url, model) 应被缓存,后续请求跳过 400 往返。"""
    llm.clear_capability_cache()
    monkeypatch.setattr(
        llm,
        "settings",
        Settings(
            mock_ai=False,
            llm_base_url="https://minimax.internal/v1/",
            llm_api_key="sk-x",
            llm_model="MiniMax-M2.7",
        ),
    )
    req = httpx.Request("POST", "https://minimax.internal/v1/chat/completions")
    payloads: list[dict] = []

    class FakeClient:
        async def post(self, url, **kwargs):
            body = kwargs["json"]
            payloads.append(body)
            assert "thinking" not in body
            assert "max_tokens" not in body
            if "response_format" in body:
                return httpx.Response(400, request=req, json={"error": {"message": "unsupported"}})
            return httpx.Response(200, request=req, json={
                "choices": [{"message": {"content": '{"tech_ids": ["T001"]}'}}],
            })

    monkeypatch.setattr(llm, "_get_client", lambda: FakeClient())
    try:
        out1 = await complete_json("sys", "q1", {})
        assert out1 == {"tech_ids": ["T001"]}
        assert len(payloads) == 2
        assert "response_format" in payloads[0]
        assert "response_format" not in payloads[1]

        # 第二次调用直接跳过 response_format,仅发 1 次请求
        out2 = await complete_json("sys", "q2", {})
        assert out2 == {"tech_ids": ["T001"]}
        assert len(payloads) == 3
        assert "response_format" not in payloads[2]

        # 清空缓存后重新探测
        llm.clear_capability_cache()
        out3 = await complete_json("sys", "q3", {})
        assert out3 == {"tech_ids": ["T001"]}
        assert len(payloads) == 5
        assert "response_format" in payloads[3]
        assert "response_format" not in payloads[4]
    finally:
        llm.clear_capability_cache()


def test_think_stripper_handles_chunk_boundaries_and_edge_cases():
    """_ThinkStripper 应跨任意 chunk 边界剥离 <think>...</think>,并保留普通 '<' 与类似标签。"""
    def run_chunks(chunks: list[str]) -> str:
        stripper = llm._ThinkStripper()
        out = "".join(stripper.feed(c) for c in chunks)
        out += stripper.flush()
        return out

    # 逐字符拆分
    full = "<think>内部推导 step1</think>\n\n最终回复A"
    assert run_chunks(list(full)) == "最终回复A"

    # 大小写、带属性、多段思考块
    multi = '<THINK type="auto">思考1</THINK>前半段<think>思考2</think>后半段'
    assert run_chunks([multi[:4], multi[4:15], multi[15:30], multi[30:]]) == "前半段后半段"

    # 思考块内部出现伪闭合标签
    nested_fake = "<think>思考 </think_not> 继续</think  >\n结果"
    assert run_chunks([nested_fake[:12], nested_fake[12:25], nested_fake[25:]]) == "结果"

    # 非 <think> 标签和普通小于号不受影响
    assert run_chunks(["a < b ", "<think", "ing>保留</thinking>", " x <th", "ere"]) == "a < b <thinking>保留</thinking> x <there"
    assert run_chunks(["a <", "<think>x</think>b"]) == "a <b"
    assert run_chunks(["值 <"]) == "值 <"

    # 未闭合 <think> 块在 flush 时静默丢弃
    assert run_chunks(["<think>截断的思考内容"]) == ""
    assert run_chunks(["可见正文<think>尾部未闭合思考"]) == "可见正文"


async def test_chat_text_stream_mock_and_real_sse(monkeypatch):
    """chat_text_stream 兼容 MOCK 与真实 SSE:剥离思考块、忽略 reasoning_content、正确设超时。"""
    monkeypatch.setattr(llm, "settings", Settings(mock_ai=True))
    mock_chunks = [c async for c in llm.chat_text_stream([{"role": "user", "content": "hi"}], "演示回复")]
    assert mock_chunks == ["演示回复"]

    monkeypatch.setattr(
        llm,
        "settings",
        Settings(
            mock_ai=False,
            llm_base_url="https://api.example.com/v1",
            llm_api_key="sk-x",
            llm_model="MiniMax-M2.7",
            llm_timeout_seconds=50.0,
        ),
    )

    sse_lines = [
        ": keepalive",
        'data: {"choices":[{"delta":{"reasoning_content":"内部推理中"}}]}',
        'data: {"choices":[{"delta":{"content":"<th"}}]}',
        'data: {"choices":[{"delta":{"content":"ink>草稿</th"}}]}',
        'data: {"choices":[{"delta":{"content":"ink>\\n你好"}}]}',
        'data: {"choices":[{"delta":{"content":"，世界"}}]}',
        "data: [DONE]",
    ]
    captured: dict = {}

    class FakeStreamResp:
        status_code = 200

        def raise_for_status(self):
            return None

        async def aiter_lines(self):
            for line in sse_lines:
                yield line

    class FakeStreamCM:
        async def __aenter__(self):
            return FakeStreamResp()

        async def __aexit__(self, exc_type, exc, tb):
            return False

    class FakeClient:
        def stream(self, method, url, **kwargs):
            captured["method"] = method
            captured["url"] = url
            captured["kwargs"] = kwargs
            return FakeStreamCM()

    monkeypatch.setattr(llm, "_get_client", lambda: FakeClient())
    chunks = [c async for c in llm.chat_text_stream([{"role": "user", "content": "hi"}], "")]
    assert "".join(chunks) == "你好，世界"
    assert captured["method"] == "POST"
    assert captured["kwargs"]["json"]["stream"] is True
    assert captured["kwargs"]["timeout"] == httpx.Timeout(connect=10.0, read=50.0, write=10.0, pool=10.0)


async def test_chat_text_stream_proxy_fallback_on_503_and_connect_error(monkeypatch):
    """chat_text_stream 在 auto 代理模式下遇 503 或 ConnectError 时自动回退直连。"""
    monkeypatch.setattr(
        llm,
        "settings",
        Settings(
            mock_ai=False,
            llm_base_url="https://llm.company.com/v1",
            llm_api_key="sk-x",
            llm_model="m",
            llm_proxy_mode="auto",
        ),
    )
    monkeypatch.setattr(llm, "_has_active_proxy", lambda: True)
    calls: list[str] = []

    class Resp503:
        status_code = 503

        def raise_for_status(self):
            raise httpx.HTTPStatusError(
                "503",
                request=httpx.Request("POST", "https://llm.company.com/v1/chat/completions"),
                response=httpx.Response(503),
            )

        async def aiter_lines(self):
            if False:
                yield ""

    class RespOK:
        status_code = 200

        def raise_for_status(self):
            return None

        async def aiter_lines(self):
            yield 'data: {"choices":[{"delta":{"content":"直连成功"}}]}'
            yield "data: [DONE]"

    class CM:
        def __init__(self, resp=None, err=None):
            self._resp = resp
            self._err = err

        async def __aenter__(self):
            if self._err is not None:
                raise self._err
            return self._resp

        async def __aexit__(self, exc_type, exc, tb):
            return False

    class Proxy503Client:
        _trust_env = True

        def stream(self, method, url, **kwargs):
            calls.append("proxy-503")
            return CM(Resp503())

    class ProxyConnErrClient:
        _trust_env = True

        def stream(self, method, url, **kwargs):
            calls.append("proxy-conn")
            return CM(err=httpx.ConnectError("proxy down"))

    class DirectClient:
        _trust_env = False

        def stream(self, method, url, **kwargs):
            calls.append("direct")
            return CM(RespOK())

    # 1. 代理返回 503 -> 回退直连
    monkeypatch.setattr(
        llm,
        "_select_client",
        lambda url, *, verify_ssl=None, proxy_mode=None, force_trust_env=None: (
            DirectClient() if force_trust_env is False else Proxy503Client()
        ),
    )
    out = [c async for c in llm.chat_text_stream([{"role": "user", "content": "hi"}], "")]
    assert out == ["直连成功"]
    assert calls == ["proxy-503", "direct"]

    # 2. 代理 ConnectError -> 回退直连
    calls.clear()
    monkeypatch.setattr(
        llm,
        "_select_client",
        lambda url, *, verify_ssl=None, proxy_mode=None, force_trust_env=None: (
            DirectClient() if force_trust_env is False else ProxyConnErrClient()
        ),
    )
    out2 = [c async for c in llm.chat_text_stream([{"role": "user", "content": "hi"}], "")]
    assert out2 == ["直连成功"]
    assert calls == ["proxy-conn", "direct"]


async def test_chat_text_stream_errors_and_timeout(monkeypatch):
    """chat_text_stream 在纯思考空输出时抛 LLMError,超时时抛 LLMTimeoutError。"""
    monkeypatch.setattr(
        llm,
        "settings",
        Settings(
            mock_ai=False,
            llm_base_url="https://api.example.com/v1",
            llm_api_key="sk-x",
            llm_model="m",
        ),
    )

    class CM:
        def __init__(self, resp):
            self._resp = resp

        async def __aenter__(self):
            return self._resp

        async def __aexit__(self, exc_type, exc, tb):
            return False

    # 纯思考输出 -> LLMError
    class ThinkOnlyResp:
        status_code = 200

        def raise_for_status(self):
            return None

        async def aiter_lines(self):
            yield 'data: {"choices":[{"delta":{"content":"<think>only think</think>"}}]}'
            yield "data: [DONE]"

    class ThinkOnlyClient:
        def stream(self, method, url, **kwargs):
            return CM(ThinkOnlyResp())

    monkeypatch.setattr(llm, "_get_client", lambda: ThinkOnlyClient())
    with pytest.raises(llm.LLMError):
        _ = [c async for c in llm.chat_text_stream([{"role": "user", "content": "hi"}], "")]

    # 流式超时 -> LLMTimeoutError
    class HangingStreamResp:
        status_code = 200

        def raise_for_status(self):
            return None

        async def aiter_lines(self):
            await asyncio.sleep(0.5)
            yield "data: [DONE]"

    class HangingStreamClient:
        def stream(self, method, url, **kwargs):
            return CM(HangingStreamResp())

    monkeypatch.setattr(llm, "_get_client", lambda: HangingStreamClient())
    monkeypatch.setattr(llm, "_MIN_CALL_TIMEOUT_SECONDS", 0.02)
    with pytest.raises(LLMTimeoutError):
        with timeout_budget(0.06):
            _ = [c async for c in llm.chat_text_stream([{"role": "user", "content": "hi"}], "")]
