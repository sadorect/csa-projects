"""Environment-driven configuration for the onboarding automation.

Two independent sources are read here:
  1. .env (via python-dotenv) — Azure app-registration credentials and the
     CSV path. See Settings / get_settings().
  2. tenant_ids.local.json — live tenant object IDs (groups, admin units,
     verified domain). See TenantIds / get_tenant_ids(). Kept in a separate,
     gitignored file (rather than .env) because these IDs identify the real
     client tenant's directory structure, not just credentials.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    """Azure app-registration credentials and run configuration, read from
    environment variables / .env. Any of the Azure fields may be None if
    unset — GraphClient raises clearly at construction time if so."""

    tenant_id: str | None
    client_id: str | None
    client_secret: str | None
    csv_path: str


def get_settings() -> Settings:
    """Read Settings fresh from the current environment on every call (no
    caching), so a changed .env takes effect without restarting the process."""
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
    """Load tenant_ids.local.json if present, else return an empty TenantIds
    (all-None/empty-dict) rather than raising — callers that need the data
    (e.g. run_provisioning.run()) check for emptiness themselves so the
    error message can point at the right fix (run bootstrap-directory)."""
    path = Path(os.getenv("TENANT_IDS_PATH", "tenant_ids.local.json"))
    if not path.exists():
        return TenantIds()
    data = json.loads(path.read_text())
    return TenantIds(
        tenant_domain=data.get("tenant_domain"),
        department_group_ids=data.get("department_group_ids", {}),
        department_admin_unit_ids=data.get("department_admin_unit_ids", {}),
    )
