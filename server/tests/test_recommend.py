from app.config import Settings
from app.llm import LLMError

async def test_mock_recommend_top3(client):
    r = await client.post("/api/recommend", json={"query": "机器人自动化"})
    body = r.json()
    assert [c["name"] for c in body["cards"]][:1] == ["自适应协作机器人系统"]
    assert body["cards"][0]["booth_name"] != ""      # 结构化字段来自库
    assert body["cards"][0]["rank"] == 1

async def test_llm_hallucinated_id_dropped(client, monkeypatch):
    async def fake(system, user, mock):   # LLM 声称返回 T999(库里不存在)
        return {"tech_ids": ["T999"], "reasons": {}}
    monkeypatch.setattr("app.recommend.complete_json", fake)
    monkeypatch.setattr("app.recommend.settings", Settings(mock_ai=False))
    r = (await client.post("/api/recommend", json={"query": "机器人"})).json()
    assert all(c["tech_id"] != "T999" for c in r["cards"])

async def test_garbage_query_empty_not_500(client):
    for q in ["", "!" * 200, "###"]:
        r = await client.post("/api/recommend", json={"query": q})
        assert r.status_code in (200, 422)
        if r.status_code == 200: assert r.json()["cards"] == []
        if r.status_code == 200: assert r.json()["message"]


async def test_llm_returns_8_valid_ids_yields_exact_3_unique(client, monkeypatch):
    """LLM 给出 8 个合法 ID 且含重复时,仍必须恰好 3 张且不重复。"""
    ids = ["T001", "T002", "T001", "T003", "T004", "T005", "T006", "T007"]

    async def fake(system, user, mock):
        return {"tech_ids": ids, "reasons": {}}

    # 粗排改为放行全部技术,确保 8 个 id 都落在候选集内
    monkeypatch.setattr("app.recommend._coarse_candidates",
                        lambda query, lib, limit=8: list(lib["techs"]))
    monkeypatch.setattr("app.recommend.complete_json", fake)
    monkeypatch.setattr("app.recommend.settings", Settings(mock_ai=False))
    body = (await client.post("/api/recommend", json={"query": "机器人"})).json()
    got = [c["tech_id"] for c in body["cards"]]
    assert len(got) == 3
    assert len(set(got)) == 3
    assert got[0] == "T001"  # 按 LLM 给出的顺序保留


async def test_llm_malformed_payloads_not_500(client, monkeypatch):
    """畸形 tech_ids / reasons 不允许穿透到 Pydantic 或抛异常。"""
    async def fake(system, user, mock):
        return {"tech_ids": "T001", "reasons": {"T001": {"bad": 1}}}
    monkeypatch.setattr("app.recommend.complete_json", fake)
    monkeypatch.setattr("app.recommend.settings", Settings(mock_ai=False))
    body = (await client.post("/api/recommend", json={"query": "机器人"})).json()
    assert body["cards"] == []


async def test_llm_failure_falls_back_to_coarse_top3(client, monkeypatch):
    async def boom(system, user, mock):
        raise LLMError("网关 502")
    monkeypatch.setattr("app.recommend.complete_json", boom)
    monkeypatch.setattr("app.recommend.settings", Settings(mock_ai=False))
    body = (await client.post("/api/recommend", json={"query": "机器人"})).json()
    assert 1 <= len(body["cards"]) <= 3
    assert all(c["reason"] for c in body["cards"])


async def test_whitespace_only_query_rejected(client):
    r = await client.post("/api/recommend", json={"query": "   "})
    assert r.status_code == 422


async def test_business_layer_guards_empty_query():
    """直接调业务函数(如评测脚本)时,空查询也不允许产生假匹配。"""
    from app.data_store import load_library
    from app.recommend import recommend

    result = await recommend("", load_library())
    assert result["cards"] == []
