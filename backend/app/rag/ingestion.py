from pathlib import Path

from pymongo.database import Database

from app.database.records import Document, DocumentChunk, to_document
from app.llm.embeddings import create_embeddings
from app.rag.chunking import chunk_sections
from app.rag.document_loader import extract_text


def validate_embedding_dimensions(vector: list[float], expected: int = 1536) -> None:
    if len(vector) != expected:
        raise ValueError(
            f"Embedding model returned {len(vector)} dimensions; expected {expected}"
        )


def ingest_document(
    db: Database,
    document: Document,
    path: Path,
    file_type: str,
) -> str:
    sections = extract_text(path, file_type)
    if not sections:
        return "failed"
    chunks = chunk_sections(sections)
    if not chunks:
        return "failed"

    embeddings = create_embeddings()
    vectors = embeddings.embed_documents([chunk["text"] for chunk in chunks])
    if len(vectors) != len(chunks):
        raise ValueError("Embedding provider returned an unexpected number of vectors")

    chunk_documents = []
    for chunk, vector in zip(chunks, vectors):
        validate_embedding_dimensions(vector)
        chunk_documents.append(
            DocumentChunk(
                document_id=document.id,
                user_id=document.user_id,
                chunk_text=chunk["text"],
                chunk_index=chunk["chunk_index"],
                embedding=vector,
                chunk_metadata=chunk["metadata"],
            )
        )
    db["document_chunks"].insert_many(
        [to_document(chunk) for chunk in chunk_documents]
    )
    return "completed"
