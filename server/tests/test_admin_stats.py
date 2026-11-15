from app.data_store import load_library

async def test_admin_stats_counts_match_library(client, admin_headers):
    lib = load_library()
    body = (await client.get("/api/admin/stats", headers=admin_headers)).json()
    assert body["tech_count"] == len(lib["techs"])
    assert body["booth_count"] == len(lib["booths"])
    assert body["expert_count"] == len(lib["experts"])
    assert body["department_count"] == len(lib["departments"])

async def test_search_count_increments_on_recommend(client, admin_headers):
    # 进程内存计数跨测试共享,用差值断言避免污染
    base = (await client.get("/api/admin/stats", headers=admin_headers)).json()["search_count"]
    await client.post("/api/recommend", json={"query": "机器人"})
    await client.post("/api/recommend", json={"query": "储能"})
    after = (await client.get("/api/admin/stats", headers=admin_headers)).json()["search_count"]
    assert after - base == 2
