"""
Notification router.
Replaces apps/backend/src/routes/notificationRouter.ts.
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
import os

from auth import get_current_user_id
from database import get_db
from email_service import notify_user
from models import Contest, User

router = APIRouter(prefix="/api/notification", tags=["notification"])


@router.post("/notify/{contest_id}")
async def notify(
    contest_id: str,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    user_result = await db.execute(
        select(User.email).where(User.id == user_id)
    )
    email = user_result.scalar_one_or_none()
    if not email:
        raise HTTPException(status_code=404, detail="user not found")

    contest_result = await db.execute(
        select(Contest.startsAt).where(Contest.id == contest_id)
    )
    starts_at = contest_result.scalar_one_or_none()
    if not starts_at:
        raise HTTPException(status_code=404, detail="contest not found")

    domain = os.getenv("DOMAIN_NAME", "http://localhost:3000")
    contest_link = f"{domain}/contest/{contest_id}"

    ans = await notify_user(email, starts_at.isoformat(), contest_link)
    return ans
