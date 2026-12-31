"""Shared pytest fixtures for MediBridge Phase 1 backend verification."""

from collections.abc import AsyncGenerator
import os

from httpx import ASGITransport, AsyncClient
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import Settings
from app.core.database import Base, get_db, utc_now
import app.core.models_registry  # noqa: F401
from app.core.permissions import RoleCode
from app.core.rate_limit import rate_limiter
from app.core.security import hash_password
from app.main import create_app
from app.modules.auth.models import PharmacistProfile, User
from app.modules.auth.repository import AuthRepository


@pytest.fixture
async def db_session_factory() -> AsyncGenerator[async_sessionmaker[AsyncSession], None]:
    test_db_url = os.getenv("TEST_DATABASE_URL", "").strip()
    if test_db_url:
        cfg = Settings(database_url=test_db_url)
        url, connect_args = cfg.build_async_engine_config()
        engine = create_async_engine(url, connect_args=connect_args)
    else:
        engine = create_async_engine("sqlite+aiosqlite:///:memory:")

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )

    async with session_factory() as session:
        await AuthRepository(session).ensure_roles_seeded()
        await session.commit()

    yield session_factory

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest.fixture
async def client(
    db_session_factory: async_sessionmaker[AsyncSession],
) -> AsyncGenerator[AsyncClient, None]:
    rate_limiter.reset()
    app = create_app()

    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        async with db_session_factory() as session:
            try:
                yield session
            except Exception:
                await session.rollback()
                raise

    app.dependency_overrides[get_db] = override_get_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as async_client:
        yield async_client
    rate_limiter.reset()


@pytest.fixture
async def seeded_admin_credentials(
    db_session_factory: async_sessionmaker[AsyncSession],
) -> dict[str, str]:
    email = "admin.pharmacist@medibridge.app"
    phone = "+919900000001"
    password = "AdminPass123!"
    async with db_session_factory() as db:
        repo = AuthRepository(db)
        roles = await repo.ensure_roles_seeded()
        user = User(
            email=email,
            phone=phone,
            full_name="Dr. Ananya Rao",
            password_hash=hash_password(password),
            is_active=True,
            is_verified=True,
        )
        await repo.create_user(user)
        await repo.assign_role(
            user_id=user.id,
            role_id=roles[RoleCode.ADMIN_PHARMACIST.value].id,
        )
        await repo.create_pharmacist_profile(
            PharmacistProfile(
                user_id=user.id,
                registration_number="KA-PHARM-99887",
                licensing_authority="Karnataka State Pharmacy Council",
                qualification="M.Pharm",
                is_authorized_reviewer=True,
                verified_at=utc_now(),
            )
        )
        await db.commit()
    return {"email": email, "phone": phone, "password": password}
