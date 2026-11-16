"""管理后台单账号登录:HMAC 签名 token + HttpOnly Cookie 门禁。

鉴权模型(检视报告 P1-6/P1-7 收尾,2026-11 重构):
- token 为 HMAC-SHA256 签名的无状态凭据(payload 含过期时间与 jti):
  * 验证不依赖进程内存,后端重启不失效,多 worker 部署下各进程结论一致;
  * 签名密钥从管理员凭据派生,修改口令/口令哈希即令全部既有 token 失效;
  * 登出走进程内吊销名单(jti → 过期时间),重启后名单清空、既有 token 恢复
    有效(原型阶段可接受;对外部署如需跨重启吊销,可把名单落盘或改集中会话)。
- 登录成功同时下发两枚 Cookie(Path=/api/admin,SameSite=Strict):
  * admin_session:HttpOnly,JS 不可读,替代 localStorage 存储防 XSS 窃取;
  * admin_csrf:非 HttpOnly,供同源 JS 读取,写请求须以 X-CSRF-Token 头回传,
    后端做双提交校验(头与 Cookie 一致才放行),阻断 CSRF。
- 兼容 Authorization: Bearer <token>(供 API 直调与 e2e 复用):Bearer 认证
  不依赖 Cookie,天然免疫 CSRF,跳过双提交校验。
- 口令支持哈希存储:优先读 ADMIN_PASSWORD_HASH(格式 pbkdf2_sha256$迭代$盐$摘要,
  由 scripts/hash_password.py 生成);未配置时回退明文 ADMIN_PASSWORD,
  启动时对默认口令告警(main.py lifespan)。
"""

import base64
import hashlib
import hmac
import json
import secrets
import time

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel

from app.config import settings

_TOKEN_TTL_SECONDS = 12 * 3600
_LOGIN_LIMIT = 5
_LOGIN_WINDOW_SECONDS = 60.0

SESSION_COOKIE = "admin_session"
CSRF_COOKIE = "admin_csrf"
CSRF_HEADER = "x-csrf-token"
_COOKIE_PATH = "/api/admin"

# 登录失败限速:"host:username" → (窗口内失败次数, 窗口起点 monotonic 秒)
_LOGIN_FAILS: dict[str, tuple[int, float]] = {}
# token 吊销名单:jti → 过期时间戳(epoch 秒,过期即清理)
_REVOKED: dict[str, float] = {}

_UNAUTHORIZED_DETAIL = "未登录或登录已过期"
_CSRF_DETAIL = "会话校验失败,请刷新页面后重试"

router = APIRouter()


class LoginRequest(BaseModel):
    username: str
    password: str


# ---- 口令校验:哈希优先,明文兜底 ----

def hash_password(plain: str, iterations: int = 600_000) -> str:
    """生成 ADMIN_PASSWORD_HASH 配置值:pbkdf2_sha256$迭代轮数$盐hex$摘要hex。"""
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", plain.encode("utf-8"), bytes.fromhex(salt), iterations
    )
    return f"pbkdf2_sha256${iterations}${salt}${digest.hex()}"


def verify_password(plain: str) -> bool:
    stored = settings.admin_password_hash
    if stored:
        try:
            algo, iterations, salt_hex, digest_hex = stored.split("$")
            if algo != "pbkdf2_sha256":
                return False
            calc = hashlib.pbkdf2_hmac(
                "sha256", plain.encode("utf-8"), bytes.fromhex(salt_hex), int(iterations)
            )
            return hmac.compare_digest(calc.hex(), digest_hex.lower())
        except (ValueError, TypeError):
            return False
    return secrets.compare_digest(plain.encode("utf-8"), settings.admin_password.encode("utf-8"))


# ---- HMAC 签名 token ----

def _signing_key() -> bytes:
    """从管理员凭据派生签名密钥:凭据一变全部 token 失效,无需额外配置。"""
    material = settings.admin_password_hash or settings.admin_password
    return hashlib.sha256(f"{settings.admin_username}:{material}".encode()).digest()


def _b64encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def _b64decode(data: str) -> bytes:
    return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))


def issue_token(ttl_seconds: int = _TOKEN_TTL_SECONDS) -> str:
    """签发签名 token:b64(payload).b64(hmac 截断 16 字节)。"""
    exp = int(time.time() + ttl_seconds)
    payload = json.dumps({"exp": exp, "jti": secrets.token_hex(8)}).encode()
    sig = hmac.new(_signing_key(), payload, hashlib.sha256).digest()[:16]
    return f"{_b64encode(payload)}.{_b64encode(sig)}"


def _token_claims(token: str) -> dict | None:
    """校验签名并返回 claims;签名不符/格式非法/字段缺失返回 None。"""
    payload_b64, _, sig_b64 = token.partition(".")
    if not payload_b64 or not sig_b64:
        return None
    try:
        payload = _b64decode(payload_b64)
        sig = _b64decode(sig_b64)
        expected = hmac.new(_signing_key(), payload, hashlib.sha256).digest()[:16]
        if not hmac.compare_digest(sig, expected):
            return None
        claims = json.loads(payload)
        if not isinstance(claims.get("exp"), int) or not isinstance(claims.get("jti"), str):
            return None
        return claims
    except (ValueError, TypeError, json.JSONDecodeError):
        return None


