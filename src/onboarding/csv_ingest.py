"""HR CSV ingestion, validation, and cleansing (Day 3, tasks 1-3).

Schema (see docs/discovery-findings.md):
displayName, givenName, surname, userPrincipalName, department, jobTitle,
managerUPN, usageLocation
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import pandas as pd

REQUIRED_FIELDS = [
    "displayName",
    "givenName",
    "surname",
    "userPrincipalName",
    "department",
    "jobTitle",
    "usageLocation",
]

IN_SCOPE_DEPARTMENTS = {
    "Finance",
    "Human Resources",
    "Information Technology",
    "Operations",
    "Security",
}

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@dataclass
class IngestResult:
    clean: pd.DataFrame
    rejected: pd.DataFrame  # includes a 'reason' column


def _normalise(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    str_cols = df.select_dtypes(include=["object", "str"]).columns
    df[str_cols] = df[str_cols].apply(lambda col: col.str.strip())
    df["department"] = df["department"].str.title().replace(
        {"Information Technology".title(): "Information Technology"}
    )
    df["userPrincipalName"] = df["userPrincipalName"].str.lower()
    df["managerUPN"] = df.get("managerUPN", pd.Series(dtype=str)).replace("", pd.NA)
    return df


def _reject_reason(row: pd.Series) -> str | None:
    missing = [f for f in REQUIRED_FIELDS if pd.isna(row.get(f)) or row.get(f) == ""]
    if missing:
        return f"missing required field(s): {', '.join(missing)}"
    if not _EMAIL_RE.match(str(row["userPrincipalName"])):
        return f"invalid userPrincipalName format: {row['userPrincipalName']}"
    if row["department"] not in IN_SCOPE_DEPARTMENTS:
        return f"department not in scope: {row['department']}"
    return None


def ingest_csv(path: str) -> IngestResult:
    """Load, validate, and cleanse the HR onboarding CSV.

    Rows failing validation are returned separately with a reason rather than
    silently dropped, per the Day 1 lesson: bad HR data must be caught before
    any Graph call.
    """
    df = pd.read_csv(path, dtype=str, keep_default_na=False, na_values=[""])
    df = _normalise(df)

    reasons = df.apply(_reject_reason, axis=1)
    rejected_mask = reasons.notna()

    rejected = df[rejected_mask].copy()
    rejected["reason"] = reasons[rejected_mask]

    clean = df[~rejected_mask].copy()

    dup_mask = clean.duplicated(subset="userPrincipalName", keep="first")
    if dup_mask.any():
        dup_rows = clean[dup_mask].copy()
        dup_rows["reason"] = "duplicate userPrincipalName"
        rejected = pd.concat([rejected, dup_rows], ignore_index=True)
        clean = clean[~dup_mask]

    return IngestResult(clean=clean.reset_index(drop=True), rejected=rejected.reset_index(drop=True))
