"""FastAPI application entry point."""

from contextlib import asynccontextmanager

from fastapi import FastAPI

from . import db
from .config import APP_NAME
from .routers import loans


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_db()
    yield


app = FastAPI(
    title=APP_NAME,
    version="2.0.0",
    description="Modern FastAPI + SQLite re-implementation of the legacy PHP loan portal.",
    lifespan=lifespan,
)
app.include_router(loans.router)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}
