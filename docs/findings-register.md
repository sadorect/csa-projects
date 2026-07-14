# Findings Register

Tracks discrete findings raised during the engagement, with severity, evidence
location, and remediation status. Raw evidence (API responses, screenshots,
exports) referenced here lives in `evidence/` (gitignored — contains live
tenant data).

| ID | Date | Finding | Severity | Evidence | Status |
|---|---|---|---|---|---|
| DISC-01 | 2026-07-13 | Tenant holds no license SKUs (`GET /subscribedSkus` empty) — contradicts brief's P1-licensing assumption | Medium | `evidence/subscribedSkus-2026-07-13.json` | Open — needs a SKU (trial or purchased) added via Microsoft 365 admin center before license/CA/Identity Protection/PIM can be live-validated |
| DISC-02 | 2026-07-13 | App registration initially configured with the wrong client-secret value (Secret ID pasted instead of Secret Value) | Low | N/A (transient, self-corrected) | Resolved |
| DISC-03 | 2026-07-13 | App registration had no Graph API permissions granted at initial connectivity check (`403 Authorization_RequestDenied` on `/organization`) | Medium | N/A (transient, self-corrected) | Resolved — permissions in `docs/architecture.md` added + admin-consented |
| DISC-04 | 2026-07-14 | Departmental groups were recreated/renamed twice in the tenant during the engagement (Unified→Security groups, then long-form→short-form names for HR/IT) | Low | `evidence/groups-2026-07-14.json` | Ongoing — `iam/groups.py::DEPARTMENT_GROUP_IDS` is the source of truth (IDs are stable); re-verify names before any name-dependent automation |
| DISC-05 | 2026-07-14 | `AdministrativeUnit.ReadWrite.All` permission was missing — creating AUs failed with `403 Forbidden` even though `Directory.ReadWrite.All` was granted | Low | `evidence/administrativeUnits-2026-07-14.json` | Resolved — permission added + consented; all 5 department AUs created |

## Evidence repository

`evidence/` holds raw API responses / exports backing the findings above (JSON
dumps of `/subscribedSkus`, `/groups`, etc.). It is gitignored — this data
describes the live client tenant and should not be committed to a public
GitHub submission.
