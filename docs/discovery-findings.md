# Discovery & Current-State Findings (Day 1)

## Tenant assumptions — confirmed against the live tenant (2026-07-13/14)

- Single Microsoft Entra ID tenant confirmed ("Default Directory"). Real tenant domain is kept locally in the gitignored `tenant_ids.local.json`, not in this doc.
- Read access validated live: `GET /organization`, `GET /users`, `GET /groups` all return `200`.
- App registration created and admin-consented with the least-privilege permission set in `docs/architecture.md`; `ClientSecretCredential` auth verified end-to-end.
- **Finding — no license SKUs present.** `GET /subscribedSkus` returns an empty result: the tenant currently holds **no license of any kind**, not just an absence of P1 specifically. This contradicts the brief's assumption (`company-overview.md`) that Entra ID P1 is already assigned across the estate. See finding **DISC-01** in `docs/findings-register.md`. License-dependent steps (`assign_license`, and live enforcement testing of Conditional Access / Identity Protection / PIM, which are actually **P2** features) are blocked until a SKU (trial or purchased) is added via the Microsoft 365 admin center — this cannot be done via the Graph API.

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

## Ten operational challenges (from `tasks/business-challenge.md`, enumerated)

1. Manual account creation taking roughly 2–3 hours per employee.
2. Manual group and license assignment, prone to omission and error.
3. Inconsistent onboarding standards with no enforced baseline across departments.
4. Inconsistent MFA enforcement across the user population.
5. Legacy authentication protocols permitted, bypassing modern controls.
6. No Conditional Access policies governing how and from where access is granted.
7. Excessive standing administrator privileges with no just-in-time model.
8. No Identity Protection configuration for user-risk or sign-in-risk (undetected risky sign-ins).
9. Difficult, manual audit reporting processes with limited governance controls.
10. Inconsistent license allocation with no inventory, utilisation, or reclamation process.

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
