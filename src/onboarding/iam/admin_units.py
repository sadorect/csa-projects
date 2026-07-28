"""Administrative Units for per-department delegated administration (Day 6, task 4).

Requires AdministrativeUnit.ReadWrite.All (not covered by Directory.ReadWrite.All
— see finding DISC-05 in docs/findings-register.md).
"""

from __future__ import annotations

from ..graph_client import GraphClient
from ..provisioning import _call
from .groups import admin_unit_display_name


def create_admin_unit(client: GraphClient, department: str) -> dict:
    """POST /directory/administrativeUnits — creates the department's
    Administrative Unit. Raises on any non-2xx, including 403 if the app
    registration is missing the AdministrativeUnit.ReadWrite.All permission
    (bootstrap_directory.bootstrap() catches that specifically and continues
    without blocking group/user creation on it).

    The display name comes from admin_unit_display_name() (e.g. "Finance",
    "IT") so newly created AUs match the naming of the ones already in the
    tenant, and bootstrap's re-run lookup finds them rather than duplicating.
    """
    payload = {
        "displayName": admin_unit_display_name(department),
        "description": f"Delegated administration boundary for {department}",
    }
    response = client.post("/directory/administrativeUnits", json=payload)
    response.raise_for_status()
    return response.json()


def add_member_to_admin_unit(client: GraphClient, admin_unit_id: str, object_id: str) -> None:
    """POST /directory/administrativeUnits/{id}/members/$ref — adds any
    directory object (a user *or* a group) as a direct member of the AU,
    scoping it to the AU's delegated-administration boundary.

    Both users and groups are directoryObjects, so the same endpoint/body
    works for either. Note AU membership does not cascade: adding the
    department group scopes only the group object; to let an AU-scoped admin
    manage individual accounts, each user must be added directly (which
    run_provisioning does per hire). Graph returns 400 if the object is
    already a member — harmless on re-run, same as provisioning.add_to_group.
    """
    body = {"@odata.id": f"https://graph.microsoft.com/v1.0/directoryObjects/{object_id}"}
    _call(
        "add_to_admin_unit", f"object={object_id} au={admin_unit_id}",
        client.post, f"/directory/administrativeUnits/{admin_unit_id}/members/$ref", json=body,
    )


def add_group_to_admin_unit(client: GraphClient, admin_unit_id: str, group_id: str) -> None:
    """Backward-compatible alias for add_member_to_admin_unit — a group is
    just one kind of AU member. Retained for existing callers."""
    add_member_to_admin_unit(client, admin_unit_id, group_id)
