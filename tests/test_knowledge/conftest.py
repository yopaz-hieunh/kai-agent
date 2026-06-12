import pytest
import pytest_asyncio
import asyncio
from typing import AsyncGenerator
from unittest.mock import patch, MagicMock
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
import httpx
from httpx import ASGITransport

from shared.database import Base, get_db
from shared.config import settings
from app import app

@pytest_asyncio.fixture(scope="function")
async def test_async_engine():
    async_engine = create_async_engine(settings.DATABASE_URL)
    yield async_engine
    await async_engine.dispose()

@pytest.fixture(scope="function")
def test_engine():
    sync_url = settings.get_sync_database_url()
    engine = create_engine(sync_url)
    yield engine
    engine.dispose()

@pytest.fixture(scope="function")
def sync_db(test_engine):
    """Provides a synchronous database session for testing tasks/service layers."""
    connection = test_engine.connect()
    transaction = connection.begin()
    
    Session = sessionmaker(bind=connection)
    session = Session()
    
    yield session
    
    session.close()
    transaction.rollback()
    connection.close()

@pytest_asyncio.fixture(scope="function")
async def async_db(test_async_engine) -> AsyncGenerator[AsyncSession, None]:
    """Provides an async database session."""
    connection = await test_async_engine.connect()
    transaction = await connection.begin()
    
    AsyncSessionLocal = async_sessionmaker(
        bind=connection,
        class_=AsyncSession,
        expire_on_commit=False
    )
    session = AsyncSessionLocal()
    
    yield session
    
    await session.close()
    await transaction.rollback()
    await connection.close()

@pytest_asyncio.fixture(scope="function")
async def client(async_db) -> AsyncGenerator[httpx.AsyncClient, None]:
    """FastAPI AsyncClient with overridden get_db dependency."""
    async def override_get_db():
        yield async_db
        
    app.dependency_overrides[get_db] = override_get_db
    
    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as async_client:
        yield async_client
        
    app.dependency_overrides.clear()

@pytest.fixture(autouse=True)
def patch_sync_session(sync_db, request):
    """Patches SyncSessionLocal in tasks to use the same connection/transaction as test sync_db."""
    if "test_tasks" in request.node.nodeid or "test_models" in request.node.nodeid:
        class SessionContextManager:
            def __init__(self, session):
                self.session = session
            def __enter__(self):
                return self.session
            def __exit__(self, exc_type, exc_val, exc_tb):
                pass
                
        mock_factory = MagicMock(return_value=SessionContextManager(sync_db))
        with patch("rag_pipeline.tasks.SyncSessionLocal", mock_factory):
            yield
    else:
        yield
