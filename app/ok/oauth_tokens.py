from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import IdentityProvider, UserIdentity


def _oauth_blob(raw_profile: dict[str, Any] | None) -> dict[str, Any]:
    if not raw_profile:
        return {}
    oauth = raw_profile.get("oauth")
    return oauth if isinstance(oauth, dict) else {}


async def get_user_oauth_token(session: AsyncSession, *, ok_user_id: str) -> str | None:
    identity = await _get_identity(session, ok_user_id=ok_user_id)
    if not identity:
        return None
    oauth = _oauth_blob(identity.raw_profile)
    token = oauth.get("access_token")
    return str(token) if token else None


async def save_user_oauth_token(
    session: AsyncSession,
    *,
    ok_user_id: str,
    access_token: str,
    expires_in: int | None = None,
) -> None:
    identity = await _get_identity(session, ok_user_id=ok_user_id)
    if not identity:
        return

    profile = dict(identity.raw_profile or {})
    oauth = _oauth_blob(profile)
    oauth["access_token"] = access_token
    oauth["updated_at"] = datetime.now(timezone.utc).isoformat()
    if expires_in:
        oauth["expires_in"] = expires_in
    profile["oauth"] = oauth
    identity.raw_profile = profile
    await session.flush()


async def _get_identity(session: AsyncSession, *, ok_user_id: str) -> UserIdentity | None:
    result = await session.execute(
        select(UserIdentity).where(
            UserIdentity.provider == IdentityProvider.OK.value,
            UserIdentity.provider_user_id == ok_user_id,
        )
    )
    return result.scalar_one_or_none()
