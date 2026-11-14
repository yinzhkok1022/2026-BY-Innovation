from app.config import Settings

async def test_mock_chat_mentions_tech(client):
    r = (await client.post("/api/chat", json={
        "messages": [{"role": "user", "content": "适用什么场景?"}],
        "tech_id": "T001"})).json()
    assert "自适应协作机器人系统" in r["reply"]

async def test_real_prompt_injects_tech_facts(client, monkeypatch):
    seen = {}
    async def fake(messages, mock):
        seen["m"] = messages; return "ok"
    monkeypatch.setattr("app.chat.chat_text", fake)
    monkeypatch.setattr("app.chat.settings", Settings(mock_ai=False))
    await client.post("/api/chat", json={"messages": [{"role": "user", "content": "q"}], "tech_id": "T001"})
    assert "自适应协作机器人系统" in seen["m"][0]["content"]   # 库内事实进了提示词

async def test_mock_chat_without_tech_uses_generic_reply(client):
    r = (await client.post("/api/chat", json={
        "messages": [{"role": "user", "content": "有什么成果?"}]})).json()
    assert "演示模式" in r["reply"]

async def test_chat_rejects_empty_messages(client):
    r = await client.post("/api/chat", json={"messages": []})
    assert r.status_code == 422
