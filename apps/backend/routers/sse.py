"""
Server-Sent Events router — streams submission logs to the browser.
Replaces apps/backend/src/routes/sseRouter.ts.

Uses FastAPI StreamingResponse + redis async pub/sub.
"""
import asyncio
import json
from datetime import datetime, timezone
from typing import AsyncGenerator

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import select

from database import AsyncSessionLocal
from models import SubmissionSession
from redis_client import pubsub_client

router = APIRouter(prefix="/api/live", tags=["sse"])


async def _event_generator(token: str) -> AsyncGenerator[str, None]:
    """Yield SSE-formatted strings from the Redis channel for `token`."""
    # Send initial connected event
    yield f"data: {json.dumps({'type': 'connected', 'message': 'Connected to submission stream'})}\n\n"

    ps = pubsub_client.pubsub()
    await ps.subscribe(token)

    try:
        while True:
            # Non-blocking get with a short timeout so we can also send heartbeats
            message = await ps.get_message(ignore_subscribe_messages=True, timeout=30.0)

            if message is None:
                # Heartbeat every ~30 s
                yield ": heartbeat\n\n"
                continue

            if message["type"] == "message":
                try:
                    parsed = json.loads(message["data"])
                    yield f"data: {json.dumps(parsed)}\n\n"
                except Exception:
                    pass

    except asyncio.CancelledError:
        pass
    finally:
        await ps.unsubscribe(token)
        await ps.close()


@router.get("/sse/{token}")
async def sse(token: str):
    # Validate token
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(SubmissionSession).where(SubmissionSession.token == token)
        )
        session = result.scalar_one_or_none()

        if not session:
            raise HTTPException(status_code=404, detail="Invalid or expired token")

        expires_at = session.expiresAt
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)

        now = datetime.now(timezone.utc)
        if now > expires_at:
            raise HTTPException(status_code=404, detail="Invalid or expired token")

    return StreamingResponse(
        _event_generator(token),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
