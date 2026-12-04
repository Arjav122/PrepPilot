"""Passwords, JWTs, refresh-token rotation and password-reset tokens."""

import asyncio
import hashlib
import logging
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from typing import Literal
from uuid import UUID, uuid4

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models import PasswordReset, RefreshToken, User

logger = logging.getLogger(__name__)

ALGORITHM = "HS256"
RESET_TOKEN_MINUTES = 30
TokenType = Literal["access", "refresh", "reset"]

# OWASP's minimum for argon2id. The library default uses 64 MB per hash, so a few logins at the
# same time could exhaust a 512 MB server.
hasher = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)


class AuthError(Exception):
    """Login or token problem. Shown to the client as a 401."""


# --- Passwords (run in a thread, because hashing would block the event loop) ---


async def hash_password(password: str) -> str:
    return await asyncio.to_thread(hasher.hash, password)


async def verify_password(password_hash: str, password: str) -> bool:
    try:
        return await asyncio.to_thread(hasher.verify, password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


@lru_cache
def dummy_hash() -> str:
    return hasher.hash("no-such-user")


async def authenticate(db: AsyncSession, email: str, password: str) -> User:
    """Return the user, or raise the same error whatever was wrong."""
    user = await db.scalar(select(User).where(User.email == email))
    # An unknown email still costs one check, so response time does not reveal who has an account.
    password_hash = user.password_hash if user else await asyncio.to_thread(dummy_hash)
    correct = await verify_password(password_hash, password)
    if user is None or not correct or not user.is_active:
        raise AuthError("Incorrect email or password")
    return user


# --- JWTs ---


def _create_token(user_id: UUID, token_type: TokenType, lifetime: timedelta) -> tuple[str, UUID]:
    jti = uuid4()
    claims = {
        "sub": str(user_id),
        "type": token_type,
        "jti": str(jti),
        "exp": datetime.now(UTC) + lifetime,
    }
    secret = get_settings().jwt_secret.get_secret_value()
    return jwt.encode(claims, secret, algorithm=ALGORITHM), jti


def decode_token(token: str, expected: TokenType) -> tuple[UUID, UUID]:
    """Check signature, expiry and type. Returns (user id, token id)."""
    try:
        claims = jwt.decode(
            token,
            get_settings().jwt_secret.get_secret_value(),
            algorithms=[ALGORITHM],  # pinned: never trust the algorithm named in the token
            options={"require": ["sub", "type", "jti", "exp"]},
        )
        if claims["type"] != expected:
            raise AuthError("Invalid or expired token")
        return UUID(claims["sub"]), UUID(claims["jti"])
    except (jwt.InvalidTokenError, ValueError) as error:
        raise AuthError("Invalid or expired token") from error


# --- Sessions: one short access token plus one single-use refresh token ---


async def issue_tokens(db: AsyncSession, user_id: UUID) -> tuple[str, str]:
    """Create an access and a refresh token. The caller commits."""
    settings = get_settings()
    access, _ = _create_token(user_id, "access", timedelta(minutes=settings.access_token_minutes))
    lifetime = timedelta(days=settings.refresh_token_days)
    refresh, jti = _create_token(user_id, "refresh", lifetime)
    db.add(RefreshToken(jti=jti, user_id=user_id, expires_at=datetime.now(UTC) + lifetime))
    return access, refresh


async def rotate_refresh_token(db: AsyncSession, token: str) -> tuple[str, str]:
    """Swap a refresh token for a new pair. Using an old one again ends every session."""
    user_id, jti = decode_token(token, "refresh")
    # The row lock makes two simultaneous refreshes run one after the other.
    stored = await db.scalar(select(RefreshToken).where(RefreshToken.jti == jti).with_for_update())
    if stored is None:
        raise AuthError("Invalid or expired token")
    if stored.revoked_at is not None:
        logger.warning("revoked refresh token used again, ending all sessions of the user")
        await revoke_all_sessions(db, user_id)
        await db.commit()
        raise AuthError("Invalid or expired token")
    user = await db.get(User, user_id)
    if user is None or not user.is_active:
        raise AuthError("Invalid or expired token")
    stored.revoked_at = datetime.now(UTC)
    tokens = await issue_tokens(db, user_id)
    await db.commit()
    return tokens


async def revoke_refresh_token(db: AsyncSession, token: str) -> None:
    """Log out. An invalid token is already logged out, so it is not an error."""
    try:
        _, jti = decode_token(token, "refresh")
    except AuthError:
        return
    await db.execute(
        update(RefreshToken)
        .where(RefreshToken.jti == jti, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )
    await db.commit()


async def revoke_all_sessions(db: AsyncSession, user_id: UUID) -> None:
    """End every session of a user. The caller commits."""
    await db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )


# --- Password reset ---


def _fingerprint(token: str) -> str:
    """Only this is stored, so a leaked database does not contain usable reset links."""
    return hashlib.sha256(token.encode()).hexdigest()


async def create_reset_token(db: AsyncSession, user_id: UUID) -> str:
    lifetime = timedelta(minutes=RESET_TOKEN_MINUTES)
    token, _ = _create_token(user_id, "reset", lifetime)
    db.add(
        PasswordReset(
            user_id=user_id,
            token_hash=_fingerprint(token),
            expires_at=datetime.now(UTC) + lifetime,
        )
    )
    await db.commit()
    return token


async def reset_password(db: AsyncSession, token: str, new_password: str) -> None:
    """Set a new password once. Cancels other reset links and ends every session."""
    user_id, _ = decode_token(token, "reset")
    # Locking the user, not the link, also serialises two different links of the same user.
    user = await db.scalar(select(User).where(User.id == user_id).with_for_update())
    stored = await db.scalar(
        select(PasswordReset).where(PasswordReset.token_hash == _fingerprint(token))
    )
    if stored is None or stored.used_at is not None or user is None or not user.is_active:
        raise AuthError("Invalid or expired token")
    user.password_hash = await hash_password(new_password)
    await db.execute(
        update(PasswordReset)
        .where(PasswordReset.user_id == user_id, PasswordReset.used_at.is_(None))
        .values(used_at=datetime.now(UTC))
    )
    await revoke_all_sessions(db, user_id)
    await db.commit()
