"""Conditional Access policy deployment, staged rollout (Day 7).

TODO once live tenant is available: create each policy via
POST /identity/conditionalAccess/policies with state="enabledForReportingButNotEnforced"
first, validate against a pilot group, then promote to state="enabled".

Policies (day-7.md):
  1. Require MFA for All Users
  2. Block Legacy Authentication
  3. Require MFA for Administrators
  4. Restrict Access from High-Risk Countries
  5. Require Compliant Devices for Privileged Users
  6. Require MFA for Risky Sign-Ins + Session Controls for Administrators
"""

from __future__ import annotations

# The two `state` values a Conditional Access policy's POST body accepts.
# Intended rollout: create every policy as REPORT_ONLY, validate impact
# against a pilot group, then PATCH state to ENABLED — no Graph calls
# implementing that flow exist yet.
REPORT_ONLY = "enabledForReportingButNotEnforced"
ENABLED = "enabled"
