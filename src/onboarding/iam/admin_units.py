"""Administrative Units for per-department delegated administration (Day 6, task 4).

Requires AdministrativeUnit.ReadWrite.All (not covered by Directory.ReadWrite.All
— see finding DISC-05 in docs/findings-register.md).
"""

from __future__ import annotations

from ..graph_client import GraphClient


def create_admin_unit(client: GraphClient, department: str) -> dict:
    payload = {
        "displayName": f"{department} Administrative Unit",
        "description": f"Delegated administration boundary for {department}",
    }
    response = client.post("/directory/administrativeUnits", json=payload)
    response.raise_for_status()
    return response.json()


def add_group_to_admin_unit(client: GraphClient, admin_unit_id: str, group_id: str) -> None:
    """POST /directory/administrativeUnits/{id}/members/$ref

    Scopes the department's security group (and therefore its members) to the
    Administrative Unit's delegated-administration boundary.
    """
    body = {"@odata.id": f"https://graph.microsoft.com/v1.0/directoryObjects/{group_id}"}
    response = client.post(f"/directory/administrativeUnits/{admin_unit_id}/members/$ref", json=body)
    response.raise_for_status()
