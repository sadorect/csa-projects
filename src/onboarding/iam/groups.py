"""Departmental security groups + attribute-based dynamic groups (Day 6, tasks 1-2).

Live tenant group/AU IDs are never hardcoded here — they identify the real
client tenant. They're loaded via config.get_tenant_ids() from a gitignored
local JSON file (see tenant_ids.local.json.example for the shape).
"""

from __future__ import annotations

from ..config import get_tenant_ids
from ..graph_client import GraphClient

# Maps each in-scope department (csv_ingest.IN_SCOPE_DEPARTMENTS) to the
# display name of its security group. bootstrap_directory.py iterates this
# dict to create/find one group per department; run_provisioning.py looks
# groups up by department via tenant_ids.local.json (populated by bootstrap),
# not through this dict directly.
DEPARTMENT_GROUPS = {
    "Finance": "Finance Users",
    "Human Resources": "HR Users",
    "Operations": "Operations Users",
    "Information Technology": "IT Users",
    "Security": "Security Users",
}


def admin_unit_display_name(department: str) -> str:
    """The Administrative Unit's display name for a department — the group's
    short name (e.g. "Finance Users" -> "Finance"). This deliberately matches
    the plainly-named AUs already present in the tenant (created via the
    portal as "Finance", "HR", "IT", …), so bootstrap's _find_existing lookup
    resolves them instead of creating "<Dept> Administrative Unit" duplicates.
    """
    return DEPARTMENT_GROUPS[department].rsplit(" Users", 1)[0]


def get_group_id(department: str) -> str:
    """Look up a department's group object ID from tenant_ids.local.json
    (populated by bootstrap_directory.bootstrap()). Raises KeyError with an
    actionable message if bootstrap hasn't been run for this department yet."""
    ids = get_tenant_ids().department_group_ids
    if department not in ids:
        raise KeyError(
            f"No group ID configured for {department!r} in tenant_ids.local.json"
        )
    return ids[department]


def get_admin_unit_id(department: str) -> str:
    """Same as get_group_id() but for the department's Administrative Unit."""
    ids = get_tenant_ids().department_admin_unit_ids
    if department not in ids:
        raise KeyError(
            f"No admin unit ID configured for {department!r} in tenant_ids.local.json"
        )
    return ids[department]


def create_department_group(client: GraphClient, department: str) -> dict:
    """POST /groups — creates a static security group for the department.
    Membership is managed explicitly (provisioning.add_to_group), unlike
    create_dynamic_group's rule-based membership below."""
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
    """POST /groups — creates a dynamic-membership security group whose
    members are computed automatically by Graph from each user's
    `department` attribute (membershipRule), rather than added explicitly.
    Not currently used by run_provisioning.py, which uses the static group
    from create_department_group() instead."""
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
