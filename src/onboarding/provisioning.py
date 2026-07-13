"""User/manager/group/license provisioning via Microsoft Graph (Day 4, tasks 3-5, 7).

TODO once .env has live tenant credentials:
  - create_user: POST /users (Day 4 task 3)
  - assign_manager: PATCH /users/{id}/manager/$ref (Day 4 task 4)
  - add_to_group: POST /groups/{id}/members/$ref (Day 4 task 4)
  - assign_license: POST /users/{id}/assignLicense (Day 4 task 5)
Each call must be wrapped with success/failure/exception logging via reporting.py
(Day 4 task 7) and tested against a pilot batch before the full 100-user run (Day 5).
"""

from __future__ import annotations

from dataclasses import dataclass

from .graph_client import GraphClient
from .passwords import generate_temp_password


@dataclass
class HireRecord:
    display_name: str
    given_name: str
    surname: str
    user_principal_name: str
    department: str
    job_title: str
    manager_upn: str | None
    usage_location: str


def create_user(client: GraphClient, hire: HireRecord) -> dict:
    """POST /users — create the account with a forced temporary password."""
    payload = {
        "accountEnabled": True,
        "displayName": hire.display_name,
        "givenName": hire.given_name,
        "surname": hire.surname,
        "userPrincipalName": hire.user_principal_name,
        "mailNickname": hire.user_principal_name.split("@")[0],
        "usageLocation": hire.usage_location,
        "department": hire.department,
        "jobTitle": hire.job_title,
        "passwordProfile": {
            "forceChangePasswordNextSignIn": True,
            "password": generate_temp_password(),
        },
    }
    response = client.post("/users", json=payload)
    response.raise_for_status()
    return response.json()


def assign_manager(client: GraphClient, user_id: str, manager_id: str) -> None:
    """PATCH /users/{id}/manager/$ref"""
    body = {"@odata.id": f"https://graph.microsoft.com/v1.0/users/{manager_id}"}
    response = client.patch(f"/users/{user_id}/manager/$ref", json=body)
    response.raise_for_status()


def add_to_group(client: GraphClient, group_id: str, user_id: str) -> None:
    """POST /groups/{id}/members/$ref"""
    body = {"@odata.id": f"https://graph.microsoft.com/v1.0/directoryObjects/{user_id}"}
    response = client.post(f"/groups/{group_id}/members/$ref", json=body)
    response.raise_for_status()


def assign_license(client: GraphClient, user_id: str, sku_id: str) -> None:
    """POST /users/{id}/assignLicense — assigns the Entra ID P1 SKU."""
    body = {"addLicenses": [{"skuId": sku_id}], "removeLicenses": []}
    response = client.post(f"/users/{user_id}/assignLicense", json=body)
    response.raise_for_status()
