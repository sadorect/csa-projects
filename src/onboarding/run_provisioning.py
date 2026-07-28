"""Orchestrates end-to-end onboarding: ingest CSV -> create user -> assign
manager -> add to department group -> assign license.

Defaults to --dry-run (no Graph calls; payloads are logged and a report is
written to reports/). Pass --live to execute against the tenant configured
in .env. Directory role assignment (rbac.resolve_role) is reported but not
executed — no Graph call for role assignment exists yet. License assignment
is capped at whatever capacity the tenant actually has (see
governance/licensing.get_available_units); once exhausted, remaining rows
are reported as skipped rather than erroring or oversubscribing.
"""

from __future__ import annotations

import argparse
import csv as csv_module
import os
import stat
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from .config import get_settings, get_tenant_ids
from .csv_ingest import ingest_csv
from .governance.licensing import ENTRA_ID_GOVERNANCE_SKU_ID, get_available_units
from .iam.admin_units import add_member_to_admin_unit
from .iam.rbac import resolve_role
from .passwords import generate_temp_password
from .provisioning import (
    HireRecord,
    assign_license,
    assign_manager,
    add_to_group,
    create_user,
    get_user_by_upn,
)
from .reporting import configure_logging, logger


@dataclass
class RunRecord:
    """One row of the audit report (reports/provisioning-*.csv): which
    action was attempted for which user, and its outcome. `status` is one
    of "ok" / "error" / "skipped" / "dry-run" / "not-executed" depending on
    the action — see the calling code below for what each means in context."""

    userPrincipalName: str
    action: str
    status: str
    detail: str


@dataclass
class Credential:
    """One row of the credentials report (reports/credentials-*.csv) — the
    temp password generated for a newly created user. Captured separately
    from RunRecord because Graph never echoes the password back in its
    response, so this is the only place it's recorded."""

    userPrincipalName: str
    temp_password: str


def _remap_domain(upn: str, tenant_domain: str) -> str:
    """The CSV's UPNs use the case-study company's domain (contoso.co.za),
    which is not a verified domain on the real tenant — Graph rejects
    create_user otherwise. Swap in the tenant's actual verified domain,
    keeping the local part (and therefore mailNickname) unchanged."""
    local_part = upn.split("@")[0]
    return f"{local_part}@{tenant_domain}"


def _hire_from_row(row, tenant_domain: str) -> HireRecord:
    """Convert one validated CSV row (a pandas Series) into a HireRecord,
    remapping both the user's own UPN and their manager's UPN to the real
    tenant domain. `pd.isna` (not a truthiness check) is required here
    because pandas represents a blank managerUPN cell as float NaN, and NaN
    is truthy in Python — an earlier version of this code used `row.get(...)
    or None`, which let department heads' missing manager come through as
    the literal string "nan" instead of None."""
    manager_upn = row.get("managerUPN")
    if pd.isna(manager_upn):
        manager_upn = None
    else:
        manager_upn = _remap_domain(manager_upn, tenant_domain)
    return HireRecord(
        display_name=row["displayName"],
        given_name=row["givenName"],
        surname=row["surname"],
        user_principal_name=_remap_domain(row["userPrincipalName"], tenant_domain),
        department=row["department"],
        job_title=row["jobTitle"],
        manager_upn=manager_upn,
        usage_location=row["usageLocation"],
    )


