"""Token management routes — admin creates tokens, users validate them."""

import secrets
import uuid
from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_db
from core.models import AccessToken, TokenUsage, User

router = APIRouter()


# ── Schemas ────────────────────────────────────


class TokenCreateRequest(BaseModel):
    """Create new access tokens."""
    count: int = Field(default=1, ge=1, le=100, description="How many tokens to generate")
    label: str | None = Field(default=None, max_length=255, description="Note for admin")
    max_uses: int | None = Field(default=None, ge=1, description="NULL = unlimited")
    expires_in_days: int | None = Field(default=None, ge=1, description="Days until expiry, NULL = never")


class TokenResponse(BaseModel):
    id: str
    code: str
    label: str | None = None
    max_uses: int | None = None
    uses: int
    is_active: bool
    expires_at: str | None = None
    created_at: str | None = None


class TokenValidateRequest(BaseModel):
    """Validate a token for a user."""
    code: str = Field(..., min_length=6, max_length=64)
    telegram_id: int


class TokenValidateResponse(BaseModel):
    valid: bool
    token_label: str | None = None
    message: str


class TokenListResponse(BaseModel):
    items: list[TokenResponse]
    total: int


# ── Helpers ────────────────────────────────────


def _token_to_response(token: AccessToken) -> TokenResponse:
    return TokenResponse(
        id=str(token.id),
        code=token.code,
        label=token.label,
        max_uses=token.max_uses,
        uses=token.uses,
        is_active=token.is_active,
        expires_at=token.expires_at.isoformat() if token.expires_at else None,
        created_at=token.created_at.isoformat() if token.created_at else None,
    )


def _generate_token() -> str:
    """Generate a human-friendly token: prefix + random hex. Format: aicfo-X1Y2Z3A4"""
    return f"aicfo-{secrets.token_hex(4).upper()}"


# ── Routes ─────────────────────────────────────


@router.post("/admin/tokens", status_code=status.HTTP_201_CREATED)
async def create_tokens(
    body: TokenCreateRequest,
    db: AsyncSession = Depends(get_db),
) -> list[TokenResponse]:
    """Admin: create one or more access tokens."""
    tokens = []
    now = datetime.now(timezone.utc)

    for _ in range(body.count):
        while True:
            code = _generate_token()
            # Check uniqueness
            exists = await db.execute(
                select(AccessToken).where(AccessToken.code == code)
            )
            if not exists.scalar_one_or_none():
                break

        token = AccessToken(
            code=code,
            label=body.label,
            max_uses=body.max_uses,
            is_active=True,
            expires_at=(
                datetime.fromtimestamp(now.timestamp() + body.expires_in_days * 86400, tz=timezone.utc)
                if body.expires_in_days else None
            ),
        )
        db.add(token)
        tokens.append(token)

    await db.flush()
    for t in tokens:
        await db.refresh(t)

    return [_token_to_response(t) for t in tokens]


@router.get("/admin/tokens", response_model=TokenListResponse)
async def list_tokens(
    include_inactive: bool = Query(default=False),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Admin: list all tokens."""
    query = select(AccessToken)
    count_query = select(func.count(AccessToken.id))

    if not include_inactive:
        query = query.where(AccessToken.is_active == True)
        count_query = count_query.where(AccessToken.is_active == True)

    query = query.order_by(AccessToken.created_at.desc())

    result = await db.execute(query)
    tokens = result.scalars().all()

    count_result = await db.execute(count_query)
    total = count_result.scalar() or 0

    return {
        "items": [_token_to_response(t) for t in tokens],
        "total": total,
    }


@router.delete("/admin/tokens/{token_id}")
async def revoke_token(
    token_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Admin: revoke (deactivate) a token."""
    result = await db.execute(
        select(AccessToken).where(AccessToken.id == token_id)
    )
    token = result.scalar_one_or_none()
    if not token:
        raise HTTPException(status_code=404, detail="Token not found")

    token.is_active = False
    await db.flush()

    return {"status": "revoked", "token_id": str(token_id), "code": token.code}


@router.post("/auth/validate-token")
async def validate_token(
    body: TokenValidateRequest,
    db: AsyncSession = Depends(get_db),
) -> TokenValidateResponse:
    """Validate a token and assign it to a user if valid."""
    # Find token (case-insensitive)
    result = await db.execute(
        select(AccessToken).where(func.lower(AccessToken.code) == body.code.strip().lower())
    )
    token = result.scalar_one_or_none()

    if not token:
        return TokenValidateResponse(valid=False, message="❌ Неверный токен. Проверьте код и попробуйте снова.")

    if not token.is_active:
        return TokenValidateResponse(valid=False, message="❌ Токен отозван. Обратитесь к администратору.")

    if token.expires_at and token.expires_at < datetime.now(timezone.utc):
        return TokenValidateResponse(valid=False, message="❌ Срок действия токена истёк.")

    if token.max_uses is not None and token.uses >= token.max_uses:
        return TokenValidateResponse(valid=False, message="❌ Токен уже использован максимальное количество раз.")

    # Find user
    user_result = await db.execute(
        select(User).where(User.telegram_id == body.telegram_id)
    )
    user = user_result.scalar_one_or_none()

    if not user:
        return TokenValidateResponse(valid=False, message="❌ Пользователь не найден. Напишите /start сначала.")

    # Check if user already used this token
    usage_result = await db.execute(
        select(TokenUsage).where(
            TokenUsage.token_id == token.id,
            TokenUsage.user_id == user.id,
        )
    )
    if usage_result.scalar_one_or_none():
        # Token already used by this user — allow (already activated)
        return TokenValidateResponse(valid=True, token_label=token.label, message="✅ Доступ уже активирован.")

    # ✅ Valid — record usage
    usage = TokenUsage(token_id=token.id, user_id=user.id)
    db.add(usage)
    token.uses += 1
    await db.flush()

    return TokenValidateResponse(valid=True, token_label=token.label, message="✅ Токен принят! Доступ активирован.")
