# IAM Design Specification (Day 2 / Day 6)

> Real tenant object IDs are intentionally **not** in this file — they
> identify the live client tenant. They're kept in the gitignored
> `tenant_ids.local.json` (shape documented in `tenant_ids.local.json.example`)
> and loaded at runtime via `config.get_tenant_ids()`.

## Departmental & delegated-administration structure

```mermaid
flowchart TD
    T[Tenant: TENANT_DOMAIN] --> AU1[Finance<br/>Administrative Unit]
    T --> AU2[Human Resources<br/>Administrative Unit]
    T --> AU3[Information Technology<br/>Administrative Unit]
    T --> AU4[Operations<br/>Administrative Unit]
    T --> AU5[Security<br/>Administrative Unit]

    AU1 --> G1["Finance Users<br/>(security group)"]
    AU2 --> G2["HR Users<br/>(security group)"]
    AU3 --> G3["IT Users<br/>(security group)"]
    AU4 --> G4["Operations Users<br/>(security group)"]
    AU5 --> G5["Security Users<br/>(security group)"]

    G1 & G2 & G3 & G4 & G5 --> DYN["Attribute-based dynamic groups<br/>(user.department -eq '&lt;dept&gt;')"]
```

## Live tenant group inventory (validated 2026-07-14)

| Department | Group name | Type |
|---|---|---|
| Finance | Finance Users | Security |
| Human Resources | HR Users | Security |
| Information Technology | IT Users | Security |
| Operations | Operations Users | Security |
| Security | Security Users | Security |

Real group IDs: see `tenant_ids.local.json` → `department_group_ids`
(`src/onboarding/iam/groups.py::get_group_id`).

**Note:** group names have changed twice during this engagement (see
`docs/findings-register.md` DISC-04) as the client iterated on naming in the
portal. `iam/groups.py::DEPARTMENT_GROUPS` should be kept in sync with
whatever the live tenant currently has — group **IDs** are stable, names are not.

Group membership during onboarding is static (added by `provisioning.add_to_group`
at creation time), rather than the attribute-based dynamic groups originally
designed in `iam/groups.py::create_dynamic_group` — dynamic groups remain the
target end-state (Day 6 task 2) and should replace static assignment once
confirmed against the live tenant's dynamic-membership licensing.

## Administrative Units (created 2026-07-14)

Real Administrative Unit IDs: see `tenant_ids.local.json` →
`department_admin_unit_ids` (`src/onboarding/iam/groups.py::get_admin_unit_id`).

Creating these required an additional Graph permission not originally scoped —
`AdministrativeUnit.ReadWrite.All` is **not** covered by `Directory.ReadWrite.All`
(confirmed via a live `403 Forbidden`); see `docs/architecture.md`'s permission
table and finding **DISC-05**.

Each department's security group has been added as an AU member
(`iam/admin_units.py::add_group_to_admin_unit`, verified live — evidence kept
locally in the gitignored `evidence/` folder, not committed):

| Department | AU members |
|---|---|
| Finance | Finance Users |
| Human Resources | HR Users |
| Information Technology | IT Users |
| Operations | Operations Users |
| Security | Security Users |

**Still outstanding:** scoping the `User Administrator` / `Helpdesk
Administrator` role assignments (from `docs/architecture.md`'s RBAC diagram)
to their respective AU. This is deferred until real users holding those job
titles are provisioned (Day 6 task 5 validates that role assignment applies
automatically during onboarding) and converted to PIM-eligible (Day 8) —
scoping a role to no one yet would just create an orphaned assignment.

## RBAC

See `docs/architecture.md` — RBAC design section — for the job-title → role
mapping diagram and rationale.
