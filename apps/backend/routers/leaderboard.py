"""
Leaderboard router.
Replaces apps/backend/src/routes/leaderboardRouter.ts.
"""
from fastapi import APIRouter, Depends
from auth import get_current_user_id
from redis_client import redis_client

router = APIRouter(prefix="/api/leaderboard", tags=["leaderboard"])


@router.get("/live/{contest_id}")
async def live_leaderboard(contest_id: str):
    """
    Returns sorted leaderboard scores from Redis (ZRANGE with scores).
    No auth required (matches original route which had no authMiddleware).
    """
    results = await redis_client.zrange(
        f"contest_leaderboard_{contest_id}",
        0, -1,
        withscores=True,
    )
    contest_result = [{"value": member, "score": score} for member, score in results]
    return {"contestResult": contest_result}


@router.get("/stale/{contest_id}")
async def stale_leaderboard(contest_id: str):
    # Placeholder — same as original (empty handler)
    return {}
