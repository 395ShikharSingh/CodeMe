"""
Pydantic v2 schemas — request bodies and response models.
Replaces @repo/common zodTypes and TypeScript interfaces.
"""
from pydantic import BaseModel, EmailStr, field_validator
from typing import Optional, List
from datetime import datetime


# ─── Auth ────────────────────────────────────────────────────────────────────

class SignupRequest(BaseModel):
    username: str
    email: EmailStr
    password: str

    @field_validator("username")
    @classmethod
    def username_length(cls, v: str) -> str:
        v = v.strip()
        if not (3 <= len(v) <= 25):
            raise ValueError("username must be between 3 and 25 characters")
        return v

    @field_validator("password")
    @classmethod
    def password_length(cls, v: str) -> str:
        v = v.strip()
        if not (5 <= len(v) <= 15):
            raise ValueError("password must be between 5 and 15 characters")
        return v


class SigninRequest(BaseModel):
    email: EmailStr
    password: str

    @field_validator("password")
    @classmethod
    def password_length(cls, v: str) -> str:
        v = v.strip()
        if not (5 <= len(v) <= 15):
            raise ValueError("password must be between 5 and 15 characters")
        return v


class OtpRequest(BaseModel):
    otp: str


# ─── Contest ──────────────────────────────────────────────────────────────────

class ChallengeCreate(BaseModel):
    title: str
    notionLink: str
    testFile: str
    baseGithubUrl: str
    totalTestCases: int


class CreateContestRequest(BaseModel):
    title: str
    subtitle: Optional[str] = None
    duration: int  # seconds
    startsAt: str  # ISO string
    challenges: List[ChallengeCreate]


class UpdateChallengeRequest(BaseModel):
    title: Optional[str] = None
    notionLink: Optional[str] = None
    testFile: Optional[str] = None
    baseGithubUrl: Optional[str] = None
    totalTestCases: Optional[int] = None


class UpdateContestRequest(BaseModel):
    title: Optional[str] = None
    duration: Optional[int] = None
    startsAt: Optional[str] = None
    challenges: Optional[List[ChallengeCreate]] = None


# ─── Submission ───────────────────────────────────────────────────────────────

class ConfirmSubmissionRequest(BaseModel):
    submissionToken: str


# ─── Generic ─────────────────────────────────────────────────────────────────

class MessageResponse(BaseModel):
    message: str
