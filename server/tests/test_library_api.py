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
        assert booth["zone"] in {"AI全栈", "安全", "生态", "综合"}
        assert "sub_zone" in booth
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


async def test_quick_prompts_api_generates_diverse_and_hittable_prompts(client):
    r = await client.get("/api/quick-prompts")
    assert r.status_code == 200
    prompts = r.json()
    assert len(prompts) == 4
    # 覆盖 4 个不同领域,且每条都有简洁标题与合法长度查询词
    assert len({p["field"] for p in prompts}) == 4
    for p in prompts:
        assert p["label"] and len(p["label"]) <= 9
        assert 4 <= len(p["query"]) <= 200
        assert p["icon"]
        # 点击任意自动生成的快捷提问词发起推荐,均能命中其对应真实成果
        rec = await client.post("/api/recommend", json={"query": p["query"]})
        assert rec.status_code == 200
        hit_ids = [c["tech_id"] for c in rec.json()["cards"]]
        assert p["tech_id"] in hit_ids


async def test_quick_prompts_reflects_updated_library(client, tmp_path, monkeypatch):
    """更换/导入新成果库后,/api/quick-prompts 自动产出新库的提问词。"""
    import json

    custom_dir = tmp_path / "data"
    custom_dir.mkdir()
    (custom_dir / "techs.json").write_text(
        json.dumps(
            [
                {
                    "id": "T101",
                    "name": "量子加密传输网关",
                    "department": "网络实验室",
                    "field": "量子通信",
                    "tags": ["量子通信", "安全"],
                    "summary": "面向骨干网的量子加密通信网关。",
                    "scenarios": "政务与金融高敏专线加密传输。",
                    "booth_id": "Q01",
                    "status": "published",
                }
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    (custom_dir / "booths.json").write_text(
        json.dumps([{"id": "Q01", "name": "量子展台", "department": "网络实验室", "zone": "前沿区", "location": "一楼"}], ensure_ascii=False),
        encoding="utf-8",
    )
    (custom_dir / "experts.json").write_text("[]", encoding="utf-8")
    (custom_dir / "departments.json").write_text('["网络实验室"]', encoding="utf-8")
    monkeypatch.setenv("INNOVATION_DATA_DIR", str(custom_dir))

    r = await client.get("/api/quick-prompts")
    assert r.status_code == 200
    prompts = r.json()
    assert len(prompts) == 1
    assert prompts[0]["tech_id"] == "T101"
    assert "量子加密传输网关" in prompts[0]["label"]
    assert "政务与金融" in prompts[0]["query"]

