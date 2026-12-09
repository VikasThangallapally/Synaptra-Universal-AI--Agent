from pymongo.database import Database

from app.config import get_settings
from app.llm.embeddings import create_embeddings
from app.rag.ingestion import validate_embedding_dimensions
from app.rag.vector_store import vector_search


def retrieve_chunks(
    db: Database,
    user_id,
    query: str,
    document_ids: list[str] | None = None,
    top_k: int | None = None,
) -> list[dict]:
    if top_k is None:
        top_k = get_settings().retrieval_top_k
    embeddings = create_embeddings()
    query_embedding = embeddings.embed_query(query)
    validate_embedding_dimensions(query_embedding)
    chunks = vector_search(db, user_id, query_embedding, document_ids, top_k)
    return [
        {
            "document_id": str(chunk.document_id),
            "chunk_text": chunk.chunk_text,
            "metadata": chunk.chunk_metadata,
        }
        for chunk in chunks
    ]
