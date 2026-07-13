"""License governance — assignment, inventory, utilisation, reclamation (Day 9, tasks 3-6).

TODO once live tenant is available:
  - assign P1 license per CSV record during provisioning (see provisioning.assign_license)
  - build inventory/utilisation report via GET /subscribedSkus, exported to CSV
  - identify unused licenses by inactivity threshold (GET /reports/getM365ActiveUsersUserDetail)
  - implement reclamation + reassignment with audit logging via reporting.py
"""

from __future__ import annotations
