"""Unit tests for governance/jit.py. GraphClient is mocked throughout — these
verify the payloads/HTTP calls built by configure_role_activation_policy,
not real PIM behavior, so they run without network access or credentials."""

from unittest.mock import MagicMock

import pytest

from onboarding.governance.jit import (
    MAX_ACTIVATION_HOURS,
    configure_role_activation_policy,
    get_role_management_policy_id,
)


def _mock_response(status_code=200, json_body=None, text=""):
    resp = MagicMock()
    resp.status_code = status_code
    resp.ok = 200 <= status_code < 300
    resp.text = text
    resp.json.return_value = json_body or {}
    resp.raise_for_status.side_effect = (
        None if resp.ok else Exception(f"HTTP {status_code}")
    )
    return resp


def test_get_role_management_policy_id_filters_by_role_and_scope():
    client = MagicMock()
    client.get.return_value = _mock_response(200, {"value": [{"policyId": "policy-123"}]})

    policy_id = get_role_management_policy_id(client, "role-abc", directory_scope_id="/")

    assert policy_id == "policy-123"
    (path,), _ = client.get.call_args
    assert "roleManagementPolicyAssignments" in path
    assert "role-abc" in path
    assert "scopeId eq '/'" in path


def test_get_role_management_policy_id_raises_when_not_found():
    client = MagicMock()
    client.get.return_value = _mock_response(200, {"value": []})

    with pytest.raises(KeyError):
        get_role_management_policy_id(client, "role-abc")


def test_configure_role_activation_policy_requires_approvers_when_approval_required():
    client = MagicMock()
    with pytest.raises(ValueError):
        configure_role_activation_policy(
            client, "role-abc", require_approval=True, approver_ids=None
        )


def test_configure_role_activation_policy_patches_expiration_enablement_approval():
    client = MagicMock()
    # First GET resolves the policy id; second GET (inside _approver_ref)
    # probes whether the approver is a group — say yes.
    client.get.side_effect = [
        _mock_response(200, {"value": [{"policyId": "policy-123"}]}),
        _mock_response(200, {"id": "approvers-group-1"}),
    ]
    client.patch.return_value = _mock_response(200)

    result = configure_role_activation_policy(
        client,
        "role-abc",
        max_activation_hours=2,
        require_mfa=True,
        require_justification=True,
        require_approval=True,
        approver_ids=["approvers-group-1"],
    )

    assert result.status == "ok"
    assert result.policy_id == "policy-123"
    assert client.patch.call_count == 3

    calls = {c.args[0]: c.kwargs["json"] for c in client.patch.call_args_list}

    expiration = calls["/policies/roleManagementPolicies/policy-123/rules/Expiration_EndUser_Assignment"]
    assert expiration["isExpirationRequired"] is True
    assert expiration["maximumDuration"] == f"PT{MAX_ACTIVATION_HOURS}H"

    enablement = calls["/policies/roleManagementPolicies/policy-123/rules/Enablement_EndUser_Assignment"]
    assert "MultiFactorAuthentication" in enablement["enabledRules"]
    assert "Justification" in enablement["enabledRules"]

    approval = calls["/policies/roleManagementPolicies/policy-123/rules/Approval_EndUser_Assignment"]
    assert approval["setting"]["isApprovalRequired"] is True
    stage = approval["setting"]["approvalStages"][0]
    assert stage["primaryApprovers"][0]["id"] == "approvers-group-1"
    assert stage["primaryApprovers"][0]["@odata.type"] == "#microsoft.graph.groupMembers"


def test_configure_role_activation_policy_without_approval_sends_empty_stages():
    client = MagicMock()
    client.get.return_value = _mock_response(200, {"value": [{"policyId": "policy-123"}]})
    client.patch.return_value = _mock_response(200)

    configure_role_activation_policy(
        client, "role-abc", require_approval=False, approver_ids=None
    )

    calls = {c.args[0]: c.kwargs["json"] for c in client.patch.call_args_list}
    approval = calls["/policies/roleManagementPolicies/policy-123/rules/Approval_EndUser_Assignment"]
    assert approval["setting"]["isApprovalRequired"] is False
    assert approval["setting"]["approvalStages"] == []
