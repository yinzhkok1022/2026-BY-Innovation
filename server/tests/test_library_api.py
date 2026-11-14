async def test_hot_tags_api(client):
    r = await client.get("/api/hot-tags")
    assert r.status_code == 200
    body = r.json()
    assert body[0]["count"] >= 2
    assert all("tag" in item and "count" in item for item in body)

async def test_booths_api_includes_techs_and_experts(client):
    r = await client.get("/api/booths")
    assert r.status_code == 200
    body = r.json()
    assert len(body) == 10
    for booth in body:
        assert isinstance(booth["techs"], list)
        assert isinstance(booth["experts"], list)
        for tech in booth["techs"]:
            assert set(tech.keys()) == {"id", "name"}

async def test_techs_api_returns_20_snake_case(client):
    r = await client.get("/api/techs")
    assert r.status_code == 200
    body = r.json()
    assert len(body) == 20
    tech = body[0]
    for key in ("id", "core_tech", "booth_id"):
        assert key in tech
    assert "coreTech" not in tech and "boothId" not in tech
