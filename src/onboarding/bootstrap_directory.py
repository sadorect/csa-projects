"""One-time directory bootstrap: creates the department security groups and
their Administrative Units, then writes the resulting object IDs (plus the
tenant's default verified domain) into tenant_ids.local.json.

Previously done by hand via the portal; this automates it for a fresh
tenant/app registration where those objects don't exist yet. Safe to run
against a tenant that already has them — Graph will reject duplicate
displayName creation with a 400/409, which is reported per-department
rather than silently overwritten.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .iam.admin_units import add_member_to_admin_unit, create_admin_unit
from .iam.groups import DEPARTMENT_GROUPS, admin_unit_display_name, create_department_group
from .reporting import configure_logging, logger

TENANT_IDS_PATH = Path("tenant_ids.local.json")


def get_default_verified_domain(client) -> str:
    """GET /organization — returns the tenant's default verified domain
    (e.g. "contoso.onmicrosoft.com"), used by run_provisioning._remap_domain
    to build real UPNs since the CSV's own domain isn't verified on any
    real tenant. Falls back to the first verified domain if none is
    flagged as default (Graph should always mark exactly one, but this
    avoids a hard failure if that assumption ever doesn't hold)."""
    response = client.get("/organization")
    response.raise_for_status()
    org = response.json()["value"][0]
    for domain in org["verifiedDomains"]:
        if domain.get("isDefault"):
            return domain["name"]
    return org["verifiedDomains"][0]["name"]


def _find_existing(client, path: str, display_name: str) -> str | None:
    """Groups/admin units have no uniqueness constraint on displayName, so a
    plain POST on re-run would create a duplicate rather than conflict.
    Look one up by name first so bootstrap is safe to re-run."""
    response = client.get(path, params={"$filter": f"displayName eq '{display_name}'"})
    response.raise_for_status()
    matches = response.json().get("value", [])
    return matches[0]["id"] if matches else None


def _ensure_group_in_admin_unit(client, admin_unit_id: str, group_id: str) -> None:
    """Idempotently make the department group a direct member of its AU.

    Bootstrap only added the group at AU-creation time before, so AUs that
    already existed in the tenant (created via the portal) stayed empty on a
    re-run. This checks the current members first so an already-scoped group
    isn't re-added (Graph rejects a duplicate member with a 400)."""
    response = client.get(f"/directory/administrativeUnits/{admin_unit_id}/members")
    response.raise_for_status()
    member_ids = {m["id"] for m in response.json().get("value", [])}
    if group_id in member_ids:
        logger.info("group %s already scoped to admin unit %s", group_id, admin_unit_id)
        return
    add_member_to_admin_unit(client, admin_unit_id, group_id)
    logger.info("added group %s to admin unit %s", group_id, admin_unit_id)


def bootstrap(dry_run: bool = True) -> dict:
    """Ensures each in-scope department (iam.groups.DEPARTMENT_GROUPS) has a
    security group and Administrative Unit in the current tenant, then
    (over)writes tenant_ids.local.json with the resulting object IDs plus
    the tenant's default verified domain.

    Idempotent by design: every group/AU is looked up by displayName via
    _find_existing() before creating one, since Graph enforces no
    uniqueness on displayName and a plain POST on re-run would create a
    silent duplicate rather than erroring. IDs are always re-resolved
    against Graph directly (never trusted from a prior tenant_ids.local.json
    on disk) — that file could have been written against a different
    tenant, in which case its cached IDs would point at objects that don't
    exist here.

    AU creation is deliberately non-fatal: it requires a separate Graph
    permission (AdministrativeUnit.ReadWrite.All) that the group-creation
    permission doesn't cover, so a 403 there is caught and reported per
    department rather than aborting the whole run and leaving groups
    uncreated for departments not yet reached.
    """
    configure_logging()

    if dry_run:
        logger.info(
            "[dry-run] would create department groups + admin units for: %s",
            list(DEPARTMENT_GROUPS),
        )
        return {}

    from .graph_client import GraphClient

    client = GraphClient()
    tenant_domain = get_default_verified_domain(client)
    logger.info("tenant default verified domain resolved")

    # Always re-verify against Graph for the tenant these credentials point
    # at right now — never trust IDs cached in a previous tenant_ids.local.json,
    # since that file may have been written against a different tenant.
    department_group_ids: dict[str, str] = {}
    department_admin_unit_ids: dict[str, str] = {}
    admin_unit_errors: dict[str, str] = {}

    for department, display_name in DEPARTMENT_GROUPS.items():
        # --- group: get-or-create ---
        group_id = _find_existing(client, "/groups", display_name)
        if group_id is None:
            group = create_department_group(client, department)
            group_id = group["id"]
            logger.info("created group for %s (id=%s)", department, group_id)
        else:
            logger.info("reusing existing group for %s (id=%s)", department, group_id)
        department_group_ids[department] = group_id

        # --- admin unit: get-or-create, then ensure the group is a member,
        # but tolerate failure throughout (see docstring) ---
        au_display_name = admin_unit_display_name(department)
        admin_unit_id = _find_existing(client, "/directory/administrativeUnits", au_display_name)
        try:
            if admin_unit_id is None:
                admin_unit = create_admin_unit(client, department)
                admin_unit_id = admin_unit["id"]
                logger.info("created admin unit for %s (id=%s)", department, admin_unit_id)
            else:
                logger.info("reusing existing admin unit for %s (id=%s)", department, admin_unit_id)
            _ensure_group_in_admin_unit(client, admin_unit_id, group_id)
        except Exception as exc:  # noqa: BLE001 - AU work needs a separate Graph permission; don't block group/user creation on it
            admin_unit_errors[department] = str(exc)
            logger.error("admin unit setup failed for %s: %s", department, exc)
        if admin_unit_id is not None:
            department_admin_unit_ids[department] = admin_unit_id

    # Written even if some admin units failed — partial progress (all
    # groups, whichever admin units succeeded) is still useful and lets a
    # subsequent run pick up only what's missing rather than starting over.
    data = {
        "tenant_domain": tenant_domain,
        "department_group_ids": department_group_ids,
        "department_admin_unit_ids": department_admin_unit_ids,
    }
    TENANT_IDS_PATH.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    logger.info("wrote %s", TENANT_IDS_PATH)
    if admin_unit_errors:
        logger.error(
            "admin units not created for: %s — likely missing AdministrativeUnit.ReadWrite.All "
            "Graph permission on the app registration; groups were still created/reused",
            list(admin_unit_errors),
        )
    return data


def main() -> None:
    """CLI entrypoint when run directly; normally invoked instead via
    `python -m onboarding bootstrap-directory`."""
    parser = argparse.ArgumentParser(description="Bootstrap department groups + admin units")
    parser.add_argument("--live", action="store_true", help="execute real Graph calls (default is dry-run)")
    args = parser.parse_args()
    bootstrap(dry_run=not args.live)


if __name__ == "__main__":
    main()
