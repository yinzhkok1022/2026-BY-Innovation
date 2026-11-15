from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import auth, runtime_config
from app.data_store import load_library
from app.recommend import recommend
from app.routers import admin, chat, library, tech
from app.schemas import RecommendRequest, RecommendResponse


@asynccontextmanager
async def lifespan(app: FastAPI):
    runtime_config.apply_runtime_on_startup()
    runtime_config.validate_effective_llm()
    yield


app = FastAPI(title="创新技术展 AI 导航原型", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(library.router)
app.include_router(tech.router)
app.include_router(chat.router)
app.include_router(admin.router)


@app.post("/api/recommend", response_model=RecommendResponse)
async def api_recommend(body: RecommendRequest):
    return await recommend(body.query, load_library())


@app.get("/api/health")
def health():
    return {"status": "ok"}
