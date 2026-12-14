from collections.abc import AsyncIterator
from typing import Annotated
from fastapi import Depends

from sqlalchemy.ext.asyncio import(
    AsyncSession,
    async_sessionmaker,
    create_async_engine
)

from app.config import settings


config = settings()

DATABASE_URL = config.database_url

if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL is missing from .env")

# Convert PostgreSQL URL to asyncpg format if necessary
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace(
        "postgres://",
        "postgresql+asyncpg://",
        1,
    )

elif DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace(
        "postgresql://",
        "postgresql+asyncpg://",
        1,
    )

engine = create_async_engine(
    DATABASE_URL,
    echo = False,
    pool_size = 5,
    max_overflow = 10,
    pool_pre_ping = True
)   


SessionLocal = async_sessionmaker(
    bind = engine,
    class_ = AsyncSession,
    expire_on_commit = False
) 

async def get_session() -> AsyncIterator[AsyncSession]:
    async with SessionLocal() as session:
        try:
            yield session
            await session.commit()
        finally:
            await session.rollback()
            raise
        
SessionDep = Annotated[AsyncSession, Depends(get_session)]

async def close_db() -> None:
    await engine.dispose()
                