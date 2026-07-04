from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import IdentityProvider, User, UserIdentity


async def get_user_by_id(session: AsyncSession, user_id) -> User | None:
    return await session.get(User, user_id)


async def get_identity(
    session: AsyncSession, provider: str, provider_user_id: str
) -> UserIdentity | None:
    result = await session.execute(
        select(UserIdentity).where(
            UserIdentity.provider == provider,
            UserIdentity.provider_user_id == provider_user_id,
        )
    )
    return result.scalar_one_or_none()


async def resolve_telegram_user(
    session: AsyncSession,
    *,
    telegram_user_id: str,
    display_name: str | None = None,
    raw_profile: dict | None = None,
) -> tuple[User, bool]:
    return await resolve_platform_user(
        session,
        provider=IdentityProvider.TELEGRAM.value,
        provider_user_id=telegram_user_id,
        display_name=display_name,
        raw_profile=raw_profile,
    )


async def resolve_ok_user(
    session: AsyncSession,
    *,
    ok_user_id: str,
    display_name: str | None = None,
    raw_profile: dict | None = None,
) -> tuple[User, bool]:
    return await resolve_platform_user(
        session,
        provider=IdentityProvider.OK.value,
        provider_user_id=ok_user_id,
        display_name=display_name,
        raw_profile=raw_profile,
    )


async def resolve_vk_user(
    session: AsyncSession,
    *,
    vk_user_id: str,
    display_name: str | None = None,
    raw_profile: dict | None = None,
) -> tuple[User, bool]:
    return await resolve_platform_user(
        session,
        provider=IdentityProvider.VK.value,
        provider_user_id=vk_user_id,
        display_name=display_name,
        raw_profile=raw_profile,
    )


async def resolve_platform_user(
    session: AsyncSession,
    *,
    provider: str,
    provider_user_id: str,
    display_name: str | None = None,
    raw_profile: dict | None = None,
) -> tuple[User, bool]:
    identity = await get_identity(session, provider, provider_user_id)
    if identity:
        user = await session.get(User, identity.user_id)
        if display_name and identity.display_name != display_name:
            identity.display_name = display_name
        if raw_profile:
            identity.raw_profile = raw_profile
        await session.flush()
        assert user is not None
        return user, False

    user = User()
    session.add(user)
    await session.flush()
    identity = UserIdentity(
        user_id=user.id,
        provider=provider,
        provider_user_id=provider_user_id,
        display_name=display_name,
        raw_profile=raw_profile,
    )
    session.add(identity)
    await session.flush()
    return user, True
