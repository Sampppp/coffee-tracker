from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    database_url: str = "postgresql+psycopg://coffee:coffee@localhost:5432/coffee_tracker"
    data_dir: Path = Path("data")
    request_delay_seconds: float = 1.0
    request_timeout_seconds: float = 30.0

    @classmethod
    def from_env(cls) -> Settings:
        return cls(
            database_url=os.getenv("DATABASE_URL", cls.database_url),
            data_dir=Path(os.getenv("COFFEE_DATA_DIR", str(cls.data_dir))),
            request_delay_seconds=float(
                os.getenv("SCRAPER_REQUEST_DELAY_SECONDS", cls.request_delay_seconds)
            ),
            request_timeout_seconds=float(
                os.getenv("SCRAPER_TIMEOUT_SECONDS", cls.request_timeout_seconds)
            ),
        )


settings = Settings.from_env()