def run(dry_run: bool = True) -> list[RunRecord]:
    """Entry point for the full CSV -> Graph provisioning pipeline.

    dry_run=True (the default) does zero Graph calls: no GraphClient is even
    constructed, so a missing/invalid .env can't block a preview. dry_run=False
    requires tenant_ids.local.json (from bootstrap_directory.bootstrap()) to
    already have a tenant_domain and department group IDs.

    Every row's outcome — success, failure, or skip — is accumulated in
    `records`/`credentials` and always flushed to reports/ in the `finally`
    block below, even if the run crashes or is interrupted partway through,
    since partial progress against a live tenant still needs an audit trail.
    """
    configure_logging()
    settings = get_settings()
    tenant_ids = get_tenant_ids()
    if not tenant_ids.tenant_domain:
        raise RuntimeError("tenant_domain not set in tenant_ids.local.json")

    client = None
    remaining_license_units = None
    if not dry_run:
        from .graph_client import GraphClient

        client = GraphClient()
        # Checked once up front (not per-user) so the whole run has a
        # consistent view of capacity, rather than re-querying Graph 100 times.
        remaining_license_units = get_available_units(client, ENTRA_ID_GOVERNANCE_SKU_ID)
        logger.info("license capacity: %d units available for this run", remaining_license_units)

    result = ingest_csv(settings.csv_path)
    logger.info(
        "ingest complete: clean=%d rejected=%d (dry_run=%s)",
        len(result.clean), len(result.rejected), dry_run,
    )

    records: list[RunRecord] = []
    credentials: list[Credential] = []
    upn_to_id: dict[str, str] = {}
    # A mutable dict (rather than a plain int) so _provision_rows can
    # decrement the shared counter across iterations without needing to
    # return a value back up to this function each time.
    license_state = {"remaining": remaining_license_units}

    try:
        _provision_rows(result.clean, tenant_ids.tenant_domain, tenant_ids, client, dry_run, records, credentials, upn_to_id, license_state)

        for _, row in result.rejected.iterrows():
            records.append(RunRecord(row.get("userPrincipalName", "<unknown>"), "ingest", "rejected", row.get("reason", "")))
    finally:
        # Always save what we have, even on a mid-run crash or Ctrl+C —
        # partial progress against a live tenant still needs an audit trail.
        _write_report(records, dry_run)
        if credentials:
            _write_credentials(credentials, dry_run)

    return records


