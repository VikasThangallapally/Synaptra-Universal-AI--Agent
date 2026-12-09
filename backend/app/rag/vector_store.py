from pymongo.database import Database

from app.database.records import DocumentChunk, from_document


def vector_search(
    db: Database,
    user_id,
    query_embedding: list[float],
    document_ids: list[str] | None,
    top_k: int,
) -> list[DocumentChunk]:
    filters = [{"user_id": {"$eq": str(user_id)}}]
    if document_ids:
        filters.append({"document_id": {"$in": [str(item) for item in document_ids]}})
    pipeline = [
        {
            "$vectorSearch": {
                "index": "document_chunks_vector_index",
                "path": "embedding",
                "queryVector": query_embedding,
                "numCandidates": max(top_k * 10, 100),
                "limit": top_k,
                "filter": {"$and": filters},
            }
        }
    ]
    return [
        from_document(DocumentChunk, document)
        for document in db["document_chunks"].aggregate(pipeline)
    ]
