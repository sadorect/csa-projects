"""Unit tests for governance/licensing.py. GraphClient is mocked throughout —
these verify the payloads/filtering logic this module builds, not real
Microsoft Graph behavior, so they run without network access or credentials."""

import csv
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

from onboarding.governance.licensing import (
    ENTRA_ID_P1_SKU_ID,
    assign_p1_licenses_from_csv,
    build_sku_inventory_report,
    find_unused_licenses,
    get_available_units,
    reclaim_unused_licenses,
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


def _iso(days_ago: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=days_ago)).isoformat().replace("+00:00", "Z")


def test_get_available_units_subtracts_consumed_from_enabled():
    client = MagicMock()
    client.get.return_value = _mock_response(
        200,
        {
            "value": [
                {"skuId": ENTRA_ID_P1_SKU_ID, "prepaidUnits": {"enabled": 100}, "consumedUnits": 42}
            ]
        },
    )

    assert get_available_units(client, ENTRA_ID_P1_SKU_ID) == 58


def test_assign_p1_licenses_from_csv_dry_run_does_not_call_assign_license(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    csv_path = tmp_path / "assign.csv"
    csv_path.write_text("userPrincipalName\nchloe.mahomed@contoso.co.za\n")

    client = MagicMock()
    client.get.side_effect = [
        _mock_response(200, {"value": [{"skuId": ENTRA_ID_P1_SKU_ID, "prepaidUnits": {"enabled": 10}, "consumedUnits": 0}]}),
        _mock_response(200, {"id": "user-1", "userPrincipalName": "chloe.mahomed@contoso.co.za"}),
    ]

    records = assign_p1_licenses_from_csv(client, str(csv_path), dry_run=True)

    assert records[0].status == "dry-run"
    client.post.assert_not_called()


def test_assign_p1_licenses_from_csv_skips_when_capacity_exhausted(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    csv_path = tmp_path / "assign.csv"
    csv_path.write_text("userPrincipalName\nchloe.mahomed@contoso.co.za\n")

    client = MagicMock()
    client.get.side_effect = [
        _mock_response(200, {"value": [{"skuId": ENTRA_ID_P1_SKU_ID, "prepaidUnits": {"enabled": 1}, "consumedUnits": 1}]}),
        _mock_response(200, {"id": "user-1", "userPrincipalName": "chloe.mahomed@contoso.co.za"}),
    ]

    records = assign_p1_licenses_from_csv(client, str(csv_path), dry_run=True)

    assert records[0].status == "skipped"
    assert "capacity" in records[0].detail or "remaining" in records[0].detail


def test_assign_p1_licenses_from_csv_errors_on_unknown_user(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    csv_path = tmp_path / "assign.csv"
    csv_path.write_text("userPrincipalName\nghost.user@contoso.co.za\n")

    client = MagicMock()
    client.get.side_effect = [
        _mock_response(200, {"value": [{"skuId": ENTRA_ID_P1_SKU_ID, "prepaidUnits": {"enabled": 10}, "consumedUnits": 0}]}),
        _mock_response(404),
    ]

    records = assign_p1_licenses_from_csv(client, str(csv_path), dry_run=True)

    assert records[0].status == "error"
    assert "not found" in records[0].detail


def test_build_sku_inventory_report_writes_expected_columns(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    client = MagicMock()
    client.get.return_value = _mock_response(
        200,
        {
            "value": [
                {
                    "skuId": ENTRA_ID_P1_SKU_ID,
                    "skuPartNumber": "AAD_PREMIUM",
                    "capabilityStatus": "Enabled",
                    "prepaidUnits": {"enabled": 50},
                    "consumedUnits": 33,
                }
            ]
        },
    )

    out_path = build_sku_inventory_report(client)

    with out_path.open() as f:
        rows = list(csv.DictReader(f))
    assert rows[0]["skuPartNumber"] == "AAD_PREMIUM"
    assert rows[0]["availableUnits"] == "17"


def test_find_unused_licenses_flags_never_signed_in_and_stale_users():
    client = MagicMock()
    client.get.return_value = _mock_response(
        200,
        {
            "value": [
                {
                    "id": "u1",
                    "userPrincipalName": "never.signed.in@contoso.co.za",
                    "accountEnabled": True,
                    "assignedLicenses": [{"skuId": ENTRA_ID_P1_SKU_ID}],
                    "signInActivity": {},
                },
                {
                    "id": "u2",
                    "userPrincipalName": "stale.user@contoso.co.za",
                    "accountEnabled": True,
                    "assignedLicenses": [{"skuId": ENTRA_ID_P1_SKU_ID}],
                    "signInActivity": {"lastSignInDateTime": _iso(90)},
                },
                {
                    "id": "u3",
                    "userPrincipalName": "active.user@contoso.co.za",
                    "accountEnabled": True,
                    "assignedLicenses": [{"skuId": ENTRA_ID_P1_SKU_ID}],
                    "signInActivity": {"lastSignInDateTime": _iso(1)},
                },
                {
                    "id": "u4",
                    "userPrincipalName": "no.license.user@contoso.co.za",
                    "accountEnabled": True,
                    "assignedLicenses": [],
                    "signInActivity": {},
                },
            ]
        },
    )

    unused = find_unused_licenses(client, ENTRA_ID_P1_SKU_ID, inactivity_days=30)
    upns = {h.user_principal_name for h in unused}

    assert upns == {"never.signed.in@contoso.co.za", "stale.user@contoso.co.za"}


def test_reclaim_unused_licenses_dry_run_does_not_remove_or_assign(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    client = MagicMock()
    client.get.return_value = _mock_response(
        200,
        {
            "value": [
                {
                    "id": "u1",
                    "userPrincipalName": "stale.user@contoso.co.za",
                    "accountEnabled": True,
                    "assignedLicenses": [{"skuId": ENTRA_ID_P1_SKU_ID}],
                    "signInActivity": {"lastSignInDateTime": _iso(90)},
                }
            ]
        },
    )

    records = reclaim_unused_licenses(client, ENTRA_ID_P1_SKU_ID, inactivity_days=30, dry_run=True)

    assert records[0].status == "dry-run"
    assert records[0].userPrincipalName == "stale.user@contoso.co.za"
    client.post.assert_not_called()


def test_reclaim_unused_licenses_live_removes_and_reassigns(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    client = MagicMock()
    # First GET (inside find_unused_licenses -> _iter_users_with_activity)
    # returns the stale holder; second GET resolves the reassignment target.
    client.get.side_effect = [
        _mock_response(
            200,
            {
                "value": [
                    {
                        "id": "u1",
                        "userPrincipalName": "stale.user@contoso.co.za",
                        "accountEnabled": True,
                        "assignedLicenses": [{"skuId": ENTRA_ID_P1_SKU_ID}],
                        "signInActivity": {"lastSignInDateTime": _iso(90)},
                    }
                ]
            },
        ),
        _mock_response(200, {"id": "u2", "userPrincipalName": "new.hire@contoso.co.za"}),
    ]
    client.post.return_value = _mock_response(200)

    records = reclaim_unused_licenses(
        client,
        ENTRA_ID_P1_SKU_ID,
        inactivity_days=30,
        reassign_to_upns=["new.hire@contoso.co.za"],
        dry_run=False,
    )

    actions = {(r.action, r.userPrincipalName): r.status for r in records}
    assert actions[("reclaim_license", "stale.user@contoso.co.za")] == "ok"
    assert actions[("reassign_license", "new.hire@contoso.co.za")] == "ok"
    assert client.post.call_count == 2  # one removeLicenses, one addLicenses
