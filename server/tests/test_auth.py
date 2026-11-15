"""管理后台单账号登录门禁的契约测试(登录/鉴权依赖/登出失效)。"""

CREDENTIALS = {"username": "admin", "password": "admin123"}


async def test_login_ok_returns_token(client):
    resp = await client.post("/api/admin/login", json=CREDENTIALS)
    assert resp.status_code == 200
    assert resp.json()["token"]


async def test_login_wrong_password_401(client):
    resp = await client.post(
        "/api/admin/login", json={"username": "admin", "password": "wrong"}
    )
    assert resp.status_code == 401
    assert resp.json()["detail"] == "用户名或密码错误"


async def test_admin_stats_requires_token(client):
    resp = await client.get("/api/admin/stats")
    assert resp.status_code == 401


async def test_me_returns_username(client, admin_headers):
    resp = await client.get("/api/admin/me", headers=admin_headers)
    assert resp.status_code == 200
    assert resp.json()["username"] == "admin"


async def test_logout_invalidates_token(client, admin_headers):
    await client.post("/api/admin/logout", headers=admin_headers)
    resp = await client.get("/api/admin/me", headers=admin_headers)
    assert resp.status_code == 401


async def test_commit_requires_token(client):
    resp = await client.post("/api/admin/import/commit", json={"rows": []})
    assert resp.status_code == 401
