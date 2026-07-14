"""User/manager/group/license provisioning via Microsoft Graph (Day 4, tasks 3-5, 7).

Every call logs success, failure (non-2xx), and exception outcomes via
reporting.py so the onboarding run produces an audit-ready trail (Day 4 task 7).
"""

from __future__ import annotations

from dataclasses import dataclass

import requests

from .graph_client import GraphClient
from .passwords import generate_temp_password
from .reporting import logger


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


def _call(action: str, target: str, fn, *args, **kwargs) -> requests.Response:
    """Run a Graph call, logging success/failure/exception uniformly."""
    try:
        response = fn(*args, **kwargs)
    except requests.RequestException:
        logger.exception("%s failed for %s: request exception", action, target)
        raise

    if response.ok:
        logger.info("%s succeeded for %s (status=%s)", action, target, response.status_code)
    else:
        logger.error(
            "%s failed for %s (status=%s): %s",
            action, target, response.status_code, response.text[:500],
        )
    response.raise_for_status()
    return response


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
    response = _call(
        "create_user", hire.user_principal_name, client.post, "/users", json=payload
    )
    return response.json()


def update_user(client: GraphClient, user_id: str, attributes: dict) -> None:
    """PATCH /users/{id} — update mutable attributes (e.g. jobTitle, department,
    usageLocation) on an already-provisioned user."""
    _call("update_user", user_id, client.patch, f"/users/{user_id}", json=attributes)


def assign_manager(client: GraphClient, user_id: str, manager_id: str) -> None:
    """PATCH /users/{id}/manager/$ref"""
    body = {"@odata.id": f"https://graph.microsoft.com/v1.0/users/{manager_id}"}
    _call(
        "assign_manager", user_id, client.patch, f"/users/{user_id}/manager/$ref", json=body
    )


def add_to_group(client: GraphClient, group_id: str, user_id: str) -> None:
    """POST /groups/{id}/members/$ref"""
    body = {"@odata.id": f"https://graph.microsoft.com/v1.0/directoryObjects/{user_id}"}
    _call(
        "add_to_group", f"user={user_id} group={group_id}",
        client.post, f"/groups/{group_id}/members/$ref", json=body,
    )


def assign_license(client: GraphClient, user_id: str, sku_id: str) -> None:
    """POST /users/{id}/assignLicense — assigns the Entra ID P1 SKU."""
    body = {"addLicenses": [{"skuId": sku_id}], "removeLicenses": []}
    _call(
        "assign_license", user_id, client.post, f"/users/{user_id}/assignLicense", json=body
    )
