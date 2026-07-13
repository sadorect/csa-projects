"""Departmental security groups + attribute-based dynamic groups (Day 6, tasks 1-2).

TODO once live tenant is available:
  - create_department_group: POST /groups for each of the 5 in-scope departments
    (Finance-Users, HR-Users, Operations-Users, IT-Users, Security-Users)
  - create_dynamic_group: POST /groups with groupTypes=["DynamicMembership"] and a
    membershipRule such as (user.department -eq "Finance")
"""

from __future__ import annotations

from ..graph_client import GraphClient

DEPARTMENT_GROUPS = {
    "Finance": "Finance-Users",
    "Human Resources": "HR-Users",
    "Operations": "Operations-Users",
    "Information Technology": "IT-Users",
    "Security": "Security-Users",
}


def create_department_group(client: GraphClient, department: str) -> dict:
    display_name = DEPARTMENT_GROUPS[department]
    payload = {
        "displayName": display_name,
        "mailEnabled": False,
        "mailNickname": display_name.lower(),
        "securityEnabled": True,
    }
    response = client.post("/groups", json=payload)
    response.raise_for_status()
    return response.json()


def create_dynamic_group(client: GraphClient, department: str) -> dict:
    display_name = f"{DEPARTMENT_GROUPS[department]}-Dynamic"
    payload = {
        "displayName": display_name,
        "mailEnabled": False,
        "mailNickname": display_name.lower(),
        "securityEnabled": True,
        "groupTypes": ["DynamicMembership"],
        "membershipRule": f'(user.department -eq "{department}")',
        "membershipRuleProcessingState": "On",
    }
    response = client.post("/groups", json=payload)
    response.raise_for_status()
    return response.json()
