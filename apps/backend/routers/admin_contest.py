"""
Admin contest router.
Replaces apps/backend/src/routes/adminContestRouter.ts.
"""
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from auth import get_current_user_id
from database import get_db
from models import Challenge, Contest, User
from schemas import CreateContestRequest, UpdateContestRequest

router = APIRouter(prefix="/api/admin/contest", tags=["admin-contest"])


async def _assert_admin(user_id: str, db: AsyncSession):
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user or not user.isAdmin:
        raise HTTPException(status_code=400, detail="you are not admin")
    return user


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


@router.get("/")
async def list_contests(
    page: int = 1,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    await _assert_admin(user_id, db)
    skip = 0 if page <= 1 else (page * 10) - 10
    result = await db.execute(
        select(Contest)
        .where(Contest.userId == user_id, Contest.isDeleted == False)
        .order_by(Contest.createdAt.asc())
        .offset(skip)
        .limit(10)
    )
    contests = result.scalars().all()
    return {"contests": [
        {
            "id": c.id,
            "title": c.title,
            "subtitle": c.subtitle,
            "duration": c.duration,
            "startsAt": c.startsAt,
            "createdAt": c.createdAt,
            "isDeleted": c.isDeleted,
        }
        for c in contests
    ]}


@router.post("/create")
async def create_contest(
    body: CreateContestRequest,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    await _assert_admin(user_id, db)

    contest_id = str(uuid.uuid4())
    contest = Contest(
        id=contest_id,
        title=body.title,
        subtitle=body.subtitle,
        duration=body.duration,
        startsAt=datetime.fromisoformat(body.startsAt),
        userId=user_id,
        createdAt=datetime.now(timezone.utc),
        isDeleted=False,
    )
    db.add(contest)

    for ch in body.challenges:
        challenge = Challenge(
            id=str(uuid.uuid4()),
            title=ch.title,
            notionLink=ch.notionLink,
            testFile=ch.testFile,
            baseGithubUrl=ch.baseGithubUrl,
            totalTestCases=ch.totalTestCases,
            contestId=contest_id,
        )
        db.add(challenge)

    await db.commit()
    return {"message": "Contest created successfully"}


@router.delete("/delete/{contest_id}")
async def delete_contest(
    contest_id: str,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    await _assert_admin(user_id, db)

    result = await db.execute(select(Contest).where(Contest.id == contest_id))
    contest = result.scalar_one_or_none()

    if not contest:
        raise HTTPException(status_code=404, detail="contest not found")
    if contest.userId != user_id:
        raise HTTPException(status_code=400, detail="you did not create this contest")

    contest.isDeleted = True
    await db.commit()
    return {"message": "contest deleted successfully"}


@router.get("/update/{contest_id}")
async def get_contest_for_update(
    contest_id: str,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    await _assert_admin(user_id, db)

    result = await db.execute(
        select(Contest).where(Contest.id == contest_id)
    )
    contest = result.scalar_one_or_none()
    if not contest:
        raise HTTPException(status_code=404, detail="contest not found")

    # Load challenges
    ch_result = await db.execute(
        select(Challenge).where(Challenge.contestId == contest_id)
    )
    challenges = ch_result.scalars().all()

    return {
        "contests": {
            "id": contest.id,
            "title": contest.title,
            "subtitle": contest.subtitle,
            "duration": contest.duration,
            "startsAt": contest.startsAt,
            "challenges": [
                {
                    "id": c.id,
                    "title": c.title,
                    "notionLink": c.notionLink,
                    "testFile": c.testFile,
                    "baseGithubUrl": c.baseGithubUrl,
                    "totalTestCases": c.totalTestCases,
                }
                for c in challenges
            ],
        }
    }


@router.put("/update/{contest_id}")
async def update_contest(
    contest_id: str,
    body: UpdateContestRequest,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    await _assert_admin(user_id, db)

    result = await db.execute(select(Contest).where(Contest.id == contest_id))
    contest = result.scalar_one_or_none()

    if not contest:
        raise HTTPException(status_code=404, detail="contest not found")
    if contest.userId != user_id:
        raise HTTPException(status_code=400, detail="you did not create this contest")

    if body.title is not None:
        contest.title = body.title
    if body.duration is not None:
        contest.duration = body.duration
    if body.startsAt is not None:
        contest.startsAt = datetime.fromisoformat(body.startsAt)

    await db.commit()
    return {"message": "updated contest successfully"}
