"""FastAPI application entry point."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import temp
from app.routes import medical

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("stego")


@asynccontextmanager
async def lifespan(app: FastAPI):
    removed = temp.sweep()
    if removed:
        logger.info("cleaned up %d stale temp file(s)", removed)
    yield
    temp.cleanup_all()


app = FastAPI(
    title="MediVeil Medical API",
    version="0.2.0",
    description="Penyisipan data rekam medis ke citra medis (PVD-LSB hybrid, AES-256-GCM, SHA-256).",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(medical.router)


@app.get("/api/health")
async def health() -> dict:
    return {"status": "ok"}
