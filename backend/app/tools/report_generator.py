def generate_report(title: str, sections: list[dict]) -> str:
    lines = [f"# {title}", ""]
    for section in sections:
        heading = section.get("heading", "")
        content = section.get("content", "")
        lines.extend([f"## {heading}", content, ""])
    return "\n".join(lines)
