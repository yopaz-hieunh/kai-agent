from sqlalchemy import create_engine
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.orm import declarative_base, sessionmaker

from shared.config import settings

# ── Async engine (for FastAPI) ──────────────────────────────────────
engine = create_async_engine(
    settings.DATABASE_URL,
    echo=False,
    future=True
)

async_session_factory = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False
)

# ── Sync engine (for Celery workers) ───────────────────────────────
sync_database_url = settings.get_sync_database_url()
sync_engine = create_engine(sync_database_url, echo=False, future=True)
SyncSessionLocal = sessionmaker(bind=sync_engine, autocommit=False, autoflush=False)

# ── Declarative base ───────────────────────────────────────────────
Base = declarative_base()


# ── FastAPI dependency injection ───────────────────────────────────
async def get_db():
    async with async_session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()
