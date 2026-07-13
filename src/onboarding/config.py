"""Environment-driven configuration for the onboarding automation."""

from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    tenant_id: str | None
    client_id: str | None
    client_secret: str | None
    csv_path: str


def get_settings() -> Settings:
    return Settings(
        tenant_id=os.getenv("AZURE_TENANT_ID"),
        client_id=os.getenv("AZURE_CLIENT_ID"),
        client_secret=os.getenv("AZURE_CLIENT_SECRET"),
        csv_path=os.getenv("CSV_PATH", "data/new_hires.csv"),
    )
