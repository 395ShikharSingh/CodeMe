"""
FastAPI application entry point.
Replaces apps/backend/src/index.ts.
"""
import os
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from auth import get_current_user_id
from database import get_db
from models import User
from redis_client import pubsub_client, redis_client
from routers import admin_contest, auth, leaderboard, notification, sse, submit, user_contest
from dotenv import load_dotenv

load_dotenv()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: connect Redis clients
    await redis_client.ping()
    await pubsub_client.ping()
    print("Connected to Redis")
    yield
    # Shutdown
    await redis_client.aclose()
    await pubsub_client.aclose()


app = FastAPI(title="DevForces API", lifespan=lifespan)

# ─── CORS ─────────────────────────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "https://devforces.shikharhome.com",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ─── Routers ──────────────────────────────────────────────────────────────────
app.include_router(auth.router)
app.include_router(admin_contest.router)
app.include_router(user_contest.router)
app.include_router(submit.router)
app.include_router(leaderboard.router)
app.include_router(notification.router)
app.include_router(sse.router)


# ─── /api/me convenience route (mirrors the one in index.ts) ─────────────────
@app.get("/api/me")
async def get_me(
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        return None
    return {
        "id": user.id,
        "email": user.email,
        "username": user.username,
        "imageUrl": user.imageUrl,
        "isAdmin": user.isAdmin,
    }


# ─── Health check (used by worker) ───────────────────────────────────────────
@app.get("/health")
async def health():
    return {"status": "ok"}
