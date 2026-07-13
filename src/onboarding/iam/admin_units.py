"""Administrative Units for per-department delegated administration (Day 6, task 4).

TODO once live tenant is available: POST /administrativeUnits per department,
then scope Helpdesk/User Administrator role assignments to the unit.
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
