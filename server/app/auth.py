"""管理后台单账号登录:Bearer token 门禁。

token 存进程内存集合,后端重启即全部失效(原型阶段可接受);
账号来自 config.py 的 admin_username / admin_password(server/.env 可覆盖)。
"""

import secrets

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from app.config import settings

_TOKENS: set[str] = set()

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


def require_admin(request: Request) -> None:
    """FastAPI 依赖:校验 Bearer token,无效一律 401。"""
    if _bearer_token(request) not in _TOKENS:
        raise HTTPException(status_code=401, detail=_UNAUTHORIZED_DETAIL)


@router.post("/api/admin/login")
def admin_login(body: LoginRequest):
    if body.username != settings.admin_username or body.password != settings.admin_password:
        raise HTTPException(status_code=401, detail="用户名或密码错误")
    token = secrets.token_hex(32)
    _TOKENS.add(token)
    return {"token": token}


@router.post("/api/admin/logout")
def admin_logout(request: Request):
    # 幂等:无效 token 的登出同样返回成功
    _TOKENS.discard(_bearer_token(request))
    return {"ok": True}


@router.get("/api/admin/me")
def admin_me(request: Request):
    require_admin(request)
    return {"username": settings.admin_username}
