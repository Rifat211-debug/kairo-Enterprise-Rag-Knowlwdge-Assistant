import asyncio
import io
import logging

from pathlib import Path
from docx import Document
from pypdf import PdfReader
from sqlalchemy import select

from app.aws import client, embed
from app.vector import upsert
from app.config import settings
from app.db import SessionLocal
from app.models import Document, AuditEvent
from app.observability import trace, initialize

initialize()

logging.basicConfig(
    level = logging.INFO,
    format = "%(asctime)s %(levelname)s %(message)s"
)

log = logging.getLogger('kairo.worker')


def parse(blob: bytes, suffix: str):
    if suffix == '.pdf':
        reader = PdfReader(io.BytesIO(blob))
        return [
            (i + 1, page.extract_text() or "")
            for i, page in enumerate(reader.pages)
        ]
        
    if suffix == '.docx':
        doc = Document(io.BytesIO(blob))
        return [
            (1, "\n".join(p.text for p in doc.paragraphs))
        ]
    return [[1, blob.decode("utf-8")]]    


def chunks(text, size = 1200, overlap = 180):
    text = " ".join(text.split())
    pos = 0
    
    while pos <= len(text):
        yield text[pos:pos + size]
        
        if pos + size >= len(text):
            break
        pos += size - overlap


@trace("process_s3_key")
async def process_s3_key(key):
    s = settings()
    
    # Step 1: Fetch document and mark it as processing
    async with SessionLocal() as session:
        statement = (
            select(Document).
            where(Document.s3_key == key). 
            with_for_update()
        ) 
        result = await session.execute(statement)  
        doc = result.scalar_one_or_none()
        
        if not doc or doc.status == 'ready':
            return 
        if doc.status not in ("pending", "failed"):
            return 
        
        doc.status = 'processing'
        
        # Save values before closing the session
        doc_id = doc.id
        tenant_id = doc.tenant_id
        title = doc.title
        owner_sub = doc.owner_sub
        allowed_groups = doc.allowed_groups
        current_version = doc.current_version 
        
        await session.commit()
        
    try:
        # Step 2: Download document from S3
        obj = await asyncio.to_thread(
            lambda: client("s3").get_object(
                Bucket = s.s3_bucket,
                Key = key,
                )
            ) 
        
        if obj["ContentLength"] > s.max_upload_bytes:
            raise ValueError("Upload too large") 
        
        blob = await asyncio.to_thread(
            obj["Body"].read,
            s.max_upload_bytes + 1,
            )
        
        if len(blob) > s.max_upload_bytes:
            raise ValueError("Upload too large")
        
        suffix = Path(key).suffix.lower()
        if suffix == ".pdf" and not blob.startswith(b"%PDF"):
            raise ValueError("Invalid PDF")
        
        # Step 3: Parse and split document
        pages = parse(blob, suffix)
        parts = [
            (page, part) for page, text in pages
            for part in chunks(text)
        ] 
        if not parts:
            raise ValueError("No extractable text; scanned PDFs need Textract OCR")  
        
        # Step 4: Generate embeddings
        vectors = []
        for i, (page, part) in enumerate(parts):
            embedding = await asyncio.to_thread(embed, part)
            vectors.append({
                "id": f"{doc_id}:{current_version}:{i}",
                "values": embedding,
                "metadata": {
                    "document_id": str(doc_id),
                    "title": title,
                    "page": page,
                    "text": part,
                    "owner_sub": owner_sub,
                    "allowed_groups": allowed_groups,
                },
            })
            
        # Step 5: Upload vectors to Pinecone
        for i in range(0, len(vectors), 50):
            await asyncio.to_thread(
                upsert,
                tenant_id,
                vectors[i : i + 50]
            )
            
        # Step 6: Update document status and create audit event  
        async with SessionLocal() as session:
            statement = select(Document).where(
                Document.id == doc_id
            )
            
            result = await session.execute(statement)
            document = result.scalar_one()
            document.status = 'ready'
            
            audit_event = AuditEvent(
                actor=owner_sub,
                tenant_id=tenant_id,
                action="ingest_ready",
                detail={
                    "document_id": str(doc_id),
                    "chunks": len(parts),
                },
            )
            session.add(audit_event)
            await session.commit()
        log.info(
            "Ingested document %s chunks=%d",
            doc_id,
            len(parts),
        ) 
    except Exception:
        log.exception("Ingestion failed for key %s", key) 
        
        # Step 7: Mark document as failed
        async with SessionLocal() as session:
            statement = select(Document).where(Document.id == doc_id)
            result = await session.execute(statement)
            document = result.scalar_one_or_none()
            if document:
                document.status = 'failed'
                await session.commit()
        raise    
                