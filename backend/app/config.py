"""Environment configuration; no credentials or company data in source."""
import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Settings:
    database_url: str
    timezone: str = "UTC"
    data_dir: Path = ROOT / "data"
    frontend_dir: Path = ROOT / "frontend" / "dist"

    @classmethod
    def from_env(cls):
        default = "sqlite:///" + str(ROOT / "data" / "development.db")
        return cls(os.getenv("DATABASE_URL", default), os.getenv("APP_TIMEZONE", "UTC"))
