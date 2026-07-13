# Solution & Architecture (Day 2)

## Automation flow

1. **Ingest** — `csv_ingest.py` reads `data/new_hires.csv` with Pandas, validates required
   fields, UPN uniqueness, email format, and department membership, then cleanses
   (whitespace/casing normalization). Rejected rows are written to a report, not silently dropped.
2. **Provision** — `provisioning.py` calls Microsoft Graph via `graph_client.py`:
   `POST /users`, manager assignment (`PATCH /users/{id}/manager/$ref`), department
   security-group membership (`POST /groups/{id}/members/$ref`), P1 license
   (`POST /users/{id}/assignLicense`). Every user gets a `passwords.py`-generated
   temporary password with `forceChangePasswordNextSignIn = true`.
3. **IAM** (`iam/`) — departmental groups + attribute-based dynamic groups, RBAC role
   assignment by job title, Administrative Units for per-department delegated admin.
4. **Security controls** (`security/`) — Conditional Access (staged: report-only → pilot →
   enforced), Identity Protection risk policies + automated remediation, PIM-eligible
   role conversion (target: zero standing Global Administrators).
5. **Governance** (`governance/`) — JIT activation (1h default / 2h max, MFA + justification
   + approval), license inventory/utilisation/reclamation.
6. **Reporting** (`reporting.py`) — structured logging (success/failure/exception/retry) and
   audit-ready CSV reports for every phase.

## App registration — least-privilege Graph permissions (application, not delegated)

| Permission | Purpose |
|---|---|
| `User.ReadWrite.All` | Create/update onboarded users |
| `Group.ReadWrite.All` | Departmental + dynamic group membership |
| `Directory.ReadWrite.All` | Administrative Units, manager assignment |
| `RoleManagement.ReadWrite.Directory` | PIM eligible-role assignment |
| `IdentityRiskyUser.ReadWrite.All` | Identity Protection risk policy remediation |
| `LicenseAssignment.ReadWrite.All` (via `User.ReadWrite.All`) | P1 license assignment |

Credentials (tenant ID / client ID / client secret) are loaded from `.env` via
`config.py` — never hardcoded, never committed.

## Resilience

- `graph_client.py` wraps all calls with `tenacity` retry + exponential backoff on
  HTTP 429/5xx, per `tasks/week1/day-4.md` task 6.
- Conditional Access and PIM changes are always staged (report-only / pilot group)
  before broad enforcement, per `tasks/lessons-learnt.md`.

## Framework alignment

Microsoft Zero Trust, CIS Controls v8 (5, 6, 6.7, 8), CIS Microsoft Azure Foundations
Benchmark, NIST CSF, ISO 27001 Access Control — mapped per control in the final report
(Day 10).
