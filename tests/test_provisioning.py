"""Unit tests for provisioning.py. GraphClient is mocked throughout — these
tests verify the payloads/HTTP verbs built by provisioning.py, not any real
Microsoft Graph behavior, so they run without network access or credentials."""

from unittest.mock import MagicMock

from onboarding.iam.admin_units import add_member_to_admin_unit
from onboarding.provisioning import HireRecord, assign_manager, create_user, update_user


def _mock_response(status_code=200, json_body=None, text=""):
    """Builds a MagicMock standing in for a requests.Response, wired up so
    provisioning._call's success/failure branching (checks on .ok, then
    calls .raise_for_status()) behaves the same as it would against a real
    HTTP response for the given status_code."""
    resp = MagicMock()
    resp.status_code = status_code
    resp.ok = 200 <= status_code < 300
    resp.text = text
    resp.json.return_value = json_body or {}
    resp.raise_for_status.side_effect = (
        None if resp.ok else Exception(f"HTTP {status_code}")
    )
    return resp


def test_create_user_forces_password_change():
    client = MagicMock()
    client.post.return_value = _mock_response(201, {"id": "abc123"})

    hire = HireRecord(
        display_name="Test User",
        given_name="Test",
        surname="User",
        user_principal_name="test.user@contoso.co.za",
        department="Finance",
        job_title="Accountant",
        manager_upn=None,
        usage_location="ZA",
    )
    create_user(client, hire)

    _, kwargs = client.post.call_args
    payload = kwargs["json"]
    assert payload["passwordProfile"]["forceChangePasswordNextSignIn"] is True
    assert len(payload["passwordProfile"]["password"]) >= 14


def test_update_user_calls_patch_with_attributes():
    client = MagicMock()
    client.patch.return_value = _mock_response(200)

    update_user(client, "abc123", {"jobTitle": "Senior Accountant"})

    client.patch.assert_called_once_with(
        "/users/abc123", json={"jobTitle": "Senior Accountant"}
    )


def test_assign_manager_uses_put_not_patch():
    # Graph's /manager/$ref endpoint only accepts GET/POST/PUT/DELETE — PATCH returns a 405.
    client = MagicMock()
    client.put.return_value = _mock_response(204)

    assign_manager(client, "abc123", "manager456")

    client.put.assert_called_once_with(
        "/users/abc123/manager/$ref",
        json={"@odata.id": "https://graph.microsoft.com/v1.0/users/manager456"},
    )
    client.patch.assert_not_called()


def test_add_member_to_admin_unit_posts_ref():
    # Both users and groups are directoryObjects, so the member add targets
    # /directoryObjects/{id} regardless of the object's type.
    client = MagicMock()
    client.post.return_value = _mock_response(204)

    add_member_to_admin_unit(client, "au789", "user456")

    client.post.assert_called_once_with(
        "/directory/administrativeUnits/au789/members/$ref",
        json={"@odata.id": "https://graph.microsoft.com/v1.0/directoryObjects/user456"},
    )
