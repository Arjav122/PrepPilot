from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy.exc import IntegrityError

from app import security
from app.config import get_settings
from app.deps import Db, enforce_limit, limit_by_ip
from app.models import User
from app.schemas import (
    ForgotPasswordRequest,
    LoginRequest,
    Message,
    RefreshRequest,
    RegisterRequest,
    ResetPasswordRequest,
    TokenPair,
)
from app.services import demo
from app.services.mail import send_password_reset

router = APIRouter(prefix="/auth", tags=["auth"])


def token_pair(tokens: tuple[str, str]) -> TokenPair:
    return TokenPair(access_token=tokens[0], refresh_token=tokens[1])


@router.post(
    "/register",
    status_code=201,
    dependencies=[Depends(limit_by_ip("register", "rate_limit_register"))],
)
async def register(body: RegisterRequest, db: Db) -> TokenPair:
    """Create an account and log in."""
    user = User(
        email=body.email,
        full_name=body.full_name,
        password_hash=await security.hash_password(body.password),
        is_approved=not get_settings().new_users_need_approval,
    )
    db.add(user)
    try:
        await db.flush()
    except IntegrityError as error:  # the unique constraint also settles two racing requests
        raise HTTPException(409, "An account with this email already exists") from error
    tokens = await security.issue_tokens(db, user.id)
    await db.commit()
    return token_pair(tokens)


@router.post(
    "/demo", status_code=201, dependencies=[Depends(limit_by_ip("demo", "rate_limit_demo"))]
)
async def start_demo(db: Db) -> TokenPair:
    """Log in to a new temporary account with sample data."""
    user = await demo.create_account(db)
    tokens = await security.issue_tokens(db, user.id)
    await db.commit()
    return token_pair(tokens)


@router.post("/login", dependencies=[Depends(limit_by_ip("login-ip", "rate_limit_login_ip"))])
async def login(body: LoginRequest, db: Db) -> TokenPair:
    await enforce_limit(get_settings().rate_limit_login_email, "login-email", body.email)
    user = await security.authenticate(db, body.email, body.password)
    tokens = await security.issue_tokens(db, user.id)
    await db.commit()
    return token_pair(tokens)


@router.post("/refresh")
async def refresh(body: RefreshRequest, db: Db) -> TokenPair:
    """Swap a refresh token for a new pair. Each refresh token works once."""
    return token_pair(await security.rotate_refresh_token(db, body.refresh_token))


@router.post("/logout", status_code=204)
async def logout(body: RefreshRequest, db: Db) -> None:
    await security.revoke_refresh_token(db, body.refresh_token)


@router.post("/forgot-password", status_code=202)
async def forgot_password(body: ForgotPasswordRequest, tasks: BackgroundTasks) -> Message:
    """Same answer whether or not the email has an account."""
    rate = get_settings().rate_limit_forgot_password
    await enforce_limit(rate, "forgot-password", body.email)
    tasks.add_task(send_password_reset, body.email)
    return Message(detail="If this email has an account, a reset link is on its way")


@router.post("/reset-password", status_code=204)
async def reset_password(body: ResetPasswordRequest, db: Db) -> None:
    try:
        await security.reset_password(db, body.token, body.new_password)
    except security.AuthError as error:
        # 400, not 401: the client answers a 401 by refreshing its session.
        raise HTTPException(400, "This reset link is invalid or has expired") from error
