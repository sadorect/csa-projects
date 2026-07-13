# Discovery & Current-State Findings (Day 1)

## Tenant assumptions to confirm with the client

- Single Microsoft Entra ID tenant, Microsoft 365 + Entra ID P1 licensing already assigned across the estate.
- Read access to: Users, Groups, Conditional Access policies, Identity Protection, PIM, license SKUs.
- An app registration will be created for the automation (least-privilege Graph permissions — see `docs/architecture.md`).

## HR onboarding CSV schema (as supplied — `data/new_hires.csv`)

| Column | Notes |
|---|---|
| `displayName` | Full name |
| `givenName` | First name |
| `surname` | Last name |
| `userPrincipalName` | Used as sign-in / email; must be unique |
| `department` | One of: Finance, Human Resources, Information Technology, Operations, Security |
| `jobTitle` | Drives RBAC role mapping (Day 6) |
| `managerUPN` | UPN of manager; blank for top-of-department hires |
| `usageLocation` | Required for license assignment (ISO 3166 country code, e.g. `ZA`) |

**Note:** this differs slightly from the schema sketched in the original brief (`name, employee ID, department, job title, manager, email`) — there is no `employeeID` column, and manager/email are represented as UPNs rather than free text. Validation and provisioning logic (`csv_ingest.py`) is written against the actual schema above.

## Data profile (validated 2026-07-13)

- 100 rows, 0 blank required fields, 0 duplicate `userPrincipalName` values.
- Department distribution: Finance 20, Human Resources 13, Information Technology 20, Operations 25, Security 22 — matches the five in-scope departments.

## Operational challenges (from `tasks/business-challenge.md`)

1. Manual account creation (~2–3 hours/employee), inconsistent onboarding standards.
2. Inconsistent MFA enforcement; legacy authentication permitted; no Conditional Access.
3. Excessive standing administrator privilege; no PIM/JIT.
4. No Identity Protection / risk-based detection or remediation.
5. Manual, incomplete audit reporting; inconsistent license allocation with no reclamation process.

## Risk baseline

| Risk | Impact | Likelihood |
|---|---|---|
| Provisioning errors | High | High |
| Excessive permissions | High | Medium |
| Credential compromise | High | High |
| Audit failures | Medium | Medium |
| Delayed onboarding | Medium | High |
| Inconsistent license allocation | Medium | High |
| Privilege abuse | High | Medium |

## Success targets (from `tasks/project-objectives.md`)

- Onboard 100 users across 5 departments inside the 2-week window.
- Provisioning time: 2–3 hours/user → under 5 minutes/user (~85% effort reduction).
- Zero standing Global Administrators after PIM migration.
