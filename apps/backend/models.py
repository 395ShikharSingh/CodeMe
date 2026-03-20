"""
SQLAlchemy ORM models — mirrors the Prisma schema exactly.
Tables already exist; we only read/write them.
"""
from sqlalchemy import (
    Column, String, Boolean, Integer, DateTime, ForeignKey, Enum as SAEnum, UniqueConstraint
)
from sqlalchemy.orm import relationship
from database import Base
import enum


class ContestStatus(str, enum.Enum):
    RUNNING = "RUNNING"
    ENDED = "ENDED"


class User(Base):
    __tablename__ = "User"

    id = Column(String, primary_key=True)
    username = Column(String, nullable=False)
    email = Column(String, nullable=False)
    password = Column(String, nullable=False)
    imageUrl = Column(String, nullable=True)
    isVerified = Column(Boolean, default=False)
    otp = Column(String, nullable=False)
    otpExpiry = Column(DateTime(timezone=True), nullable=False)
    isAdmin = Column(Boolean, default=False)

    contestResults = relationship("ContestResult", back_populates="user")
    challengeResults = relationship("ChallengeResult", back_populates="user")
    contests = relationship("Contest", back_populates="user")


class Contest(Base):
    __tablename__ = "Contest"

    id = Column(String, primary_key=True)
    title = Column(String, nullable=False)
    subtitle = Column(String, nullable=True)
    duration = Column(Integer, nullable=False)  # seconds
    isDeleted = Column(Boolean, default=False)
    startsAt = Column(DateTime(timezone=True), nullable=False)
    createdAt = Column(DateTime(timezone=True), nullable=False)
    updatedAt = Column(DateTime(timezone=True), nullable=True)
    userId = Column(String, ForeignKey("User.id"), nullable=False)

    user = relationship("User", back_populates="contests")
    challenges = relationship("Challenge", back_populates="contest")
    contestResult = relationship("ContestResult", back_populates="contest", uselist=False)


class Challenge(Base):
    __tablename__ = "Challenge"

    id = Column(String, primary_key=True)
    title = Column(String, nullable=False)
    notionLink = Column(String, nullable=False)
    testFile = Column(String, nullable=False)
    baseGithubUrl = Column(String, nullable=False)
    totalTestCases = Column(Integer, nullable=False)
    contestId = Column(String, ForeignKey("Contest.id"), nullable=False)

    contest = relationship("Contest", back_populates="challenges")
    challengeResult = relationship("ChallengeResult", back_populates="challenge", uselist=False)


class ContestResult(Base):
    __tablename__ = "ContestResult"

    id = Column(String, primary_key=True)
    status = Column(SAEnum(ContestStatus, name="ContestStatus"), nullable=False)
    score = Column(Integer, default=0)
    penalty = Column(Integer, default=0)
    contestId = Column(String, ForeignKey("Contest.id"), unique=True, nullable=False)
    userId = Column(String, ForeignKey("User.id"), nullable=False)

    contest = relationship("Contest", back_populates="contestResult")
    user = relationship("User", back_populates="contestResults")
    challengeResult = relationship("ChallengeResult", back_populates="contestResult")

    __table_args__ = (UniqueConstraint("userId", "contestId", name="ContestResult_userId_contestId_key"),)


class ChallengeResult(Base):
    __tablename__ = "ChallengeResult"

    id = Column(String, primary_key=True)
    score = Column(Integer, nullable=False)
    penalty = Column(Integer, nullable=False)
    duration = Column(Integer, nullable=False)
    numberOfFailBefore1stAC = Column(Integer, nullable=False)
    timeOf1stAcSinceContestStart = Column(Integer, nullable=True)
    contestResultId = Column(String, ForeignKey("ContestResult.id"), nullable=False)
    challengeId = Column(String, ForeignKey("Challenge.id"), unique=True, nullable=False)
    userId = Column(String, ForeignKey("User.id"), nullable=False)

    contestResult = relationship("ContestResult", back_populates="challengeResult")
    challenge = relationship("Challenge", back_populates="challengeResult")
    user = relationship("User", back_populates="challengeResults")


class SubmissionSession(Base):
    __tablename__ = "SubmissionSession"

    id = Column(String, primary_key=True)
    token = Column(String, unique=True, nullable=False)
    userId = Column(String, nullable=False)
    contestId = Column(String, nullable=False)
    challengeId = Column(String, nullable=False)
    status = Column(String, default="pending")  # pending | processing | completed
    createdAt = Column(DateTime(timezone=True), nullable=False)
    expiresAt = Column(DateTime(timezone=True), nullable=False)
