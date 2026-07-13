"""RBAC role design by job function (Day 6, task 3).

TODO once live tenant is available: map jobTitle -> least-privilege directory
role (e.g. Helpdesk Administrator, Security Reader, User Administrator) and
assign via /roleManagement/directory/roleAssignments, scoped to the
department's Administrative Unit where applicable.
"""

from __future__ import annotations

JOB_TITLE_TO_ROLE: dict[str, str] = {
    # populated during Day 6 based on the confirmed job-title list
}
