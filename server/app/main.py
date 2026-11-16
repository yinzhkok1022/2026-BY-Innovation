import logging
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from app import auth, llm, runtime_config
from app.config import settings
from app.data_store import load_library
from app.llm import LLMError
from app.recommend import recommend
from app.routers import admin, chat, library, tech
from app.schemas import RecommendRequest, RecommendResponse

logger = logging.getLogger("app")


@asynccontextmanager
async def lifespan(app: FastAPI):
    runtime_config.apply_runtime_on_startup()
    runtime_config.validate_effective_llm()
    if settings.admin_password == "admin123":
        logger.warning(
            "管理后台正在使用默认口令 admin/admin123,仅限本机演示;"
            "对外部署前请在 server/.env 配置强口令"
        )
    yield
    await llm.aclose_client()


app = FastAPI(title="创新技术展 AI 导航原型", lifespan=lifespan)

_cors_origins = [origin.strip() for origin in settings.cors_origins.split(",") if origin.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)

app.include_router(auth.router)
app.include_router(library.router)
app.include_router(tech.router)
app.include_router(chat.router)
app.include_router(admin.router)


@app.exception_handler(LLMError)
async def llm_error_handler(request: Request, exc: LLMError):
    return JSONResponse(status_code=502, content={"detail": "AI 服务暂时不可用,请稍后重试"})


@app.exception_handler(httpx.HTTPError)
async def http_error_handler(request: Request, exc: httpx.HTTPError):
    return JSONResponse(status_code=502, content={"detail": "AI 服务暂时不可用,请稍后重试"})


@app.post("/api/recommend", response_model=RecommendResponse)
async def api_recommend(body: RecommendRequest):
    return await recommend(body.query, load_library())


@app.get("/api/health")
def health():
    return {"status": "ok"}


# ---- 生产部署:前端构建产物(web/dist)由后端直接托管 ----
# 单进程即可跑通"静态页面 + API";开发期走 vite dev server,不依赖此挂载。
_STATIC_DIR = Path(__file__).parents[2] / "web" / "dist"

if _STATIC_DIR.is_dir():
    @app.get("/{full_path:path}", include_in_schema=False)
    def spa_fallback(full_path: str):
        """非 API 路径:命中真实文件则返回文件,否则回退 index.html(SPA 深层路由直开/刷新)。"""
        candidate = (_STATIC_DIR / full_path).resolve()
        if full_path and candidate.is_file() and _STATIC_DIR.resolve() in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(_STATIC_DIR / "index.html")
