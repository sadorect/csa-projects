from unittest.mock import MagicMock

from onboarding.provisioning import HireRecord, create_user, update_user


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
