import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import asyncio
from sqlalchemy import select
from shared.database import async_session_factory
from rag_pipeline.models import ChildChunk

async def check():
    async with async_session_factory() as db:
        stmt = select(ChildChunk).order_by(ChildChunk.created_at.desc()).limit(10)
        res = await db.execute(stmt)
        chunks = res.scalars().all()
        print(f"Total chunks retrieved: {len(chunks)}")
        for idx, c in enumerate(chunks):
            print(f"Chunk #{idx}: ID={c.id}, parent_id={c.parent_chunk_id}")
            print(f"  token_count={c.token_count} (type: {type(c.token_count)})")
            print(f"  embedding_cost={c.embedding_cost} (type: {type(c.embedding_cost)})")
            print(f"  content={c.content[:50]}...")

if __name__ == "__main__":
    asyncio.run(check())
