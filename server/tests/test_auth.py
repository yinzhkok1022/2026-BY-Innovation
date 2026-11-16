"""管理后台单账号登录门禁的契约测试。

覆盖:登录/鉴权依赖/登出吊销(Bearer)、签名 token 无状态特性、
口令哈希存储、HttpOnly Cookie 会话与 CSRF 双提交校验。
"""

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


async def test_non_ascii_credentials_do_not_crash(client):
    """compare_digest 走字节比较,非 ASCII 输入不应触发 TypeError。"""
    resp = await client.post(
        "/api/admin/login", json={"username": "管理员", "password": "密码"}
    )
    assert resp.status_code == 401


# ---- 签名 token(P1-6):无状态、TTL、防篡改 ----

async def test_expired_token_rejected(client):
    token = auth.issue_token(ttl_seconds=-10)
    resp = await client.get("/api/admin/me", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 401


async def test_tampered_token_rejected(client):
    """payload 与签名不匹配的 token 必须被拒(签名防伪造)。"""
    token = auth.issue_token()
    payload_b64, sig_b64 = token.split(".")
    # 篡改 payload:解出 exp 改大再编码,签名保持原样
    import base64
    import json as jsonlib

    payload = jsonlib.loads(base64.urlsafe_b64decode(payload_b64 + "=" * (-len(payload_b64) % 4)))
    payload["exp"] = payload["exp"] + 3600
    new_payload_b64 = base64.urlsafe_b64encode(jsonlib.dumps(payload).encode()).decode().rstrip("=")
    tampered = f"{new_payload_b64}.{sig_b64}"
    resp = await client.get("/api/admin/me", headers={"Authorization": f"Bearer {tampered}"})
    assert resp.status_code == 401


async def test_token_stateless_survives_restart(client):
    """签名 token 不依赖进程会话态:等价重启(清空进程内状态)后仍有效。"""
    resp = await client.post("/api/admin/login", json=CREDENTIALS)
    headers = {"Authorization": f"Bearer {resp.json()['token']}"}
    assert (await client.get("/api/admin/me", headers=headers)).status_code == 200
    auth._REVOKED.clear()  # 模拟重启:吊销名单随进程消失
    assert (await client.get("/api/admin/me", headers=headers)).status_code == 200


async def test_password_change_invalidates_all_tokens(client, monkeypatch):
    """签名密钥派生自凭据:改口令即令既有 token 全部失效(等价全端登出)。"""
    resp = await client.post("/api/admin/login", json=CREDENTIALS)
    headers = {"Authorization": f"Bearer {resp.json()['token']}"}
    assert (await client.get("/api/admin/me", headers=headers)).status_code == 200
    monkeypatch.setattr(auth.settings, "admin_password", "new-strong-pass")
    assert (await client.get("/api/admin/me", headers=headers)).status_code == 401


# ---- 口令哈希存储(P1-6) ----

async def test_hashed_password_login(client, monkeypatch):
    stored = auth.hash_password("s3cret-口令")
    monkeypatch.setattr(auth.settings, "admin_password_hash", stored)
    resp = await client.post(
        "/api/admin/login", json={"username": "admin", "password": "s3cret-口令"}
    )
    assert resp.status_code == 200
    # 旧明文口令在哈希模式下不再放行
    resp = await client.post("/api/admin/login", json=CREDENTIALS)
    assert resp.status_code == 401


async def test_malformed_hash_config_rejects_login(client, monkeypatch):
    """哈希配置格式非法时按验证失败处理,绝不回退明文比较。"""
    monkeypatch.setattr(auth.settings, "admin_password_hash", "not-a-valid-hash")
    resp = await client.post("/api/admin/login", json=CREDENTIALS)
    assert resp.status_code == 401


# ---- HttpOnly Cookie 会话 + CSRF 双提交(P1-7) ----

async def test_login_sets_httponly_and_csrf_cookies(client):
    resp = await client.post("/api/admin/login", json=CREDENTIALS)
    assert resp.status_code == 200
    set_cookies = resp.headers.get_list("set-cookie")
    session = next(c for c in set_cookies if c.startswith("admin_session="))
    assert "HttpOnly" in session
    assert "samesite=strict" in session.lower()
    assert "Path=/api/admin" in session
    csrf = next(c for c in set_cookies if c.startswith("admin_csrf="))
    # CSRF cookie 必须可被同源 JS 读取(非 HttpOnly 且 Path=/),否则前端无法回传
    assert "HttpOnly" not in csrf
    assert "Path=/" in csrf
    assert "samesite=strict" in csrf.lower()


async def test_cookie_session_flow_with_csrf(client):
    """Cookie 会话:GET 放行、写请求缺 CSRF 头 403、带对 CSRF 通过、登出即失效。"""
    await client.post("/api/admin/login", json=CREDENTIALS)
    # GET 读取操作:Cookie 会话直接放行
    assert (await client.get("/api/admin/stats")).status_code == 200
    # 写操作缺 X-CSRF-Token:403 拒绝
    resp = await client.post("/api/admin/logout")
    assert resp.status_code == 403
    # 带上与 Cookie 一致的 CSRF 头:通过(登出成功并清 Cookie)
    csrf_value = client.cookies.get("admin_csrf")
    resp = await client.post("/api/admin/logout", headers={"X-CSRF-Token": csrf_value})
    assert resp.status_code == 200
    # 会话已吊销:残留请求一律 401
    assert (await client.get("/api/admin/stats")).status_code == 401


async def test_cookie_write_with_wrong_csrf_rejected(client):
    """CSRF 头与 Cookie 不一致(伪造)时拒绝写操作。"""
    await client.post("/api/admin/login", json=CREDENTIALS)
    resp = await client.post("/api/admin/logout", headers={"X-CSRF-Token": "forged"})
    assert resp.status_code == 403


async def test_bearer_write_skips_csrf(client, admin_headers):
    """Bearer 认证不依赖 Cookie,无 CSRF 面,写操作无须 X-CSRF-Token。"""
    resp = await client.post("/api/admin/logout", headers=admin_headers)
    assert resp.status_code == 200
