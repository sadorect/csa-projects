"""Structured logging and audit-ready CSV reporting (cross-cutting, Day 4 task 7 / Day 9).

TODO: wire into provisioning.py and the security/governance modules so every
Graph call emits a success/failure/exception/retry record, and export
onboarding + license reports to reports/*.csv (gitignored).
"""

from __future__ import annotations

import logging

logger = logging.getLogger("onboarding")


def configure_logging(level: int = logging.INFO) -> None:
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s - %(message)s",
    )
