async def test_tech_detail_returns_booth_experts_and_questions(client):
    r = await client.get("/api/techs/T001")
    assert r.status_code == 200
    body = r.json()
    assert body["tech"]["id"] == "T001"
    assert body["booth"]["id"] == "A12"
    assert body["booth"]["location"]
    assert len(body["experts"]) > 0
    assert all("name" in e and "title" in e for e in body["experts"])
    assert len(body["suggested_questions"]) == 3

async def test_tech_detail_404_for_unknown_id(client):
    r = await client.get("/api/techs/T999")
    assert r.status_code == 404