def verify_token(token: str) -> bool:
    claims = _token_claims(token)
    if claims is None:
        return False
    if claims["exp"] < time.time():
        return False
    if claims["jti"] in _REVOKED:
        return False
    return True


def _revoke_token(token: str) -> None:
    claims = _token_claims(token)
    if claims is None:
        return
    now = time.time()
    # 顺带清理已过期的吊销项,防名单无界增长
    for jti, exp in list(_REVOKED.items()):
        if exp < now:
            _REVOKED.pop(jti, None)
    _REVOKED[claims["jti"]] = claims["exp"]


# ---- 鉴权依赖 ----

def _session_token(request: Request) -> tuple[str, bool]:
    """取认证凭据,返回 (token, 是否来自 Cookie)。Bearer 优先,其次会话 Cookie。"""
    scheme, _, token = request.headers.get("Authorization", "").partition(" ")
    if scheme.lower() == "bearer" and token.strip():
        return token.strip(), False
    return request.cookies.get(SESSION_COOKIE, ""), True


def require_admin(request: Request) -> None:
    """FastAPI 依赖:校验签名 token;Cookie 会话的写请求加验 CSRF 双提交。"""
    token, from_cookie = _session_token(request)
    if not token or not verify_token(token):
        raise HTTPException(status_code=401, detail=_UNAUTHORIZED_DETAIL)
    if from_cookie and request.method in ("POST", "PUT", "PATCH", "DELETE"):
        header_token = request.headers.get(CSRF_HEADER, "")
        cookie_csrf = request.cookies.get(CSRF_COOKIE, "")
        if (
            not header_token
            or not cookie_csrf
            or not secrets.compare_digest(header_token, cookie_csrf)
        ):
            raise HTTPException(status_code=403, detail=_CSRF_DETAIL)


# ---- 登录限速(与旧实现一致) ----

def _client_host(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _check_login_rate(key: str) -> None:
    fails, window_start = _LOGIN_FAILS.get(key, (0, 0.0))
    now = time.monotonic()
    if fails and now - window_start >= _LOGIN_WINDOW_SECONDS:
        _LOGIN_FAILS.pop(key, None)
    elif fails >= _LOGIN_LIMIT:
        raise HTTPException(status_code=429, detail="尝试过于频繁,请稍后再试")


def _record_login_failure(key: str) -> None:
    fails, window_start = _LOGIN_FAILS.get(key, (0, time.monotonic()))
    if time.monotonic() - window_start >= _LOGIN_WINDOW_SECONDS:
        _LOGIN_FAILS[key] = (1, time.monotonic())
    else:
        _LOGIN_FAILS[key] = (fails + 1, window_start)


# ---- Cookie 下发与清除 ----

def _set_session_cookies(response: Response, token: str, csrf: str, secure: bool) -> None:
    response.set_cookie(
        SESSION_COOKIE, token, max_age=_TOKEN_TTL_SECONDS, path=_COOKIE_PATH,
        httponly=True, samesite="strict", secure=secure,
    )
    # CSRF cookie 必须是 Path=/:页面路径(/admin/*)与 API 路径(/api/admin/*)不同,
    # Path 限死在 /api/admin 会让 document.cookie 永远读不到它,双提交即失效;
    # 它本身只是非敏感随机值,放宽 Path 无风险
    response.set_cookie(
        CSRF_COOKIE, csrf, max_age=_TOKEN_TTL_SECONDS, path="/",
        httponly=False, samesite="strict", secure=secure,
    )


def _clear_session_cookies(response: Response, secure: bool) -> None:
    response.delete_cookie(SESSION_COOKIE, path=_COOKIE_PATH, secure=secure)
    response.delete_cookie(CSRF_COOKIE, path="/", secure=secure)


# ---- 路由 ----

@router.post("/api/admin/login")
def admin_login(body: LoginRequest, request: Request, response: Response):
    key = f"{_client_host(request)}:{body.username}"
    _check_login_rate(key)
    # compare_digest 用字节比较,非 ASCII 输入也不会抛 TypeError
    user_ok = secrets.compare_digest(body.username.encode(), settings.admin_username.encode())
    pass_ok = verify_password(body.password)
    if not (user_ok and pass_ok):
        _record_login_failure(key)
        raise HTTPException(status_code=401, detail="用户名或密码错误")
    _LOGIN_FAILS.pop(key, None)
    token = issue_token()
    # http 部署不加 Secure(本机演示);https 下自动带上,防明文链路泄露
    _set_session_cookies(response, token, secrets.token_hex(16),
                         secure=request.url.scheme == "https")
    # token 同时返回响应体:供 API 直调方(e2e/脚本)走 Bearer,页面端只用 Cookie
    return {"token": token}


@router.post("/api/admin/logout")
def admin_logout(request: Request, response: Response):
    # 与其余管理接口一致:必须持有有效 token 才执行登出;
    # token 过期/无效时按 401 处理,客户端清本地态即可
    require_admin(request)
    token, _ = _session_token(request)
    _revoke_token(token)
    _clear_session_cookies(response, secure=request.url.scheme == "https")
    return {"ok": True}


@router.get("/api/admin/me")
def admin_me(request: Request):
    require_admin(request)
    return {"username": settings.admin_username}
