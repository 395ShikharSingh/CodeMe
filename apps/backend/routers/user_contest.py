"""
User contest router — public contest listings and challenge details.
Replaces apps/backend/src/routes/userContestRouter.ts.
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from auth import get_current_user_id
from database import get_db
from models import Challenge, Contest

router = APIRouter(prefix="/api/user/contest", tags=["user-contest"])


@router.get("/totalPages")
async def total_pages(
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    count_result = await db.execute(select(func.count()).select_from(Contest))
    total_rows = count_result.scalar_one()
    total_page = total_rows / 10
    if total_page < 1:
        total = 1
    elif total_page % 1 == 0:
        total = int(total_page)
    else:
        total = int(total_page) + 1
    return {"total": total}


@router.get("/challenge/{challenge_id}")
async def get_challenge(
    challenge_id: str,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Challenge).where(Challenge.id == challenge_id)
    )
    challenge = result.scalar_one_or_none()
    if not challenge:
        raise HTTPException(status_code=404, detail="challenge not found")
    return {
        "challenge": {
            "title": challenge.title,
            "notionLink": challenge.notionLink,
            "baseGithubUrl": challenge.baseGithubUrl,
            "totalTestCases": challenge.totalTestCases,
        }
    }


@router.get("/{contest_id}/challenges")
async def get_challenges(
    contest_id: str,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Challenge).where(Challenge.contestId == contest_id)
    )
    challenges = result.scalars().all()
    return {
        "challenges": [
            {
                "id": c.id,
                "contestId": c.contestId,
                "title": c.title,
                "totalTestCases": c.totalTestCases,
            }
            for c in challenges
        ]
    }


@router.get("/{contest_id}")
async def get_contest(
    contest_id: str,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Contest).where(Contest.id == contest_id))
    contest = result.scalar_one_or_none()
    if not contest:
        return {"contest": None}
    return {
        "contest": {
            "id": contest.id,
            "title": contest.title,
            "subtitle": contest.subtitle,
            "duration": contest.duration,
            "startsAt": contest.startsAt,
            "createdAt": contest.createdAt,
            "isDeleted": contest.isDeleted,
        }
    }


@router.get("/")
async def list_contests(
    page: int = 1,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    skip = 0 if page <= 1 else (page * 10) - 10
    result = await db.execute(
        select(Contest)
        .where(Contest.isDeleted == False)
        .offset(skip)
        .limit(10)
    )
    contests = result.scalars().all()
    return {
        "contests": [
            {
                "id": c.id,
                "title": c.title,
                "subtitle": c.subtitle,
                "duration": c.duration,
                "startsAt": c.startsAt,
                "createdAt": c.createdAt,
            }
            for c in contests
        ]
    }
