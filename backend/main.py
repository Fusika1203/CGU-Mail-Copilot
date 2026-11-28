"""FastAPI app entry point for CGU Mail Copilot."""
from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.routers import chat, digest, emails, fetch, settings

app = FastAPI(title="CGU Mail Copilot API", version="1.0.0")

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
