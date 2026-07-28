"""Automated identity onboarding and Entra ID security hardening for a
financial-services tenant.

Package layout:
  cli.py               — command-line entrypoint (python -m onboarding <command>)
  csv_ingest.py         — HR CSV validation/cleansing
  passwords.py          — temp password generation
  config.py             — environment/tenant configuration
  graph_client.py       — Microsoft Graph authentication + HTTP client
  provisioning.py       — per-user Graph calls (create, update, manager, group, license)
  reporting.py          — logging setup
  run_provisioning.py   — orchestrates the full CSV -> Graph pipeline
  bootstrap_directory.py — one-time department group/admin-unit setup
  iam/                  — directory structure: groups, admin units, RBAC role design
  governance/           — licensing and just-in-time access policy
  security/             — conditional access, identity protection, PIM (design-stage stubs)
"""
