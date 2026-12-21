import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import get_settings
from .db import SessionLocal, init_db
from .models import PipelineRun
from .routers import advisor, auth, billing, resumes, runs, students, system

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
# httpx logs full URLs at INFO, and SerpApi takes its key as a URL parameter.
logging.getLogger("httpx").setLevel(logging.WARNING)


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    # Runs interrupted by a server restart can never finish — mark them failed.
    with SessionLocal() as db:
        for r in db.query(PipelineRun).filter(PipelineRun.status.in_(("queued", "running"))):
            r.status, r.error = "failed", "Server restarted during this run. Start a new run."
        db.commit()
    yield


app = FastAPI(title="Bearcat Career AI", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[get_settings().frontend_url, "http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],
)
for r in (auth, students, runs, resumes, advisor, billing, system):
    app.include_router(r.router)
