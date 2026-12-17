import uuid

from sqlalchemy import select

from app.models import ChatMessage
from app.db import SessionDep
from app.config import settings


async def history(
    session: SessionDep, tenant: str, conversation_id: uuid.UUID
):
    limit = settings().memory_turns * 2
    stmt = (
        select(ChatMessage).
        where(ChatMessage.tenant_id == tenant, ChatMessage.conversation_id == conversation_id).
        order_by(ChatMessage.id.desc()).
        limit(limit)
    )
    result = await session.execute(stmt)
    return result.scalars().all()[::-1]


async def save_turns(
    session: SessionDep, tenant: str, conversation_id: uuid.UUID, question: str, response: str,
):
    session.add_all([
        ChatMessage(
            tenant_id = tenant,
            conversation_id = conversation_id,
            role = "user",
            content = question,
        ),
        ChatMessage(
            tenant_id = tenant,
            conversation_id = conversation_id,
            role = "assistant",
            content = question,
        )
    ])
    

async def list_messages(
    session: SessionDep, tenant: str, conversation_id: uuid.UUID
):
    stmt = (
        select(ChatMessage).
        where(ChatMessage.tenant_id == tenant, ChatMessage.conversation_id == conversation_id).
        order_by(ChatMessage.id.asc()). 
        limit(100)
    )    
    result = await session.execute(stmt)
    return result.scalars.all()