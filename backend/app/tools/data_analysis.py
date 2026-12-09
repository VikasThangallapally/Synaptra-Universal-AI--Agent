from pathlib import Path

import pandas as pd


def analyze_table(path: str) -> dict:
    resolved = Path(path).resolve()
    if resolved.suffix.lower() not in {".csv", ".xlsx"}:
        raise ValueError("Data analysis supports CSV and XLSX files only")
    if not resolved.is_file():
        raise FileNotFoundError("File does not exist")
    if resolved.suffix.lower() == ".csv":
        frame = pd.read_csv(resolved)
    else:
        frame = pd.read_excel(resolved)
    numeric = frame.select_dtypes(include="number")
    summary = {}
    if not numeric.empty:
        summary = numeric.describe().to_dict()
    return {
        "rows": len(frame),
        "columns": list(frame.columns),
        "numeric_summary": summary,
        "missing_values": frame.isna().sum().to_dict(),
    }
