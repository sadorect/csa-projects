# Identity Onboarding Automation

Automates onboarding of 100 employees into Microsoft Entra ID via the Microsoft
Graph API, and hardens the tenant's identity security posture (Conditional
Access, Identity Protection, PIM, JIT, license governance) for a regulated
financial-services environment.

## Setup

```bash
pip install -e ".[dev]"
cp .env.example .env   # fill in AZURE_TENANT_ID / AZURE_CLIENT_ID / AZURE_CLIENT_SECRET
```

## Layout

- `src/onboarding/csv_ingest.py` — HR CSV ingestion, validation, cleansing
- `src/onboarding/passwords.py` — secure temporary-password generation
- `src/onboarding/graph_client.py` — Graph API auth + retry/backoff HTTP client
- `src/onboarding/provisioning.py` — user/manager/group/license provisioning
- `src/onboarding/iam/` — departmental groups, dynamic groups, Administrative Units, RBAC
- `src/onboarding/security/` — Conditional Access, Identity Protection, PIM
- `src/onboarding/governance/` — JIT access, license governance
- `src/onboarding/reporting.py` — audit/report generation, logging
- `docs/` — architecture and discovery documentation

## Tests

```bash
pytest
```
