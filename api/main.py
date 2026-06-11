"""FastAPI application — main entry point."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from loguru import logger

from api.routes import (
    ai,
    businesses,
    debts,
    export,
    files,
    reports,
    tokens,
    transactions,
    users,
)
from core.config import settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("API starting — CORS origins: {}", settings.cors_origins)
    yield


app = FastAPI(
    title="AI CFO Bot API",
    description="Financial management API for small businesses",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(businesses.router, prefix="/api", tags=["Businesses"])
app.include_router(transactions.router, prefix="/api", tags=["Transactions"])
app.include_router(reports.router, prefix="/api", tags=["Reports"])
app.include_router(debts.router, prefix="/api", tags=["Debts"])
app.include_router(files.router, prefix="/api", tags=["Files"])
app.include_router(export.router, prefix="/api", tags=["Export"])
app.include_router(ai.router, prefix="/api", tags=["AI"])
app.include_router(users.router, prefix="/api", tags=["Users"])
app.include_router(tokens.router, prefix="/api", tags=["Tokens"])


@app.get("/api/health")
async def health_check():
    return {"status": "ok", "service": "ai-cfo-bot"}
