"""
Submission router — S3 presigned URLs and submission confirmation.
Replaces apps/backend/src/routes/submitRouter.ts.
"""
import json
import uuid
from datetime import datetime, timedelta, timezone

import boto3
from botocore.config import Config
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from auth import get_current_user_id
from database import get_db
from models import Challenge, ChallengeResult, Contest, ContestResult, SubmissionSession
from redis_client import pubsub_client, redis_client
from schemas import ConfirmSubmissionRequest

router = APIRouter(prefix="/api/submissions", tags=["submissions"])

REDIS_QUEUE_NAME = "submission_queue"
S3_BUCKET = "shikharsdevforces"
S3_REGION = "ap-south-1"


def _get_s3_client():
    return boto3.client("s3", region_name=S3_REGION)


@router.get("/preSignedUrl/{challenge_id}")
async def get_presigned_url(
    challenge_id: str,
    contestId: str | None = Query(default=None),
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    submission_token = str(uuid.uuid4())
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=10)

    if contestId:
        session = SubmissionSession(
            id=str(uuid.uuid4()),
            token=submission_token,
            userId=user_id,
            contestId=contestId,
            challengeId=challenge_id,
            status="pending",
            createdAt=datetime.now(timezone.utc),
            expiresAt=expires_at,
        )
        db.add(session)
        await db.commit()

    s3 = _get_s3_client()
    presigned = s3.generate_presigned_post(
        Bucket=S3_BUCKET,
        Key=f"{user_id}-challenge-{challenge_id}",
        Conditions=[["content-length-range", 0, 50 * 1024 * 1024]],
        ExpiresIn=3600,
    )

    return {
        "preSignedUrl": presigned["url"],
        "fields": presigned["fields"],
        "submissionToken": submission_token,
    }


async def _check_or_create_contest_result(contest_id: str, user_id: str, db: AsyncSession) -> str:
    result = await db.execute(
        select(ContestResult).where(
            ContestResult.userId == user_id,
            ContestResult.contestId == contest_id,
        )
    )
    existing = result.scalar_one_or_none()
    if existing:
        return existing.id

    new_result = ContestResult(
        id=str(uuid.uuid4()),
        status="RUNNING",
        contestId=contest_id,
        userId=user_id,
    )
    db.add(new_result)
    await db.commit()
    await db.refresh(new_result)
    return new_result.id


