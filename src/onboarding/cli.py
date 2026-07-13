"""Entrypoint: python -m onboarding <command>

Commands:
  ingest   — validate data/new_hires.csv and print a summary (no Graph calls)
"""

from __future__ import annotations

import argparse

from .csv_ingest import ingest_csv
from .config import get_settings
from .reporting import configure_logging, logger


def main() -> None:
    configure_logging()
    parser = argparse.ArgumentParser(prog="onboarding")
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("ingest", help="validate the HR CSV")
    args = parser.parse_args()

    if args.command == "ingest":
        settings = get_settings()
        result = ingest_csv(settings.csv_path)
        logger.info("clean=%d rejected=%d", len(result.clean), len(result.rejected))
        if len(result.rejected):
            print(result.rejected)


if __name__ == "__main__":
    main()
