import asyncio
import logging
import time

from functools import wraps
from pinecone import Pinecone, ServerlessSpec

from app.config import settings
from app.observability import trace

log = logging.getLogger(__name__)

_index = None
_index_lock = asyncio.Lock()


def _initialize_index():
    """Initialize and validate the Pinecone index."""

    s = settings()

    if not s.pinecone_api_key:
        raise RuntimeError("PINECONE_API_KEY is missing from .env")

    if not s.pinecone_index_name:
        raise RuntimeError("PINECONE_INDEX_NAME is missing from .env")

    pc = Pinecone(api_key=s.pinecone_api_key)
    name = s.pinecone_index_name

    # Describe rather than list: avoids listing every index.
    try:
        info = pc.describe_index(name)

    except Exception as exc:

        # Only create on an actual 404.
        if getattr(exc, "status", None) != 404:
            raise

        log.info(
            "Creating Pinecone index %s (dimension=%d, metric=cosine)",
            name,
            s.embed_dim
        )

        try:
            pc.create_index(
                name=name,
                dimension=s.embed_dim,
                metric="cosine",
                spec=ServerlessSpec(
                    cloud=s.pinecone_cloud,
                    region=s.pinecone_region
                )
            )

        except Exception as create_exc:

            # Another process may have created the index concurrently.
            if getattr(create_exc, "status", None) != 409:
                raise

        info = pc.describe_index(name)

    # Validate embedding dimension.
    if int(info.dimension) != s.embed_dim:
        raise ValueError(
            f"Pinecone index {name} dimension={info.dimension}, "
            f"expected {s.embed_dim}. "
            "Use a different index name or matching EMBED_DIM."
        )

    # Validate similarity metric.
    if str(info.metric).lower() != "cosine":
        raise ValueError(
            f"Pinecone index {name} must use cosine metric, "
            f"got {info.metric}"
        )

    # Wait until the index becomes ready.
    deadline = time.monotonic() + s.pinecone_ready_timeout

    while not pc.describe_index(name).status["ready"]:

        if time.monotonic() >= deadline:
            raise TimeoutError(
                f"Pinecone index {name} was not ready within "
                f"{s.pinecone_ready_timeout}s"
            )

        time.sleep(3)

    log.info("Pinecone index %s ready", name)

    return pc.Index(name)


async def index():
    """Return a cached, initialized Pinecone index asynchronously."""

    global _index

    if _index is not None:
        return _index

    async with _index_lock:

        if _index is None:
            _index = await asyncio.to_thread(_initialize_index)

    return _index


def namespace(tenant):
    return "tenant-" + tenant


@trace("upsert")
async def upsert(tenant, records):
    pinecone_index = await index()

    return await asyncio.to_thread(
        pinecone_index.upsert,
        vectors=records,
        namespace=namespace(tenant)
    )


@trace("search")
async def search(tenant, vector, groups, owner, limit=5):

    acl = {
        "$or": [
            {"allowed_groups": {"$in": list(groups)}},
            {"owner_sub": {"$eq": owner}}
        ]
    }

    pinecone_index = await index()

    result = await asyncio.to_thread(
        pinecone_index.query,
        vector=vector,
        top_k=limit,
        include_metadata=True,
        namespace=namespace(tenant),
        filter=acl
    )

    return [
        {
            "id": m.id,
            "score": m.score,
            "metadata": m.metadata or {}
        }
        for m in result.matches
    ]


async def delete_document(tenant, ids):

    if ids:

        pinecone_index = await index()

        await asyncio.to_thread(
            pinecone_index.delete,
            ids=ids,
            namespace=namespace(tenant)
        )
