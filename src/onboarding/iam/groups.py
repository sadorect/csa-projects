"""Departmental security groups + attribute-based dynamic groups (Day 6, tasks 1-2).

Live tenant group/AU IDs are never hardcoded here — they identify the real
client tenant. They're loaded via config.get_tenant_ids() from a gitignored
local JSON file (see tenant_ids.local.json.example for the shape).
"""

from __future__ import annotations

from ..config import get_tenant_ids
from ..graph_client import GraphClient

DEPARTMENT_GROUPS = {
    "Finance": "Finance Users",
    "Human Resources": "HR Users",
    "Operations": "Operations Users",
    "Information Technology": "IT Users",
    "Security": "Security Users",
}


def get_group_id(department: str) -> str:
    ids = get_tenant_ids().department_group_ids
    if department not in ids:
        raise KeyError(
            f"No group ID configured for {department!r} in tenant_ids.local.json"
        )
    return ids[department]


def get_admin_unit_id(department: str) -> str:
    ids = get_tenant_ids().department_admin_unit_ids
    if department not in ids:
        raise KeyError(
            f"No admin unit ID configured for {department!r} in tenant_ids.local.json"
        )
    return ids[department]


def create_department_group(client: GraphClient, department: str) -> dict:
    display_name = DEPARTMENT_GROUPS[department]
    payload = {
        "displayName": display_name,
        "mailEnabled": False,
        "mailNickname": display_name.lower().replace(" ", "-"),
        "securityEnabled": True,
    }
    response = client.post("/groups", json=payload)
    response.raise_for_status()
    return response.json()


def create_dynamic_group(client: GraphClient, department: str) -> dict:
    display_name = f"{DEPARTMENT_GROUPS[department]} Dynamic"
    payload = {
        "displayName": display_name,
        "mailEnabled": False,
        "mailNickname": display_name.lower().replace(" ", "-"),
        "securityEnabled": True,
        "groupTypes": ["DynamicMembership"],
        "membershipRule": f'(user.department -eq "{department}")',
        "membershipRuleProcessingState": "On",
    }
    response = client.post("/groups", json=payload)
    response.raise_for_status()
    return response.json()
