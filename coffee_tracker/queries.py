from __future__ import annotations

from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

QUERY_DIR = Path(__file__).parent.parent / "queries"


def cheapest_coffee(
    session: Session,
    *,
    variety: str = "gesha",
    base_process: str = "natural",
    additional_process: str | None = "co-ferment",
    limit: int = 20,
) -> list[dict[str, Any]]:
    query_path = QUERY_DIR / "cheapest_coffee.sql"
    query = query_path.read_text()
    result = session.execute(
        text(query),
        {
            "variety": variety,
            "base_process": base_process,
            "additional_process": additional_process,
            "limit": limit,
        },
    )
    return [dict(row) for row in result.mappings()]


def roaster_specialization(session: Session) -> list[dict[str, Any]]:
    result = session.execute(text((QUERY_DIR / "roaster_specialization.sql").read_text()))
    return [dict(row) for row in result.mappings()]