def _provision_rows(clean_df, tenant_domain, tenant_ids, client, dry_run, records, credentials, upn_to_id, license_state) -> None:
    """Runs the five-step pipeline for every validated CSV row, in file
    order: create the user, assign their manager, add them to their
    department group, note any directory role they'd need, and assign a
    license if capacity allows. Each step is independent — a failure in one
    (e.g. no license units left) doesn't stop the later steps for that same
    user, or block any other user's row. `upn_to_id` accumulates as we go so
    that a manager listed earlier in the CSV is already resolvable by the
    time a later row references them (see the assign_manager step below);
    `tenant_domain`, `tenant_ids`, `client`, and `license_state` are the
    shared run-level context threaded through from run()."""
    for _, row in clean_df.iterrows():
        hire = _hire_from_row(row, tenant_domain)
        upn = hire.user_principal_name
        source_upn = row["userPrincipalName"]

        # --- Step 1: create the user (or find it, if this row already
        # succeeded in an earlier run) ---
        if dry_run:
            user_id = f"DRY-RUN-{upn}"
            logger.info("[dry-run] would create_user: %s", asdict(hire))
            records.append(RunRecord(upn, "create_user", "dry-run", f"payload={asdict(hire)} source_upn={source_upn}"))
        else:
            temp_password = generate_temp_password()
            try:
                created = create_user(client, hire, temp_password=temp_password)
                user_id = created["id"]
                records.append(RunRecord(upn, "create_user", "ok", f"id={user_id} source_upn={source_upn}"))
                credentials.append(Credential(upn, temp_password))
            except Exception as exc:  # noqa: BLE001 - logged uniformly by _call, recorded here too
                # create_user can fail for two very different reasons: a
                # genuine Graph error, or simply "this user already exists"
                # (e.g. re-running after a partial prior run). Distinguish
                # by looking the UPN up directly rather than parsing the
                # error message — if found, treat it as success-with-reuse
                # instead of an error, which is what makes re-running this
                # script safe.
                existing = get_user_by_upn(client, upn)
                if existing is None:
                    records.append(RunRecord(upn, "create_user", "error", str(exc)))
                    continue
                user_id = existing["id"]
                records.append(RunRecord(upn, "create_user", "skipped", f"already exists id={user_id} source_upn={source_upn}"))

        upn_to_id[upn] = user_id

        # --- Step 2: assign manager, if the CSV specifies one ---
        if hire.manager_upn:
            manager_id = upn_to_id.get(hire.manager_upn)
            if manager_id is None:
                # Only happens if the manager's row was rejected by
                # csv_ingest or appears later in the CSV than their report —
                # this pipeline is single-pass, not two-phase, so it can't
                # forward-reference a manager it hasn't processed yet.
                records.append(
                    RunRecord(upn, "assign_manager", "skipped", f"manager {hire.manager_upn} not yet created in this run")
                )
            elif dry_run:
                logger.info("[dry-run] would assign_manager: %s -> %s", upn, hire.manager_upn)
                records.append(RunRecord(upn, "assign_manager", "dry-run", f"manager_upn={hire.manager_upn}"))
            else:
                try:
                    assign_manager(client, user_id, manager_id)
                    records.append(RunRecord(upn, "assign_manager", "ok", f"manager_upn={hire.manager_upn}"))
                except Exception as exc:  # noqa: BLE001
                    records.append(RunRecord(upn, "assign_manager", "error", str(exc)))

        # --- Step 3: add to department security group ---
        group_id = tenant_ids.department_group_ids.get(hire.department)
        if group_id is None:
            records.append(RunRecord(upn, "add_to_group", "skipped", f"no group ID configured for {hire.department}"))
        elif dry_run:
            logger.info("[dry-run] would add_to_group: %s -> %s", upn, hire.department)
            records.append(RunRecord(upn, "add_to_group", "dry-run", f"department={hire.department}"))
        else:
            try:
                add_to_group(client, group_id, user_id)
                records.append(RunRecord(upn, "add_to_group", "ok", f"department={hire.department}"))
            except Exception as exc:  # noqa: BLE001
                # A 400 here commonly just means "already a member" (e.g. a
                # re-run) — non-fatal, recorded and left for a human/report
                # reader to interpret rather than parsed and special-cased.
                records.append(RunRecord(upn, "add_to_group", "error", str(exc)))

        # --- Step 4: directory role — reported only, not assigned. No
        # Graph call for role assignment exists yet, so this just surfaces
        # what *should* happen for a human to action separately. ---
        role = resolve_role(hire.job_title)
        if role is not None:
            records.append(
                RunRecord(upn, "role_assignment", "not-executed", f"would need {role.role_name} ({role.scope}) — no Graph call wired yet")
            )

        # --- Step 5: license assignment, capped at whatever capacity
        # remains in the tenant (checked once at the start of run()) ---
        if dry_run:
            logger.info("[dry-run] would assign_license: %s", upn)
            records.append(RunRecord(upn, "assign_license", "dry-run", f"sku_id={ENTRA_ID_GOVERNANCE_SKU_ID}"))
        elif license_state["remaining"] <= 0:
            records.append(RunRecord(upn, "assign_license", "skipped", "no license units remaining"))
        else:
            try:
                assign_license(client, user_id, ENTRA_ID_GOVERNANCE_SKU_ID)
                license_state["remaining"] -= 1
                records.append(RunRecord(upn, "assign_license", "ok", f"sku_id={ENTRA_ID_GOVERNANCE_SKU_ID}"))
            except Exception as exc:  # noqa: BLE001
                records.append(RunRecord(upn, "assign_license", "error", str(exc)))

        # --- Step 6: add the user as a direct member of their department's
        # Administrative Unit, so an AU-scoped admin can manage this account.
        # AU membership does NOT cascade from the department group (Step 3),
        # so each user is added individually here. Note this only puts the
        # account inside the boundary — a directory-role assignment scoped to
        # the AU is still needed to grant actual admin rights (same gap as
        # Step 4's role_assignment). ---
        admin_unit_id = tenant_ids.department_admin_unit_ids.get(hire.department)
        if admin_unit_id is None:
            records.append(RunRecord(upn, "add_to_admin_unit", "skipped", f"no admin unit ID configured for {hire.department}"))
        elif dry_run:
            logger.info("[dry-run] would add_to_admin_unit: %s -> %s", upn, hire.department)
            records.append(RunRecord(upn, "add_to_admin_unit", "dry-run", f"department={hire.department}"))
        else:
            try:
                add_member_to_admin_unit(client, admin_unit_id, user_id)
                records.append(RunRecord(upn, "add_to_admin_unit", "ok", f"department={hire.department}"))
            except Exception as exc:  # noqa: BLE001
                # A 400 here commonly just means "already a member" (re-run) —
                # non-fatal, recorded for a human/report reader to interpret.
                records.append(RunRecord(upn, "add_to_admin_unit", "error", str(exc)))


