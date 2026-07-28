"""Structured logging shared across the whole package.

The actual audit-trail CSVs (reports/provisioning-*.csv, reports/credentials-*.csv)
are written directly by run_provisioning.py rather than through this module —
this file just provides the single named logger ("onboarding") that
provisioning.py, run_provisioning.py, and bootstrap_directory.py all log
through, so every Graph call's success/failure/exception shows up with a
consistent format regardless of which module made the call.
"""

from __future__ import annotations

import logging

logger = logging.getLogger("onboarding")


def configure_logging(level: int = logging.INFO) -> None:
    """Set up console logging once per process. Safe to call multiple times
    (e.g. from both cli.py and a directly-invoked run_provisioning.main()) —
    logging.basicConfig() is a no-op if the root logger already has handlers."""
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s - %(message)s",
    )
