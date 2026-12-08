from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from config import get_settings
from database import Base, SessionLocal, engine
from routers import (
    auth_router,
    documents_router,
    explain_router,
    gaps_router,
    progress_router,
    quiz_router,
    revision_router,
    topics_router,
)
from seed_demo import ensure_demo_user_seeded

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        ensure_demo_user_seeded(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title="Study Doctor AI - Diagnostic Study Platform",
    description=(
        "AI-powered diagnostic study application that identifies student knowledge gaps "
        "via strict 2-stage RAG (Retrieval -> Generation) and adapts revision plans continuously."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

configured_origins = [
    origin.strip().rstrip("/")
    for origin in settings.FRONTEND_ORIGIN.split(",")
    if origin.strip()
]

origins = [
    *configured_origins,
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(dict.fromkeys(origins)),
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router.router)
app.include_router(documents_router.router)
app.include_router(topics_router.router)
app.include_router(quiz_router.router)
app.include_router(gaps_router.router)
app.include_router(revision_router.router)
app.include_router(explain_router.router)
app.include_router(progress_router.router)


@app.get("/api/health")
def health_check():
    return {
        "status": "ok",
        "ai_mode": settings.effective_ai_mode,
        "demo_account": "student@demo.com",
    }
