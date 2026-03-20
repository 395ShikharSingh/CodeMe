"""
Auth router — signup, signin, OTP verification, /me.
Replaces apps/backend/src/routes/authRouter.ts.
"""
import random
from datetime import datetime, timedelta, timezone

import bcrypt
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from auth import create_token, get_current_user_id
from database import get_db
from email_service import send_otp_email
from models import User
from schemas import OtpRequest, SigninRequest, SignupRequest

import uuid

router = APIRouter(prefix="/api/auth", tags=["auth"])

ADMIN_EMAILS = {"shikhar@gmail.com"}


def _generate_otp() -> str:
    return str(random.randint(100000, 999999))


@router.post("/signup")
async def signup(body: SignupRequest, db: AsyncSession = Depends(get_db)):
    hashed = bcrypt.hashpw(body.password.strip().encode(), bcrypt.gensalt(10)).decode()

    # Check duplicate
    existing = await db.execute(select(User).where(User.email == body.email))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=403, detail="user already exists")

    otp = _generate_otp()
    otp_expiry = datetime.now(timezone.utc) + timedelta(minutes=1)

    user = User(
        id=str(uuid.uuid4()),
        email=body.email,
        username=body.username.strip(),
        password=hashed,
        otp=otp,
        otpExpiry=otp_expiry,
        isAdmin=(body.email in ADMIN_EMAILS),
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)

    response = await send_otp_email(otp, body.email)
    if not response.get("success"):
        raise HTTPException(status_code=403, detail=response)

    return {"message": "Email sent , please verify with otp", "userId": user.id}


@router.post("/signin")
async def signin(body: SigninRequest, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(User).where(User.email == body.email))
    user = result.scalar_one_or_none()

    if not user:
        raise HTTPException(status_code=404, detail="user doesn't exist")

    if not bcrypt.checkpw(body.password.strip().encode(), user.password.encode()):
        raise HTTPException(status_code=403, detail="invalid password")

    token = create_token(user.id)
    return {"message": "signin successful", "token": token}


@router.post("/verify-otp/{user_id}")
async def verify_otp(user_id: str, body: OtpRequest, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()

    if not user:
        raise HTTPException(status_code=404, detail="user not found")

    if user.otp != body.otp:
        raise HTTPException(status_code=403, detail="wrong otp")

    now = datetime.now(timezone.utc)
    otp_expiry = user.otpExpiry
    if otp_expiry.tzinfo is None:
        otp_expiry = otp_expiry.replace(tzinfo=timezone.utc)

    if now > otp_expiry:
        raise HTTPException(status_code=410, detail="you are late")

    user.isVerified = True
    await db.commit()

    token = create_token(user.id)
    return {"message": "correct otp", "token": token}


@router.get("/me")
async def get_me(
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()

    if not user:
        raise HTTPException(status_code=404, detail="user not found")

    return {
        "isAdmin": user.isAdmin,
        "username": user.username,
        "email": user.email,
        "imageUrl": user.imageUrl,
    }
