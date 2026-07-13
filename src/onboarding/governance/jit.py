"""Just-In-Time administrative access (Day 9, tasks 1-2).

TODO once live tenant is available: configure PIM role-activation duration
(1-hour default, 2-hour maximum, auto-deactivation), and require MFA,
business justification, and manager approval on activation requests.
"""

from __future__ import annotations

DEFAULT_ACTIVATION_HOURS = 1
MAX_ACTIVATION_HOURS = 2
