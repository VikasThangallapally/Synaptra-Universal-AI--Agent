from pathlib import Path


SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt", ".csv", ".xlsx"}


def validate_reader_path(path: str) -> Path:
    resolved = Path(path).resolve()
    if resolved.suffix.lower() not in SUPPORTED_EXTENSIONS:
        raise ValueError("Unsupported file type")
    if not resolved.is_file():
        raise FileNotFoundError("File does not exist")
    return resolved
