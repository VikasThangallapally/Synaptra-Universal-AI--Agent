import io
from pathlib import Path

import fitz
import pandas as pd
from docx import Document


def extract_text(path: Path, file_type: str) -> list[dict]:
    if file_type == ".pdf":
        pages = []
        with fitz.open(path) as pdf:
            for page_number, page in enumerate(pdf, start=1):
                text = page.get_text("text").strip()
                if text:
                    pages.append({"text": text, "page": page_number})
        return pages
    if file_type == ".docx":
        document = Document(path)
        text = "\n".join(paragraph.text for paragraph in document.paragraphs).strip()
        return [{"text": text}] if text else []
    if file_type in {".txt", ".csv"}:
        text = path.read_text(encoding="utf-8").strip()
        return [{"text": text}] if text else []
    if file_type == ".xlsx":
        frames = pd.read_excel(path, sheet_name=None)
        sections = []
        for sheet_name, frame in frames.items():
            text = frame.to_csv(index=False).strip()
            if text:
                sections.append({"text": text, "sheet": sheet_name})
        return sections
    raise ValueError("Unsupported document type")
