"""管理后台单账号登录:Bearer token 门禁。

token 存进程内存字典(带 12h TTL),后端重启即全部失效(原型阶段可接受;
多 worker 部署下进程间不共享,门禁会随机 401,见检视报告 P1-6);
账号来自 config.py 的 admin_username / admin_password(server/.env 可覆盖)。
"""

import secrets
import time

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from app.config import settings

_TOKEN_TTL_SECONDS = 12 * 3600
_MAX_TOKENS = 1000
_LOGIN_LIMIT = 5
_LOGIN_WINDOW_SECONDS = 60.0

_TOKENS: dict[str, float] = {}  # token → 过期时间戳(epoch 秒)
# 登录失败限速:"host:username" → (窗口内失败次数, 窗口起点 monotonic 秒)
_LOGIN_FAILS: dict[str, tuple[int, float]] = {}

_UNAUTHORIZED_DETAIL = "未登录或登录已过期"

router = APIRouter()


class LoginRequest(BaseModel):
    username: str
    password: str


def _bearer_token(request: Request) -> str:
    scheme, _, token = request.headers.get("Authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise HTTPException(status_code=401, detail=_UNAUTHORIZED_DETAIL)
    return token.strip()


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


def require_admin(request: Request) -> None:
    """FastAPI 依赖:校验 Bearer token,无效或过期一律 401。"""
    token = _bearer_token(request)
    expires = _TOKENS.get(token)
    if expires is None:
        raise HTTPException(status_code=401, detail=_UNAUTHORIZED_DETAIL)
    if expires < time.time():
        _TOKENS.pop(token, None)
        raise HTTPException(status_code=401, detail=_UNAUTHORIZED_DETAIL)


def _issue_token() -> str:
    # 顺带清理过期 token;超上限时淘汰最早过期的会话
    now = time.time()
    for token, expires in list(_TOKENS.items()):
        if expires < now:
            del _TOKENS[token]
    while len(_TOKENS) >= _MAX_TOKENS:
        del _TOKENS[min(_TOKENS, key=_TOKENS.get)]
    token = secrets.token_hex(32)
    _TOKENS[token] = now + _TOKEN_TTL_SECONDS
    return token


@router.post("/api/admin/login")
def admin_login(body: LoginRequest, request: Request):
    key = f"{_client_host(request)}:{body.username}"
    _check_login_rate(key)
    # compare_digest 用字节比较,非 ASCII 输入也不会抛 TypeError
    user_ok = secrets.compare_digest(body.username.encode(), settings.admin_username.encode())
    pass_ok = secrets.compare_digest(body.password.encode(), settings.admin_password.encode())
    if not (user_ok and pass_ok):
        _record_login_failure(key)
        raise HTTPException(status_code=401, detail="用户名或密码错误")
    _LOGIN_FAILS.pop(key, None)
    return {"token": _issue_token()}


@router.post("/api/admin/logout")
def admin_logout(request: Request):
    # 与其余管理接口一致:必须持有有效 token 才执行登出;
    # token 过期/无效时按 401 处理,客户端清本地态即可
    require_admin(request)
    _TOKENS.pop(_bearer_token(request), None)
    return {"ok": True}


@router.get("/api/admin/me")
def admin_me(request: Request):
    require_admin(request)
    return {"username": settings.admin_username}
