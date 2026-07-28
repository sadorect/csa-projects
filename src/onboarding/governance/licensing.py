"""License governance — assignment, inventory, utilisation, reclamation (Day 9, tasks 3-6).

The actual per-user assignLicense/removeLicense Graph calls live in
provisioning.py (assign_license / remove_license); this module owns SKU
identity, capacity checks, reporting, and the reclamation policy that decide
*when* those calls should happen.

Requires User.Read.All (or User.ReadWrite.All) and AuditLog.Read.All Graph
application permissions — AuditLog.Read.All specifically because
find_unused_licenses relies on the `signInActivity` property on /users,
which Graph only returns to callers holding that scope.
"""

from __future__ import annotations

import csv as csv_module
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ..graph_client import GraphClient
from ..provisioning import assign_license, get_user_by_upn, remove_license
from ..reporting import logger

# Standard Microsoft commerce SKU identifiers (skuId is the same across every
# tenant for a given product/plan, so unlike group/AU IDs these aren't
# tenant-identifying and are safe to name directly here).
ENTRA_ID_GOVERNANCE_SKU_ID = "cf6b0d46-4093-4546-a0ab-0b1546dcc10e"  # Microsoft Entra ID Governance
ENTRA_ID_P1_SKU_ID = "41781fb2-bc02-4b7c-bd55-b576c07bb09d"  # Microsoft Entra ID P1 (AAD_PREMIUM)


def get_available_units(client: GraphClient, sku_id: str = ENTRA_ID_GOVERNANCE_SKU_ID) -> int:
    """GET /subscribedSkus — prepaid (enabled) units minus consumed units for the SKU."""
    response = client.get("/subscribedSkus")
    response.raise_for_status()
    for sku in response.json()["value"]:
        if sku["skuId"] == sku_id:
            return sku["prepaidUnits"]["enabled"] - sku["consumedUnits"]
    raise KeyError(f"SKU {sku_id} not found in tenant subscribedSkus")


# --------------------------------------------------------------------------
# Task 3 — automated P1 license assignment per CSV record
# --------------------------------------------------------------------------


@dataclass
class LicenseActionRecord:
    """One row of a license-governance audit trail (assignment, inventory
    scan, or reclamation). Mirrors run_provisioning.RunRecord's shape so the
    reports/ CSVs this module writes stay consistent with the provisioning
    audit trail already produced for Day 4."""

    timestamp: str
    action: str
    userPrincipalName: str
    skuId: str
    status: str
    detail: str


def _record(action: str, upn: str, sku_id: str, status: str, detail: str) -> LicenseActionRecord:
    return LicenseActionRecord(
        timestamp=datetime.now(timezone.utc).isoformat(),
        action=action,
        userPrincipalName=upn,
        skuId=sku_id,
        status=status,
        detail=detail,
    )


def assign_p1_licenses_from_csv(
    client: GraphClient,
    csv_path: str,
    sku_id: str = ENTRA_ID_P1_SKU_ID,
    upn_column: str = "userPrincipalName",
    dry_run: bool = True,
) -> list[LicenseActionRecord]:
    """Read a CSV of one UPN per row (column name `upn_column`) and assign
    `sku_id` to each, capped at whatever capacity the tenant actually has —
    same pattern as run_provisioning._provision_rows step 5, factored out
    here so it can be re-run against an arbitrary CSV of already-provisioned
    users rather than only during initial onboarding.

    dry_run=True (the default) still looks up each user and checks capacity
    against the live tenant — the only thing it skips is the actual
    assignLicense call — so a preview run surfaces "user not found" /
    "no capacity" problems before you commit to --live, same convention as
    run_provisioning.run().

    Every row's outcome is captured in the returned list and also written to
    reports/license-assign-<ts>.csv via write_license_report().
    """
    remaining = get_available_units(client, sku_id)
    logger.info("assign_p1_licenses_from_csv: %d units available for sku=%s", remaining, sku_id)

    records: list[LicenseActionRecord] = []
    with open(csv_path, newline="", encoding="utf-8") as f:
        for row in csv_module.DictReader(f):
            upn = (row.get(upn_column) or "").strip()
            if not upn:
                records.append(_record("assign_license", "<blank>", sku_id, "skipped", "empty UPN column"))
                continue

            user = get_user_by_upn(client, upn)
            if user is None:
                records.append(_record("assign_license", upn, sku_id, "error", "user not found in tenant"))
                continue

            if remaining <= 0:
                records.append(_record("assign_license", upn, sku_id, "skipped", "no license units remaining"))
                continue

            if dry_run:
                remaining -= 1
                records.append(_record("assign_license", upn, sku_id, "dry-run", f"user_id={user['id']}"))
                continue

            try:
                assign_license(client, user["id"], sku_id)
                remaining -= 1
                records.append(_record("assign_license", upn, sku_id, "ok", f"user_id={user['id']}"))
            except Exception as exc:  # noqa: BLE001 - logged uniformly by provisioning._call, recorded here too
                records.append(_record("assign_license", upn, sku_id, "error", str(exc)))

    write_license_report(records, "assign")
    return records


