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
    """One row from the HR CSV, already validated/normalised by csv_ingest.py
    and with its UPN domain remapped to the tenant's verified domain (see
    run_provisioning._hire_from_row / _remap_domain). This is the shape every
    function below expects as input — none of them touch the raw CSV row."""

    display_name: str
    given_name: str
    surname: str
    user_principal_name: str
    department: str
    job_title: str
    manager_upn: str | None
    usage_location: str


def _call(action: str, target: str, fn, *args, **kwargs) -> requests.Response:
    """Shared wrapper every Graph call below goes through: logs success,
    non-2xx failure (with the response body truncated to 500 chars), or a
    network-level exception, uniformly and with the same "action"/"target"
    labels that end up in the audit report. Re-raises in both failure cases
    (via raise_for_status() or the bare `raise`) so callers use a normal
    try/except to detect failure — this function only standardises logging."""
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


def create_user(client: GraphClient, hire: HireRecord, temp_password: str | None = None) -> dict:
    """POST /users — create the account with a forced temporary password.

    Graph never echoes the password back, so if the caller needs to record
    it (e.g. to hand off to the new hire), generate it beforehand and pass
    it in via `temp_password` rather than relying on the response.
    """
    temp_password = temp_password or generate_temp_password()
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
            "password": temp_password,
        },
    }
    response = _call(
        "create_user", hire.user_principal_name, client.post, "/users", json=payload
    )
    return response.json()


def get_user_by_upn(client: GraphClient, user_principal_name: str) -> dict | None:
    """GET /users/{upn} — returns None on a 404 rather than raising, so
    callers can use it to check for an already-provisioned account. Used by
    run_provisioning to make create_user idempotent: if creation fails
    because the UPN already exists, this looks up the existing user's id
    instead of treating the whole row as an error."""
    response = client.get(f"/users/{user_principal_name}")
    if response.status_code == 404:
        return None
    response.raise_for_status()
    return response.json()


def update_user(client: GraphClient, user_id: str, attributes: dict) -> None:
    """PATCH /users/{id} — update mutable attributes (e.g. jobTitle, department,
    usageLocation) on an already-provisioned user."""
    _call("update_user", user_id, client.patch, f"/users/{user_id}", json=attributes)


def assign_manager(client: GraphClient, user_id: str, manager_id: str) -> None:
    """PUT /users/{id}/manager/$ref — sets `user_id`'s manager to `manager_id`.

    Must be PUT, not PATCH: Graph's $ref endpoints only accept
    GET/POST/PUT/DELETE and return 405 for PATCH (this was a live bug —
    see the regression test in tests/test_provisioning.py).
    """
    body = {"@odata.id": f"https://graph.microsoft.com/v1.0/users/{manager_id}"}
    _call(
        "assign_manager", user_id, client.put, f"/users/{user_id}/manager/$ref", json=body
    )


def add_to_group(client: GraphClient, group_id: str, user_id: str) -> None:
    """POST /groups/{id}/members/$ref — adds `user_id` as a member of
    `group_id`. Graph returns 400 if the user is already a member, which
    run_provisioning treats as a harmless no-op on re-run, not a real error."""
    body = {"@odata.id": f"https://graph.microsoft.com/v1.0/directoryObjects/{user_id}"}
    _call(
        "add_to_group", f"user={user_id} group={group_id}",
        client.post, f"/groups/{group_id}/members/$ref", json=body,
    )


def assign_license(client: GraphClient, user_id: str, sku_id: str) -> None:
    """POST /users/{id}/assignLicense — assigns the given SKU (see
    governance/licensing.py for the tenant's actual available SKU ID and how
    to check remaining capacity before calling this). The user must already
    have `usageLocation` set (done at create_user time) or Graph rejects
    the assignment."""
    body = {"addLicenses": [{"skuId": sku_id}], "removeLicenses": []}
    _call(
        "assign_license", user_id, client.post, f"/users/{user_id}/assignLicense", json=body
    )


def remove_license(client: GraphClient, user_id: str, sku_id: str) -> None:
    """POST /users/{id}/assignLicense — removes the given SKU. Same endpoint
    as assign_license (Graph has no separate unassign endpoint); this is the
    counterpart governance/licensing.py's reclamation flow (Day 9 task 6)
    calls when it takes back a license from an inactive user."""
    body = {"addLicenses": [], "removeLicenses": [sku_id]}
    _call(
        "remove_license", user_id, client.post, f"/users/{user_id}/assignLicense", json=body
    )
