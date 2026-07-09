from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from auth import router as auth_router
from db import init_db
from history import router as history_router
from interview import router as interview_router
from routers.analyze import router as analyze_router
from routers.answer import router as answer_router
from routers.frontend_api import router as frontend_api_router
from routers.job_recommend import router as job_recommend_router
from routers.question import router as question_router

BASE_DIR = Path(__file__).resolve().parent
FRONTEND_DIR = BASE_DIR.parent / "frontend"

app = FastAPI(
    title="AI 面试助手 Interview Copilot",
    description="面向面试准备场景的 AI 训练平台",
    version="1.0.0",
)

app.add_middleware(
    SessionMiddleware,
    secret_key="interview-copilot-demo-secret-change-in-production",
    session_cookie="interview_session",
    max_age=60 * 60 * 24 * 7,
)

app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")

app.include_router(auth_router)
app.include_router(history_router)
app.include_router(interview_router)
app.include_router(analyze_router)
app.include_router(question_router)
app.include_router(answer_router)
app.include_router(job_recommend_router)
app.include_router(frontend_api_router)


@app.on_event("startup")
def on_startup():
    import config

    init_db()
    mode = "Mock 数据（未调用大模型）" if config.MOCK_MODE else "大模型 API"
    print(f"[startup] AI 模式: {mode} | 模型: {config.LLM_MODEL or '未配置'}")


@app.get("/")
def index():
    return FileResponse(FRONTEND_DIR / "index.html")


@app.get("/login")
def login_page():
    return FileResponse(FRONTEND_DIR / "login.html")


@app.get("/register")
def register_page():
    return FileResponse(FRONTEND_DIR / "register.html")


@app.get("/health")
def health():
    return {"status": "ok"}
