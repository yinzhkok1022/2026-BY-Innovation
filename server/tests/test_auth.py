"""管理后台单账号登录门禁的契约测试(登录/鉴权依赖/登出失效)。"""

import time

from app import auth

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
    resp = await client.post("/api/admin/logout", headers=admin_headers)
    assert resp.status_code == 200
    resp = await client.get("/api/admin/me", headers=admin_headers)
    assert resp.status_code == 401


async def test_logout_requires_valid_token(client):
    """登出与其余管理接口一致:无效 token 一律 401,不再幂等放行。"""
    resp = await client.post("/api/admin/logout",
                             headers={"Authorization": "Bearer not-a-token"})
    assert resp.status_code == 401
    resp = await client.post("/api/admin/logout")
    assert resp.status_code == 401


async def test_commit_requires_token(client):
    resp = await client.post("/api/admin/import/commit", json={"rows": []})
    assert resp.status_code == 401


async def test_login_rate_limited_after_5_failures(client):
    key = "127.0.0.1:admin"
    auth._LOGIN_FAILS.pop(key, None)
    try:
        for _ in range(5):
            resp = await client.post(
                "/api/admin/login", json={"username": "admin", "password": "bad"}
            )
            assert resp.status_code == 401
        resp = await client.post(
            "/api/admin/login", json={"username": "admin", "password": "bad"}
        )
        assert resp.status_code == 429
    finally:
        auth._LOGIN_FAILS.pop(key, None)


async def test_expired_token_rejected_and_pruned(client):
    token = "expired-token"
    auth._TOKENS[token] = time.time() - 1
    resp = await client.get("/api/admin/me", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 401
    assert token not in auth._TOKENS


async def test_non_ascii_credentials_do_not_crash(client):
    """compare_digest 走字节比较,非 ASCII 输入不应触发 TypeError。"""
    resp = await client.post(
        "/api/admin/login", json={"username": "管理员", "password": "密码"}
    )
    assert resp.status_code == 401