def _write_report(records: list[RunRecord], dry_run: bool) -> Path:
    """Writes the full per-action audit trail (one row per RunRecord) to a
    timestamped CSV under reports/ (gitignored). Filename encodes dry-run
    vs. live so a preview never gets mistaken for a real run's record."""
    reports_dir = Path("reports")
    reports_dir.mkdir(exist_ok=True)
    suffix = "dry-run" if dry_run else "live"
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_path = reports_dir / f"provisioning-{suffix}-{timestamp}.csv"

    with out_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv_module.DictWriter(f, fieldnames=["userPrincipalName", "action", "status", "detail"])
        writer.writeheader()
        for record in records:
            writer.writerow(asdict(record))

    logger.info("report written to %s", out_path)
    return out_path


def _write_credentials(credentials: list[Credential], dry_run: bool) -> Path:
    """Writes generated temp passwords to their own file, since Graph never
    returns them and this is the only chance to capture them for hand-off.
    More sensitive than the audit report, so it gets owner-only permissions
    on top of reports/ already being gitignored."""
    reports_dir = Path("reports")
    reports_dir.mkdir(exist_ok=True)
    suffix = "dry-run" if dry_run else "live"
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_path = reports_dir / f"credentials-{suffix}-{timestamp}.csv"

    with out_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv_module.DictWriter(f, fieldnames=["userPrincipalName", "temp_password"])
        writer.writeheader()
        for cred in credentials:
            writer.writerow(asdict(cred))

    try:
        os.chmod(out_path, stat.S_IRUSR | stat.S_IWUSR)
    except OSError:
        pass  # best-effort on platforms/filesystems that don't support POSIX perms (e.g. Windows)

    logger.info("credentials written to %s — hand off and delete", out_path)
    return out_path


def create_test_user() -> dict:
    """Create a single synthetic, disposable account against the live tenant
    in .env, to validate the Graph create_user path without touching any
    real hire from the CSV. Not part of the onboarding batch — delete it
    manually once you've confirmed it landed correctly."""
    configure_logging()
    tenant_domain = get_tenant_ids().tenant_domain
    if not tenant_domain:
        raise RuntimeError("tenant_domain not set in tenant_ids.local.json")

    from .graph_client import GraphClient

    client = GraphClient()
    hire = HireRecord(
        display_name="Onboarding Automation Test User",
        given_name="Onboarding",
        surname="TestUser",
        user_principal_name=f"onboarding.test.user@{tenant_domain}",
        department="Information Technology",
        job_title="Test Account — safe to delete",
        manager_upn=None,
        usage_location="ZA",
    )

    temp_password = generate_temp_password()
    created = create_user(client, hire, temp_password=temp_password)
    record = RunRecord(hire.user_principal_name, "create_test_user", "ok", f"id={created['id']}")
    _write_report([record], dry_run=False)
    _write_credentials([Credential(hire.user_principal_name, temp_password)], dry_run=False)
    logger.info("live test user created: upn=%s id=%s", hire.user_principal_name, created["id"])
    return created


def main() -> None:
    """CLI entrypoint when this module is run directly (python -m
    onboarding.run_provisioning). Normally invoked instead via `python -m
    onboarding provision`, which delegates to run()/create_test_user() the
    same way — this exists mainly so the module is independently runnable."""
    parser = argparse.ArgumentParser(description="Provision users from the HR onboarding CSV")
    parser.add_argument("--live", action="store_true", help="Execute real Graph calls (default is dry-run)")
    parser.add_argument(
        "--test-user",
        action="store_true",
        help="Create one synthetic disposable account against the live tenant instead of processing the CSV",
    )
    args = parser.parse_args()
    if args.test_user:
        create_test_user()
    else:
        run(dry_run=not args.live)


if __name__ == "__main__":
    main()
