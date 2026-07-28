"""RBAC role design by job function (Day 6, task 3).

Least-privilege model: the majority of hires get no directory role at all
(standard member). A privileged role is only assigned where the job function
genuinely requires directory-level access, and it is always scoped to the
employee's department Administrative Unit rather than granted tenant-wide,
except where the built-in role does not support AU scoping (noted below).

Tiers (backed by the real job titles in data/new_hires.csv):
  1. Department heads ("Head of ...", "CISO")
     -> "User Administrator", scoped to the department Administrative Unit.
        Delegated user lifecycle management within their own department only.
  2. Hands-on IT infrastructure roles (Cloud/DevOps/Platform/SRE/Database/
     Infrastructure/IT Support)
     -> "Helpdesk Administrator", scoped to the IT Administrative Unit.
        Covers password resets / basic account support, not directory-wide admin.
  3. Security operations & identity roles (SOC/Detection/Incident Response/
     Threat Intelligence/Vulnerability/GRC/Identity & Access/Security Engineer/
     Security Operations Lead)
     -> "Security Reader", tenant-scoped (built-in role does not support AU
        scoping). Read-only visibility into security/identity posture.
  4. Everything else (Finance, HR, Operations analysts/officers/coordinators,
     general IT/Security roles not listed above)
     -> no directory role. Standard licensed member only.

This directly satisfies the "zero standing Global Administrators" objective:
no job title in this mapping resolves to Global Administrator.
"""

from __future__ import annotations

from dataclasses import dataclass

USER_ADMINISTRATOR = "User Administrator"
HELPDESK_ADMINISTRATOR = "Helpdesk Administrator"
SECURITY_READER = "Security Reader"

_HEAD_KEYWORDS = ("head of", "ciso")

_IT_INFRA_KEYWORDS = (
    "cloud engineer",
    "devops engineer",
    "platform engineer",
    "site reliability engineer",
    "database administrator",
    "infrastructure engineer",
    "it support engineer",
)

_SECURITY_OPS_KEYWORDS = (
    "soc analyst",
    "detection engineer",
    "incident response analyst",
    "threat intelligence analyst",
    "vulnerability analyst",
    "grc analyst",
    "identity & access analyst",
    "security engineer",
    "security operations lead",
)


@dataclass(frozen=True)
class RoleAssignment:
    """A resolved role decision: which built-in directory role to grant, and
    whether it should be scoped to the employee's department Administrative
    Unit ("department_au") or granted tenant-wide ("tenant") — the latter
    only used where the built-in role doesn't support AU scoping."""

    role_name: str
    scope: str  # "department_au" or "tenant"


def resolve_role(job_title: str) -> RoleAssignment | None:
    """Map a job title to its least-privilege directory role, or None if the
    role should remain a standard member with no directory role.

    Pure lookup logic only — this does not call Graph. It's checked (via
    run_provisioning.py) against every hire's job title, but no role is
    actually assigned yet: there's no Graph call wired up for directory-role
    assignment, so a match here just gets reported as "would need X role"
    in the provisioning audit report.

    Checked in tier order (most to least privileged); the first matching
    tier wins, so a title can't accidentally match more than one.
    """
    title = job_title.strip().lower()

    if any(keyword in title for keyword in _HEAD_KEYWORDS):
        return RoleAssignment(USER_ADMINISTRATOR, "department_au")
    if title in _IT_INFRA_KEYWORDS:
        return RoleAssignment(HELPDESK_ADMINISTRATOR, "department_au")
    if title in _SECURITY_OPS_KEYWORDS:
        return RoleAssignment(SECURITY_READER, "tenant")
    return None
