import logging
from typing import Optional


def configure_logging(level: Optional[str] = None) -> logging.Logger:
    resolved_level = getattr(logging, (level or "INFO").upper(), logging.INFO)
    logging.basicConfig(
        level=resolved_level,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    return logging.getLogger("universal_ai_agent")
