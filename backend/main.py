"""FastAPI app entry point for CGU Mail Copilot."""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.deps import DB_PATH
from backend.routers import chat, digest, emails, fetch, settings
from backend.services.semantic import index_in_background


@asynccontextmanager
async def lifespan(_app: FastAPI):
    task = asyncio.create_task(fetch.auto_fetch_loop())
    index_in_background(DB_PATH)  # vectors for emails saved before the search by meaning
    yield
    task.cancel()


app = FastAPI(title="CGU Mail Copilot API", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(emails.router)
app.include_router(chat.router)
app.include_router(digest.router)
app.include_router(fetch.router)
app.include_router(settings.router)


@app.get("/api/health")
def health():
    return {"status": "ok"}
