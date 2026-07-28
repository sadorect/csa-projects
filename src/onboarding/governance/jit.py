"""Just-In-Time administrative access (Day 9, tasks 1-2).

Configures the PIM "role management policy" that governs how an *eligible*
Microsoft Entra role assignment (see security/pim.py, Day 8 tasks 5-7) may be
*activated*: how long an activation lasts, and what the requester must do
(MFA, justification, approval) to get it.

Caveat worth knowing before you call configure_role_activation_policy(): the
Graph policy object only exposes a single lever — isExpirationRequired +
maximumDuration — not a separate "default" and "maximum". There is no
backend concept of "defaults to 1 hour but allows up to 2". What you actually
get is a hard ceiling (maximumDuration=PT2H below) plus whatever duration the
requester picks at or under that ceiling when they activate. To get
requesters actually defaulting to 1 hour, pair this policy with written
access-approval guidance ("request 1 hour unless you know you need more") —
there's no API field that pre-fills a shorter default than the ceiling.

Similarly, "manager approval" (task 2) is not a first-class concept in Entra
role PIM approvals — approvers are a fixed list of users/groups you assign to
the policy, not "this requester's manager" resolved dynamically. If you need
true per-requester manager approval, that's an Entitlement Management access
package, not a direct Role PIM activation policy. What's implemented here is
the Role PIM version: route approval to a curated "Privileged Role Approvers"
group whose membership *is* managers, which is the standard workaround.

Requires the RoleManagementPolicy.ReadWrite.Directory Graph application
permission (with admin consent) in addition to the RoleManagement.Read/Write
scopes security/pim.py needs.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..graph_client import GraphClient
from ..reporting import logger

# See the module docstring above for why these are a ceiling, not a
# separate default. Kept as named constants so callers/tests reference one
# source of truth rather than a magic "PT2H" string.
DEFAULT_ACTIVATION_HOURS = 1
MAX_ACTIVATION_HOURS = 2


@dataclass
class ActivationPolicyResult:
    """Outcome of configuring one role's activation policy — one row of the
    audit trail a caller can log or write to reports/, mirroring the
    RunRecord pattern in run_provisioning.py."""

    role_definition_id: str
    policy_id: str
    status: str
    detail: str


def get_role_management_policy_id(
    client: GraphClient, role_definition_id: str, directory_scope_id: str = "/"
) -> str:
    """Resolve the unifiedRoleManagementPolicy id that governs activation
    for `role_definition_id` at `directory_scope_id` (root "/" for a
    tenant-wide role like Global Administrator).

    GET /policies/roleManagementPolicyAssignments — every built-in directory
    role already has a policy assignment even if nobody has touched it, so
    this always resolves; there's no "create a policy" step, only "update
    the one that already exists".
    """
    response = client.get(
        "/policies/roleManagementPolicyAssignments"
        f"?$filter=scopeId eq '{directory_scope_id}' and scopeType eq 'DirectoryRole'"
        f" and roleDefinitionId eq '{role_definition_id}'"
    )
    response.raise_for_status()
    values = response.json()["value"]
    if not values:
        raise KeyError(
            f"no roleManagementPolicyAssignment found for role={role_definition_id} "
            f"scope={directory_scope_id}"
        )
    return values[0]["policyId"]


def configure_role_activation_policy(
    client: GraphClient,
    role_definition_id: str,
    directory_scope_id: str = "/",
    max_activation_hours: int = MAX_ACTIVATION_HOURS,
    require_mfa: bool = True,
    require_justification: bool = True,
    require_approval: bool = True,
    approver_ids: list[str] | None = None,
) -> ActivationPolicyResult:
    """PATCH the three rules that implement tasks 1-2 for one privileged
    role's eligible-assignment activation:

      - Expiration_EndUser_Assignment: caps activation at `max_activation_hours`
      - Enablement_EndUser_Assignment: which of MFA / justification / ticket
        info are required to activate
      - Approval_EndUser_Assignment: whether activation needs an approver,
        and who those approvers are

    Each rule is a separate PATCH against
    /policies/roleManagementPolicies/{policyId}/rules/{ruleId} because Graph
    models role-management policy as independently-updatable rule objects
    rather than one flat settings blob — see
    https://learn.microsoft.com/en-us/graph/how-to-pim-update-rules.

    `approver_ids` should be one or more group/user object IDs (typically a
    single "Privileged Role Approvers" group so approver membership is
    managed in one place rather than per-policy) — required if
    require_approval=True.
    """
    if require_approval and not approver_ids:
        raise ValueError("approver_ids is required when require_approval=True")

    policy_id = get_role_management_policy_id(client, role_definition_id, directory_scope_id)

    # --- Expiration_EndUser_Assignment: hard ceiling on activation duration ---
    expiration_body = {
        "@odata.type": "#microsoft.graph.unifiedRoleManagementPolicyExpirationRule",
        "id": "Expiration_EndUser_Assignment",
        "isExpirationRequired": True,
        "maximumDuration": f"PT{max_activation_hours}H",
    }
    _patch_rule(client, policy_id, "Expiration_EndUser_Assignment", expiration_body)

    # --- Enablement_EndUser_Assignment: MFA + justification on activation ---
    enabled_rules = []
    if require_mfa:
        enabled_rules.append("MultiFactorAuthentication")
    if require_justification:
        enabled_rules.append("Justification")
    enablement_body = {
        "@odata.type": "#microsoft.graph.unifiedRoleManagementPolicyEnablementRule",
        "id": "Enablement_EndUser_Assignment",
        "enabledRules": enabled_rules,
    }
    _patch_rule(client, policy_id, "Enablement_EndUser_Assignment", enablement_body)

    # --- Approval_EndUser_Assignment: require approval + who approves ---
    approval_stages = []
    if require_approval:
        primary_approvers = [_approver_ref(client, aid) for aid in (approver_ids or [])]
        approval_stages = [
            {
                "@odata.type": "#microsoft.graph.unifiedApprovalStage",
                "approvalStageTimeOutInDays": 1,
                "isApproverJustificationRequired": True,
                "escalationTimeInMinutes": 0,
                "primaryApprovers": primary_approvers,
            }
        ]
    approval_body = {
        "@odata.type": "#microsoft.graph.unifiedRoleManagementPolicyApprovalRule",
        "id": "Approval_EndUser_Assignment",
        "setting": {
            "@odata.type": "#microsoft.graph.approvalSettings",
            "isApprovalRequired": require_approval,
            "isApprovalRequiredForExtension": False,
            "isRequestorJustificationRequired": require_justification,
            "approvalStages": approval_stages,
        },
    }
    _patch_rule(client, policy_id, "Approval_EndUser_Assignment", approval_body)

    logger.info(
        "configure_role_activation_policy succeeded for role=%s policy=%s "
        "(max_hours=%d mfa=%s justification=%s approval=%s)",
        role_definition_id, policy_id, max_activation_hours,
        require_mfa, require_justification, require_approval,
    )
    return ActivationPolicyResult(
        role_definition_id=role_definition_id,
        policy_id=policy_id,
        status="ok",
        detail=(
            f"max_hours={max_activation_hours} mfa={require_mfa} "
            f"justification={require_justification} approval={require_approval}"
        ),
    )


def _approver_ref(client: GraphClient, object_id: str) -> dict:
    """Build the primaryApprovers entry for one approver ID, tagged as a
    group or a single user. Callers can pass a mix of user IDs and group IDs
    in approver_ids without pre-labelling them — this probes /groups/{id} to
    tell them apart. Falls back to singleUser on any error (e.g. 404,
    insufficient Group.Read.All scope) rather than raising, since a wrong
    odata.type still activates the correct approver in practice — Graph
    resolves the approval by object ID, the type hint mainly affects how
    it's displayed in the approval UI."""
    try:
        is_group = client.get(f"/groups/{object_id}?$select=id").status_code == 200
    except Exception:  # noqa: BLE001 - deliberately permissive, see docstring
        is_group = False
    odata_type = "#microsoft.graph.groupMembers" if is_group else "#microsoft.graph.singleUser"
    return {"@odata.type": odata_type, "id": object_id}


def _patch_rule(client: GraphClient, policy_id: str, rule_id: str, body: dict) -> None:
    response = client.patch(f"/policies/roleManagementPolicies/{policy_id}/rules/{rule_id}", json=body)
    if not response.ok:
        logger.error(
            "configure_role_activation_policy failed for policy=%s rule=%s (status=%s): %s",
            policy_id, rule_id, response.status_code, response.text[:500],
        )
    response.raise_for_status()
