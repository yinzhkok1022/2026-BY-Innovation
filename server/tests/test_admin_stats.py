import shutil
from pathlib import Path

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


async def test_clear_library_requires_admin(client):
    r = await client.post("/api/admin/library/clear")
    assert r.status_code == 401


async def test_clear_library_empties_all_tables_and_resets_stats(client, admin_headers, tmp_path, monkeypatch):
    src = Path(__file__).parent / "fixtures" / "seed_data"
    dst = tmp_path / "data"
    shutil.copytree(src, dst)
    monkeypatch.setenv("INNOVATION_DATA_DIR", str(dst))

    await client.post("/api/recommend", json={"query": "机器人"})
    r = await client.post("/api/admin/library/clear", headers=admin_headers)
    assert r.status_code == 200
    assert r.json() == {
        "tech_count": 0,
        "booth_count": 0,
        "expert_count": 0,
        "department_count": 0,
        "search_count": 0,
    }
    lib = load_library()
    assert lib == {"techs": [], "booths": [], "experts": [], "departments": []}
    stats = (await client.get("/api/admin/stats", headers=admin_headers)).json()
    assert stats == r.json()