# --------------------------------------------------------------------------
# Task 4 — license inventory + utilisation reporting, exported to CSV
# --------------------------------------------------------------------------


def build_sku_inventory_report(client: GraphClient) -> Path:
    """GET /subscribedSkus for every SKU in the tenant and export prepaid /
    consumed / available units to reports/license-inventory-<ts>.csv — the
    tenant-wide capacity half of task 4."""
    response = client.get("/subscribedSkus")
    response.raise_for_status()
    skus = response.json()["value"]

    reports_dir = Path("reports")
    reports_dir.mkdir(exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_path = reports_dir / f"license-inventory-{timestamp}.csv"

    fieldnames = ["skuId", "skuPartNumber", "capabilityStatus", "enabledUnits", "consumedUnits", "availableUnits"]
    with out_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv_module.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for sku in skus:
            enabled = sku["prepaidUnits"]["enabled"]
            consumed = sku["consumedUnits"]
            writer.writerow(
                {
                    "skuId": sku["skuId"],
                    "skuPartNumber": sku["skuPartNumber"],
                    "capabilityStatus": sku.get("capabilityStatus", ""),
                    "enabledUnits": enabled,
                    "consumedUnits": consumed,
                    "availableUnits": enabled - consumed,
                }
            )

    logger.info("SKU inventory report written to %s (%d SKUs)", out_path, len(skus))
    return out_path


def _iter_users_with_activity(client: GraphClient):
    """Yield every user in the tenant with assignedLicenses and signInActivity
    selected, paginating via @odata.nextLink. signInActivity is only
    returned when explicitly $selected (per Graph docs) and requires
    AuditLog.Read.All — see the module docstring."""
    path = (
        "/users?$select=id,displayName,userPrincipalName,accountEnabled,"
        "assignedLicenses,signInActivity&$top=999"
    )
    while path:
        response = client.get(path)
        response.raise_for_status()
        body = response.json()
        yield from body["value"]
        next_link = body.get("@odata.nextLink")
        # nextLink is a full URL; GraphClient only takes paths relative to
        # GRAPH_BASE_URL, so strip that prefix before looping.
        path = next_link.removeprefix("https://graph.microsoft.com/v1.0") if next_link else None


def build_user_license_utilisation_report(
    client: GraphClient, sku_ids: list[str] | None = None
) -> Path:
    """Per-user utilisation half of task 4: one row per (user, assigned SKU)
    showing last interactive sign-in, exported to
    reports/license-utilisation-<ts>.csv. Restricted to `sku_ids` if given
    (defaults to both SKUs this module knows about) so the report doesn't
    balloon with every Microsoft 365 SKU present in the tenant."""
    sku_ids = sku_ids or [ENTRA_ID_GOVERNANCE_SKU_ID, ENTRA_ID_P1_SKU_ID]
    sku_id_set = set(sku_ids)

    reports_dir = Path("reports")
    reports_dir.mkdir(exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_path = reports_dir / f"license-utilisation-{timestamp}.csv"

    fieldnames = [
        "userPrincipalName", "displayName", "accountEnabled", "skuId",
        "lastSignInDateTime", "lastNonInteractiveSignInDateTime",
    ]
    row_count = 0
    with out_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv_module.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for user in _iter_users_with_activity(client):
            assigned = {lic["skuId"] for lic in user.get("assignedLicenses", [])}
            matched = assigned & sku_id_set
            if not matched:
                continue
            activity = user.get("signInActivity") or {}
            for sku_id in matched:
                writer.writerow(
                    {
                        "userPrincipalName": user["userPrincipalName"],
                        "displayName": user["displayName"],
                        "accountEnabled": user["accountEnabled"],
                        "skuId": sku_id,
                        "lastSignInDateTime": activity.get("lastSignInDateTime", ""),
                        "lastNonInteractiveSignInDateTime": activity.get("lastNonInteractiveSignInDateTime", ""),
                    }
                )
                row_count += 1

    logger.info("license utilisation report written to %s (%d rows)", out_path, row_count)
    return out_path


# --------------------------------------------------------------------------
# Task 5 — unused-license identification by inactivity threshold
# --------------------------------------------------------------------------


@dataclass
class InactiveLicenseHolder:
    user_id: str
    user_principal_name: str
    sku_id: str
    last_sign_in: str | None  # ISO 8601, or None if the user has never signed in


def find_unused_licenses(
    client: GraphClient, sku_id: str, inactivity_days: int = 30
) -> list[InactiveLicenseHolder]:
    """Return every user holding `sku_id` whose most recent interactive
    sign-in (falling back to non-interactive if that's more recent) is older
    than `inactivity_days`, or who has never signed in at all. A never-signed-in
    disabled account still counts as "unused" — accountEnabled is
    deliberately not filtered here, since a disabled-but-still-licensed
    account is exactly the kind of waste this check exists to catch.
    """
    cutoff = datetime.now(timezone.utc) - timedelta(days=inactivity_days)
    unused: list[InactiveLicenseHolder] = []

    for user in _iter_users_with_activity(client):
        assigned = {lic["skuId"] for lic in user.get("assignedLicenses", [])}
        if sku_id not in assigned:
            continue

        activity = user.get("signInActivity") or {}
        candidates = [
            activity.get("lastSignInDateTime"),
            activity.get("lastNonInteractiveSignInDateTime"),
        ]
        timestamps = [datetime.fromisoformat(c.replace("Z", "+00:00")) for c in candidates if c]
        most_recent = max(timestamps) if timestamps else None

        if most_recent is None or most_recent < cutoff:
            unused.append(
                InactiveLicenseHolder(
                    user_id=user["id"],
                    user_principal_name=user["userPrincipalName"],
                    sku_id=sku_id,
                    last_sign_in=most_recent.isoformat() if most_recent else None,
                )
            )

    logger.info(
        "find_unused_licenses: %d holders of sku=%s inactive >= %d days",
        len(unused), sku_id, inactivity_days,
    )
    return unused


# --------------------------------------------------------------------------
# Task 6 — reclamation + reassignment with audit logging
# --------------------------------------------------------------------------


def reclaim_unused_licenses(
    client: GraphClient,
    sku_id: str,
    inactivity_days: int = 30,
    reassign_to_upns: list[str] | None = None,
    dry_run: bool = True,
    actor: str = "onboarding-automation",
) -> list[LicenseActionRecord]:
    """Find every inactive holder of `sku_id` (task 5), remove the license
    from each, and optionally hand the freed units to `reassign_to_upns` in
    order until either the list or the reclaimed count runs out.

    Every removal and reassignment is captured as a LicenseActionRecord
    (actor, timestamp, target, before/after status) and written to
    reports/license-reclaim-<ts>.csv via write_license_report() — this *is*
    the audit log task 6 asks for; there's no separate Entra directory-audit
    entry to write manually, since Graph automatically records the
    underlying assignLicense calls in the tenant's own Entra ID audit log
    (category UserManagement) — this report exists to capture the *business
    reason* (inactivity threshold, initiating actor) that the platform audit
    log doesn't.

    dry_run=True (the default) does not call remove_license/assign_license —
    it reports what would happen, same convention as run_provisioning.run().
    """
    inactive = find_unused_licenses(client, sku_id, inactivity_days)
    records: list[LicenseActionRecord] = []
    reassign_queue = list(reassign_to_upns or [])

    for holder in inactive:
        detail = f"actor={actor} last_sign_in={holder.last_sign_in} inactivity_days={inactivity_days}"
        if dry_run:
            records.append(_record("reclaim_license", holder.user_principal_name, sku_id, "dry-run", detail))
            continue
        try:
            remove_license(client, holder.user_id, sku_id)
            records.append(_record("reclaim_license", holder.user_principal_name, sku_id, "ok", detail))
        except Exception as exc:  # noqa: BLE001
            records.append(_record("reclaim_license", holder.user_principal_name, sku_id, "error", str(exc)))
            continue

        if reassign_queue:
            new_upn = reassign_queue.pop(0)
            reassign_detail = f"actor={actor} reclaimed_from={holder.user_principal_name}"
            new_user = get_user_by_upn(client, new_upn)
            if new_user is None:
                records.append(_record("reassign_license", new_upn, sku_id, "error", "user not found in tenant"))
                continue
            if dry_run:
                records.append(_record("reassign_license", new_upn, sku_id, "dry-run", reassign_detail))
            else:
                try:
                    assign_license(client, new_user["id"], sku_id)
                    records.append(_record("reassign_license", new_upn, sku_id, "ok", reassign_detail))
                except Exception as exc:  # noqa: BLE001
                    records.append(_record("reassign_license", new_upn, sku_id, "error", str(exc)))

    write_license_report(records, "reclaim")
    return records


def write_license_report(records: list[LicenseActionRecord], report_name: str) -> Path:
    """Shared CSV writer for all three license-governance flows above
    (assign / inventory scans call their own writers; assign + reclaim share
    this one). Filename pattern matches run_provisioning._write_report:
    reports/license-<report_name>-<timestamp>.csv, gitignored like the rest
    of reports/."""
    reports_dir = Path("reports")
    reports_dir.mkdir(exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_path = reports_dir / f"license-{report_name}-{timestamp}.csv"

    with out_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv_module.DictWriter(
            f, fieldnames=["timestamp", "action", "userPrincipalName", "skuId", "status", "detail"]
        )
        writer.writeheader()
        for record in records:
            writer.writerow(asdict(record))

    logger.info("license %s report written to %s (%d rows)", report_name, out_path, len(records))
    return out_path
