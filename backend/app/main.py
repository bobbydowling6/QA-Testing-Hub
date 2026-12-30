import sys
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from .db import close_pool, get_db, init_pool
from .infosec_seed import seed_infosec_templates
from .routers_auth import router as auth_router
from .routers_core import router as core_router
from .routers_features import router as features_router


def _frontend_dir() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / "frontend"
    return Path(__file__).resolve().parents[2] / "frontend"


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_pool()
    with get_db() as conn:
        seed_infosec_templates(conn)
    yield
    close_pool()


app = FastAPI(title="QA Testing Hub API", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:8765", "http://localhost:8765"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "qa-testing-hub"}


app.include_router(auth_router)
app.include_router(core_router)
app.include_router(features_router)

frontend_path = _frontend_dir()
if frontend_path.exists():
    app.mount("/", StaticFiles(directory=str(frontend_path), html=True), name="frontend")