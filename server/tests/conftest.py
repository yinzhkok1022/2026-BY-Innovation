from pathlib import Path

import httpx
import pytest

from app.main import app

SEED_DATA_DIR = Path(__file__).parent / "fixtures" / "seed_data"


@pytest.fixture(autouse=True)
def _use_seed_data_dir(monkeypatch):
    """默认让测试读取只读种子夹具,隔离已被清空用于真实导入的仓库 data/。"""
    monkeypatch.setenv("INNOVATION_DATA_DIR", str(SEED_DATA_DIR))


@pytest.fixture
async def client():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as c:
        yield c


@pytest.fixture
async def admin_headers(client):
    """走真实登录接口换取 Bearer token,供 /api/admin/* 鉴权用例复用。"""
    resp = await client.post(
        "/api/admin/login", json={"username": "admin", "password": "admin123"}
    )
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['token']}"}
