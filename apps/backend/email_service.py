"""
Email service using the Resend Python SDK.
Replaces @repo/email/email (sendEmail, notifyUser).
"""
import os
import resend
from dotenv import load_dotenv

load_dotenv()

resend.api_key = os.getenv("RESEND_API_KEY", "")

FROM_ADDRESS = "Shikhar <shikhar@email.shikharhome.com>"


async def send_otp_email(otp: str, send_to: str) -> dict:
    try:
        resend.Emails.send({
            "from": FROM_ADDRESS,
            "to": [send_to],
            "subject": "signup OTP",
            "html": f"<strong>Thanks for signing up this is your otp: {otp}</strong>",
        })
        return {"success": True, "message": "sent email successfully"}
    except Exception as e:
        return {"success": False, "message": "error sending email"}


async def send_forgot_password_email(otp: str, send_to: str) -> dict:
    try:
        resend.Emails.send({
            "from": FROM_ADDRESS,
            "to": [send_to],
            "subject": "forgot password OTP",
            "html": f"<strong>Use this otp for logging in to your account or changing your password: {otp}</strong>",
        })
        return {"success": True, "message": "sent email successfully"}
    except Exception as e:
        return {"success": False, "message": "error sending email"}


async def notify_user(send_to: str, timestamp: str, contest_link: str) -> dict:
    """Schedule a contest-start notification email via Resend's scheduledAt."""
    try:
        resend.Emails.send({
            "from": FROM_ADDRESS,
            "to": [send_to],
            "subject": "notification about contest",
            "html": f"<strong>The contest will start in 5 minutes, please be ready <a href={contest_link}>appear for contest now</a></strong>",
            "scheduled_at": timestamp,
        })
        return {"success": True, "message": "sent scheduled successfully"}
    except Exception as e:
        return {"success": False, "message": "error sending email"}
