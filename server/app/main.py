import logging
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse

from app import auth, llm, runtime_config
from app.config import settings
from app.data_store import load_library
from app.llm import LLMError
from app.recommend import recommend, recommend_stream
from app.routers import admin, chat, library, tech
from app.schemas import RecommendRequest, RecommendResponse

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("app")


@asynccontextmanager
async def lifespan(app: FastAPI):
    runtime_config.apply_runtime_on_startup()
    runtime_config.validate_effective_llm()
    if not settings.admin_password_hash and settings.admin_password == "admin123":
        logger.warning(
            "管理后台正在使用默认口令 admin/admin123,仅限本机演示;"
            "对外部署前请在 server/.env 配置强口令,或用 "
            "python scripts/hash_password.py 生成 ADMIN_PASSWORD_HASH 哈希存储"
        )
    yield
    await llm.aclose_client()


app = FastAPI(title="创新技术展 AI 导航原型", lifespan=lifespan)

_cors_origins = [origin.strip() for origin in settings.cors_origins.split(",") if origin.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type", "X-CSRF-Token"],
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


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    """兜底 500:记录完整堆栈,对外只给统一的 JSON 错误体(不泄露内部细节)。"""
    logger.exception("未处理异常 %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "服务器内部错误,请稍后重试"})


@app.middleware("http")
async def access_log(request: Request, call_next):
    """API 访问日志:请求 ID + 方法路径 + 状态码 + 耗时,便于现场排障。"""
    if not request.url.path.startswith("/api"):
        return await call_next(request)
    request_id = uuid.uuid4().hex[:8]
    start = time.perf_counter()
    response = await call_next(request)
    elapsed_ms = (time.perf_counter() - start) * 1000
    line = "request_id=%s %s %s -> %s %.1fms"
    if response.status_code >= 500:
        logger.error(line, request_id, request.method, request.url.path,
                     response.status_code, elapsed_ms)
    else:
        logger.info(line, request_id, request.method, request.url.path,
                    response.status_code, elapsed_ms)
    response.headers["X-Request-ID"] = request_id
    return response


@app.post("/api/recommend", response_model=RecommendResponse)
async def api_recommend(body: RecommendRequest):
    return await recommend(body.query, load_library(), tags=body.tags)


@app.post("/api/recommend/stream")
async def api_recommend_stream(body: RecommendRequest):
    return StreamingResponse(
        recommend_stream(body.query, load_library(), tags=body.tags),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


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
