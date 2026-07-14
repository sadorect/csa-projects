"""Environment-driven configuration for the onboarding automation."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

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


@dataclass(frozen=True)
class TenantIds:
    """Live tenant object identifiers — never hardcoded/committed, since they
    identify the real client tenant. Populated from a gitignored local JSON
    file (see tenant_ids.local.json.example for the shape)."""

    tenant_domain: str | None = None
    department_group_ids: dict[str, str] = field(default_factory=dict)
    department_admin_unit_ids: dict[str, str] = field(default_factory=dict)


def get_tenant_ids() -> TenantIds:
    path = Path(os.getenv("TENANT_IDS_PATH", "tenant_ids.local.json"))
    if not path.exists():
        return TenantIds()
    data = json.loads(path.read_text())
    return TenantIds(
        tenant_domain=data.get("tenant_domain"),
        department_group_ids=data.get("department_group_ids", {}),
        department_admin_unit_ids=data.get("department_admin_unit_ids", {}),
    )
