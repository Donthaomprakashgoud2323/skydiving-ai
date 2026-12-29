from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import agents, ai_keys, auth, automations, chat, mcp, memory, system, training, voice
from app.config.settings import get_settings
from app.database import SessionLocal, init_database, seed_database
from app.security.rate_limit import enforce_rate_limit
from app.services.scheduler import start_scheduler, stop_scheduler

settings = get_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_database()
    db = SessionLocal()
    try:
        seed_database(db)
    finally:
        db.close()
    start_scheduler()
    try:
        yield
    finally:
        stop_scheduler()


app = FastAPI(
    title=f"{settings.APP_NAME} — MANU Orchestration API",
    description=(
        "Full-stack personal AI operating system powered by MANU (Master Autonomous Neural Unit), "
        "LangGraph multi-agent orchestration, multi-key/multi-provider AI failover, "
        "MCP tool execution, CORTEX memory, Training Data Studio, SENTINEL approvals, NOVA voice, and PULSE automations."
    ),
    version=settings.APP_VERSION,
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
    dependencies=[Depends(enforce_rate_limit)],
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

prefix = settings.API_PREFIX
app.include_router(auth.router, prefix=prefix)
app.include_router(chat.router, prefix=prefix)
app.include_router(agents.router, prefix=prefix)
app.include_router(ai_keys.router, prefix=prefix)
app.include_router(mcp.router, prefix=prefix)
app.include_router(memory.router, prefix=prefix)
app.include_router(training.router, prefix=prefix)
app.include_router(automations.router, prefix=prefix)
app.include_router(voice.router, prefix=prefix)
app.include_router(system.router, prefix=prefix)


@app.get("/")
def root():
    return {
        "name": settings.APP_NAME,
        "orchestrator": "MANU (Master Autonomous Neural Unit)",
        "docs": "/docs",
        "health": f"{prefix}/health",
    }
