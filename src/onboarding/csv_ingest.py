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
    """Output of ingest_csv(): rows split into what's safe to provision
    (`clean`) and what isn't (`rejected`, with a `reason` column explaining
    why each row was excluded)."""

    clean: pd.DataFrame
    rejected: pd.DataFrame  # includes a 'reason' column


def _normalise(df: pd.DataFrame) -> pd.DataFrame:
    """Clean up raw CSV text before validation: strip whitespace from every
    string column, title-case department names (fixing the "Information
    Technology" special case that str.title() would otherwise mangle),
    lowercase UPNs so email comparisons/lookups are case-insensitive, and
    convert blank managerUPN cells to a proper missing value (pd.NA) so
    downstream code can tell "no manager" apart from "empty string"."""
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
    """Return why a row should be rejected, checked in order: missing
    required fields, malformed email, then out-of-scope department. Returns
    None if the row passes all three checks (duplicate-UPN detection happens
    separately in ingest_csv, after this per-row pass)."""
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
    # dtype=str keeps every column as text on read (no int/float inference
    # surprises); na_values=[""] + keep_default_na=False means only truly
    # blank cells become NaN, not values like "NA" that might appear in names.
    df = pd.read_csv(path, dtype=str, keep_default_na=False, na_values=[""])
    df = _normalise(df)

    # Pass 1: per-row structural/content validation (missing fields, bad
    # email, out-of-scope department). Split clean vs. rejected up front so
    # duplicate-detection below only has to run over already-valid rows.
    reasons = df.apply(_reject_reason, axis=1)
    rejected_mask = reasons.notna()

    rejected = df[rejected_mask].copy()
    rejected["reason"] = reasons[rejected_mask]

    clean = df[~rejected_mask].copy()

    # Pass 2: duplicate UPNs among the otherwise-clean rows. Keeps the first
    # occurrence as clean and moves every later duplicate into rejected —
    # Graph would reject a duplicate userPrincipalName anyway, but catching
    # it here means it shows up with a clear reason instead of a Graph 400.
    dup_mask = clean.duplicated(subset="userPrincipalName", keep="first")
    if dup_mask.any():
        dup_rows = clean[dup_mask].copy()
        dup_rows["reason"] = "duplicate userPrincipalName"
        rejected = pd.concat([rejected, dup_rows], ignore_index=True)
        clean = clean[~dup_mask]

    return IngestResult(clean=clean.reset_index(drop=True), rejected=rejected.reset_index(drop=True))
