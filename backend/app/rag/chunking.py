from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.config import get_settings


def chunk_sections(sections: list[dict]) -> list[dict]:
    settings = get_settings()
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=settings.chunk_size,
        chunk_overlap=settings.chunk_overlap,
        separators=["\n\n", "\n", ". ", " ", ""],
    )
    chunks = []
    for section in sections:
        for index, chunk in enumerate(splitter.split_text(section["text"])):
            chunks.append({
                "text": chunk,
                "chunk_index": len(chunks),
                "metadata": {
                    key: value
                    for key, value in section.items()
                    if key != "text"
                },
            })
    return chunks
