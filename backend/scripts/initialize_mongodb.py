import time

from pymongo.errors import PyMongoError

from app.database.mongo import get_database, initialize_database


VECTOR_INDEX_NAME = "document_chunks_vector_index"
VECTOR_INDEX_TIMEOUT_SECONDS = 300


def main() -> int:
    try:
        database = get_database()
        initialize_database(database)
        deadline = time.monotonic() + VECTOR_INDEX_TIMEOUT_SECONDS
        while time.monotonic() < deadline:
            index = next(
                (
                    item
                    for item in database["document_chunks"].list_search_indexes()
                    if item.get("name") == VECTOR_INDEX_NAME
                ),
                None,
            )
            if index and index.get("status") == "READY":
                print(
                    f"MongoDB indexes are ready for '{database.name}'; "
                    "Atlas Vector Search is READY."
                )
                return 0
            if index and index.get("status") == "FAILED":
                raise RuntimeError("Atlas Vector Search index creation failed")
            time.sleep(5)
        raise TimeoutError(
            "Atlas Vector Search index did not become READY within five minutes"
        )
    except PyMongoError as exc:
        raise SystemExit(
            f"MongoDB initialization failed ({type(exc).__name__}); "
            "check the Atlas URI, network access, and database-user permissions."
        ) from exc


if __name__ == "__main__":
    raise SystemExit(main())
