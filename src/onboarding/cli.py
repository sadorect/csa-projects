"""Entrypoint: python -m onboarding <command>

Commands:
  ingest              — validate data/new_hires.csv and print a summary (no Graph calls)
  bootstrap-directory — create department groups + admin units, write tenant_ids.local.json
                         (dry-run by default; pass --live to execute real Graph calls)
  provision           — ingest + create users/assign manager/add to group (dry-run by
                         default; pass --live to execute real Graph calls)
  configure-jit       — set 2h-max/MFA/justification/approval activation policy on one
                         privileged role (Day 9 tasks 1-2; always a live Graph call)
  license-assign      — assign the Entra ID P1 SKU to every UPN in a CSV (Day 9 task 3;
                         dry-run by default, pass --live to execute real Graph calls)
  license-inventory   — export SKU-level + per-user license reports to reports/ (Day 9 task 4)
  license-unused      — list P1 holders inactive past a threshold, no changes made (Day 9 task 5)
  license-reclaim     — remove + optionally reassign licenses from inactive holders (Day 9
                         task 6; dry-run by default, pass --live to execute real Graph calls)
"""

from __future__ import annotations

import argparse

from .csv_ingest import ingest_csv
from .config import get_settings
from .reporting import configure_logging, logger


def main() -> None:
    """Parses argv and dispatches to the relevant module. The heavier
    modules (bootstrap_directory, run_provisioning) are imported lazily
    inside each branch rather than at module load time, so `onboarding
    ingest` — which never touches Graph — doesn't pay the cost of importing
    azure-identity/tenacity, and works even without a configured .env."""
    configure_logging()
    parser = argparse.ArgumentParser(prog="onboarding")
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("ingest", help="validate the HR CSV")

    bootstrap_parser = subparsers.add_parser("bootstrap-directory", help="create department groups + admin units")
    bootstrap_parser.add_argument("--live", action="store_true", help="execute real Graph calls (default is dry-run)")

    provision_parser = subparsers.add_parser("provision", help="provision users from the HR CSV")
    provision_parser.add_argument("--live", action="store_true", help="execute real Graph calls (default is dry-run)")
    provision_parser.add_argument(
        "--test-user",
        action="store_true",
        help="create one synthetic disposable account against the live tenant instead of processing the CSV",
    )

    jit_parser = subparsers.add_parser("configure-jit", help="set activation policy on one privileged role")
    jit_parser.add_argument("--role-id", required=True, help="roleDefinitionId of the directory role, e.g. Global Administrator's GUID")
    jit_parser.add_argument("--max-hours", type=int, default=2, help="maximum activation duration in hours (default: 2)")
    jit_parser.add_argument("--approver-id", action="append", dest="approver_ids", help="user/group object ID to add as an approver (repeatable)")
    jit_parser.add_argument("--no-approval", action="store_true", help="do not require approval to activate")

    license_assign_parser = subparsers.add_parser("license-assign", help="assign Entra ID P1 to every UPN in a CSV")
    license_assign_parser.add_argument("--csv", required=True, help="path to a CSV with a userPrincipalName column")
    license_assign_parser.add_argument("--live", action="store_true", help="execute real Graph calls (default is dry-run)")

    subparsers.add_parser("license-inventory", help="export SKU + per-user license reports to reports/")

    license_unused_parser = subparsers.add_parser("license-unused", help="list P1 holders inactive past a threshold")
    license_unused_parser.add_argument("--days", type=int, default=30, help="inactivity threshold in days (default: 30)")

    license_reclaim_parser = subparsers.add_parser("license-reclaim", help="remove + optionally reassign licenses from inactive holders")
    license_reclaim_parser.add_argument("--days", type=int, default=30, help="inactivity threshold in days (default: 30)")
    license_reclaim_parser.add_argument("--reassign-to", action="append", dest="reassign_upns", help="UPN to reassign a freed license to, in order (repeatable)")
    license_reclaim_parser.add_argument("--live", action="store_true", help="execute real Graph calls (default is dry-run)")

    args = parser.parse_args()

    if args.command == "ingest":
        # Read-only preview: validates the CSV and reports clean/rejected
        # counts, with no Graph calls and no live-tenant dependency at all.
        settings = get_settings()
        result = ingest_csv(settings.csv_path)
        logger.info("clean=%d rejected=%d", len(result.clean), len(result.rejected))
        if len(result.rejected):
            print(result.rejected)
    elif args.command == "bootstrap-directory":
        from .bootstrap_directory import bootstrap

        bootstrap(dry_run=not args.live)
    elif args.command == "provision":
        from .run_provisioning import create_test_user, run

        if args.test_user:
            # One synthetic account against the live tenant, to validate the
            # Graph create_user path without touching any real hire from
            # the CSV. Always live — dry-run doesn't apply to this mode.
            create_test_user()
        else:
            run(dry_run=not args.live)
    elif args.command == "configure-jit":
        from .governance.jit import configure_role_activation_policy
        from .graph_client import GraphClient

        client = GraphClient()
        result = configure_role_activation_policy(
            client,
            role_definition_id=args.role_id,
            max_activation_hours=args.max_hours,
            require_approval=not args.no_approval,
            approver_ids=args.approver_ids,
        )
        logger.info("configure-jit: %s", result)
    elif args.command == "license-assign":
        from .governance.licensing import assign_p1_licenses_from_csv
        from .graph_client import GraphClient

        client = GraphClient()
        records = assign_p1_licenses_from_csv(client, args.csv, dry_run=not args.live)
        ok = sum(1 for r in records if r.status == "ok")
        logger.info("license-assign: %d/%d succeeded (dry_run=%s)", ok, len(records), not args.live)
    elif args.command == "license-inventory":
        from .governance.licensing import build_sku_inventory_report, build_user_license_utilisation_report
        from .graph_client import GraphClient

        client = GraphClient()
        build_sku_inventory_report(client)
        build_user_license_utilisation_report(client)
    elif args.command == "license-unused":
        from .governance.licensing import ENTRA_ID_P1_SKU_ID, find_unused_licenses
        from .graph_client import GraphClient

        client = GraphClient()
        unused = find_unused_licenses(client, ENTRA_ID_P1_SKU_ID, inactivity_days=args.days)
        for holder in unused:
            print(f"{holder.user_principal_name}\tlast_sign_in={holder.last_sign_in}")
        logger.info("license-unused: %d inactive holders (threshold=%d days)", len(unused), args.days)
    elif args.command == "license-reclaim":
        from .governance.licensing import ENTRA_ID_P1_SKU_ID, reclaim_unused_licenses
        from .graph_client import GraphClient

        client = GraphClient()
        records = reclaim_unused_licenses(
            client,
            ENTRA_ID_P1_SKU_ID,
            inactivity_days=args.days,
            reassign_to_upns=args.reassign_upns,
            dry_run=not args.live,
        )
        logger.info("license-reclaim: %d actions recorded (dry_run=%s)", len(records), not args.live)


if __name__ == "__main__":
    main()
