"""Directory (Entra) role assignment via the unified RBAC API.

Wires up the role-assignment gap called out in iam/rbac.py and
run_provisioning.py Step 4: rbac.resolve_role() only *decides* which role a
job function needs; this module actually grants it against Graph.

Requires RoleManagement.ReadWrite.Directory on the app registration — a
separate, highly privileged permission from the user/group ones, since
granting roles like Security Administrator is itself a privileged operation
(and may be additionally gated by the tenant's privileged-role protections).

Scope: directoryScopeId "/" is tenant-wide; "/administrativeUnits/{id}"
scopes the grant to a single AU (only supported by roles that allow AU
scoping — Security Reader/Administrator do not, so they must be "/").
"""

from __future__ import annotations

from ..graph_client import GraphClient
from ..provisioning import _call


def get_role_definition_id(client: GraphClient, display_name: str) -> str:
    """Resolve a built-in role's roleDefinition id by display name. For
    built-in roles this equals the well-known template GUID, but it's looked
    up rather than hardcoded so it stays correct across clouds/tenants."""
    resp = client.get(
        "/roleManagement/directory/roleDefinitions",
        params={"$filter": f"displayName eq '{display_name}'"},
    )
    resp.raise_for_status()
    matches = resp.json().get("value", [])
    if not matches:
        raise KeyError(f"No directory role definition named {display_name!r}")
    return matches[0]["id"]


def role_assignment_exists(
    client: GraphClient, role_definition_id: str, principal_id: str, directory_scope_id: str = "/"
) -> bool:
    """True if `principal_id` already holds `role_definition_id` at the given
    scope — used to keep assign_directory_role idempotent (Graph returns 409
    on a duplicate assignment)."""
    resp = client.get(
        "/roleManagement/directory/roleAssignments",
        params={"$filter": f"principalId eq '{principal_id}' and roleDefinitionId eq '{role_definition_id}'"},
    )
    resp.raise_for_status()
    return any(a.get("directoryScopeId") == directory_scope_id for a in resp.json().get("value", []))


def assign_directory_role(
    client: GraphClient, role_definition_id: str, principal_id: str, directory_scope_id: str = "/"
) -> bool:
    """POST /roleManagement/directory/roleAssignments — grant a built-in
    directory role to a principal at the given scope. Returns True if a new
    assignment was created, False if the principal already had it (checked
    up front so a re-run is a no-op rather than a 409 error)."""
    if role_assignment_exists(client, role_definition_id, principal_id, directory_scope_id):
        return False
    body = {
        "roleDefinitionId": role_definition_id,
        "principalId": principal_id,
        "directoryScopeId": directory_scope_id,
    }
    _call(
        "assign_directory_role",
        f"principal={principal_id} role={role_definition_id} scope={directory_scope_id}",
        client.post, "/roleManagement/directory/roleAssignments", json=body,
    )
    return True
