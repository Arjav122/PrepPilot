"""Sends the password-reset email over SMTP."""

import asyncio
import logging
import smtplib
import ssl
from email.message import EmailMessage

from sqlalchemy import select

from app.config import get_settings
from app.db import SessionLocal
from app.models import User
from app.security import RESET_TOKEN_MINUTES, create_reset_token

logger = logging.getLogger(__name__)


async def send_password_reset(email: str) -> None:
    """Runs after the response is sent, so timing is the same whether or not the user exists."""
    try:
        async with SessionLocal() as db:
            user = await db.scalar(select(User).where(User.email == email, User.is_active))
            if user is None:
                return
            token = await create_reset_token(db, user.id)
        # After "#", so the browser never sends the token to a server that might log it.
        link = f"{get_settings().public_app_url}/reset#token={token}"
        body = (
            f"Hi {user.full_name},\n\n"
            f"Use this link to choose a new PrepPilot password:\n\n{link}\n\n"
            f"It works once and expires in {RESET_TOKEN_MINUTES} minutes. "
            "If you did not ask for it, you can ignore this email.\n\n"
            "PrepPilot\nYour AI co-pilot for interview prep\n"
        )
        await asyncio.to_thread(_send, email, "Reset your PrepPilot password", body)
    except Exception:
        logger.exception("could not send the password reset email")


def _send(to: str, subject: str, body: str) -> None:
    settings = get_settings()
    message = EmailMessage()
    message["From"] = settings.smtp_from
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as smtp:
        if settings.smtp_user:
            smtp.starttls(context=ssl.create_default_context())
            smtp.login(settings.smtp_user, settings.smtp_password.get_secret_value())
        smtp.send_message(message)
