import asyncio
from app.db import engine
from app.models import Base

async def init_db() -> None:
    """Initialize the database and create all registered tables."""
    
    print("Initializing Kairo database...")
    
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    
    print("Database initialization completed!")

async def main() -> None:
    try:
        await init_db()
    finally:
        await engine.dispose()
        
if __name__ == "__main__":
    asyncio.run(main())              