@router.post("/submit/confirm/{contest_id}/{challenge_id}")
async def confirm_submission(
    contest_id: str,
    challenge_id: str,
    body: ConfirmSubmissionRequest,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    now = datetime.now(timezone.utc)

    # Validate session
    result = await db.execute(
        select(SubmissionSession).where(
            SubmissionSession.token == body.submissionToken,
            SubmissionSession.userId == user_id,
            SubmissionSession.contestId == contest_id,
            SubmissionSession.challengeId == challenge_id,
            SubmissionSession.status == "pending",
        )
    )
    session = result.scalar_one_or_none()

    if not session:
        raise HTTPException(status_code=404, detail="Invalid or expired submission token")

    expires_at = session.expiresAt
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if now > expires_at:
        raise HTTPException(status_code=404, detail="Invalid or expired submission token")

    session.status = "processing"
    await db.commit()

    unique_id = body.submissionToken

    # Get contest start time for penalty calc
    contest_result_row = await db.execute(
        select(Contest.startsAt).where(Contest.id == contest_id)
    )
    contest_starts_at = contest_result_row.scalar_one_or_none()

    contest_result_id = await _check_or_create_contest_result(contest_id, user_id, db)

    payload = {
        "id": unique_id,
        "challengeId": challenge_id,
        "url": f"https://{S3_BUCKET}.s3.{S3_REGION}.amazonaws.com/{user_id}-challenge-{challenge_id}",
    }

    # Subscribe in background to process result when worker publishes it
    import asyncio

    async def _listen_for_result():
        ps = pubsub_client.pubsub()
        await ps.subscribe(unique_id)
        try:
            async for message in ps.listen():
                if message["type"] != "message":
                    continue
                parsed = json.loads(message["data"])
                if parsed.get("type") == "result":
                    inner = json.loads(parsed["data"]["message"])
                    passed = inner.get("passed", 0)
                    total = inner.get("total", 0)
                    failed = inner.get("failed", 0)

                    async with db.__class__(bind=db.get_bind()) as new_session:  # type: ignore
                        await _calculate_score(
                            passed, total, failed,
                            contest_result_id, user_id, challenge_id, contest_starts_at,
                            new_session,
                        )
                        # Update leaderboard
                        score_sum = await _get_score_sum(user_id, contest_result_id, new_session)
                        score_val = (score_sum["score"] or 0) - (score_sum["penalty"] or 0) / 1000
                        await redis_client.zadd(f"contest_leaderboard_{contest_id}", {user_id: score_val})
                        await redis_client.hset(
                            f"contest_leaderboard_{contest_id}_userId_{user_id}",
                            mapping={"penalty": score_sum["penalty"] or 0},
                        )
                        # Mark session completed
                        sess_r = await new_session.execute(
                            select(SubmissionSession).where(SubmissionSession.id == session.id)
                        )
                        s = sess_r.scalar_one_or_none()
                        if s:
                            s.status = "completed"
                        await new_session.commit()

                    await ps.unsubscribe(unique_id)
                    break
        except Exception as e:
            print(f"Error processing result: {e}")
        finally:
            await ps.close()

    asyncio.create_task(_listen_for_result())

    await redis_client.lpush(REDIS_QUEUE_NAME, json.dumps(payload))

    return {"message": "Submission queued", "submissionToken": unique_id}


async def _get_score_sum(user_id: str, contest_result_id: str, db: AsyncSession) -> dict:
    from sqlalchemy import func as sqlfunc
    result = await db.execute(
        select(
            sqlfunc.sum(ChallengeResult.score).label("score"),
            sqlfunc.sum(ChallengeResult.penalty).label("penalty"),
        ).where(
            ChallengeResult.userId == user_id,
            ChallengeResult.contestResultId == contest_result_id,
        )
    )
    row = result.one()
    return {"score": row.score or 0, "penalty": row.penalty or 0}


async def _calculate_score(
    passed: int,
    total: int,
    failed: int,
    contest_result_id: str,
    user_id: str,
    challenge_id: str,
    starts_at,
    db: AsyncSession,
):
    from sqlalchemy.dialects.postgresql import insert as pg_insert

    now = datetime.now(timezone.utc)
    if starts_at and starts_at.tzinfo is None:
        starts_at = starts_at.replace(tzinfo=timezone.utc)

    time_taken_s = int((now - starts_at).total_seconds()) if starts_at else 0
    time_taken_m = time_taken_s // 60

    existing = await db.execute(
        select(ChallengeResult).where(
            ChallengeResult.userId == user_id,
            ChallengeResult.challengeId == challenge_id,
        )
    )
    existing_row = existing.scalar_one_or_none()
    fail_count = existing_row.numberOfFailBefore1stAC if existing_row else 0

    if passed == total:
        penalty = (fail_count * 20) + time_taken_m
        if existing_row:
            existing_row.score = passed
            existing_row.penalty = penalty
            existing_row.duration = time_taken_s
            existing_row.timeOf1stAcSinceContestStart = time_taken_s
            existing_row.contestResultId = contest_result_id
        else:
            db.add(ChallengeResult(
                id=str(uuid.uuid4()),
                score=passed,
                penalty=time_taken_m,
                duration=time_taken_s,
                numberOfFailBefore1stAC=0,
                timeOf1stAcSinceContestStart=time_taken_s,
                contestResultId=contest_result_id,
                challengeId=challenge_id,
                userId=user_id,
            ))
    else:
        penalty = (fail_count + 1) * 20
        if existing_row:
            existing_row.score = passed
            existing_row.penalty = penalty
            existing_row.duration = time_taken_s
            existing_row.numberOfFailBefore1stAC = fail_count + 1
            existing_row.contestResultId = contest_result_id
        else:
            db.add(ChallengeResult(
                id=str(uuid.uuid4()),
                score=passed,
                penalty=time_taken_m,
                duration=time_taken_s,
                numberOfFailBefore1stAC=1,
                contestResultId=contest_result_id,
                challengeId=challenge_id,
                userId=user_id,
            ))

    await db.commit()
