from __future__ import annotations

import re
import unicodedata
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from email_validator import EmailNotValidError, validate_email

from ddi_human_audit.config import RUN_ID_PATTERN
from ddi_human_audit.models import ReviewerInfo

_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")
_MULTI_SPACE_RE = re.compile(r"\s+")
_SAFE_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_]*$")
_FORMULA_TRIGGERS = ("=", "+", "-", "@", "\t", "\r")

_WINDOWS_RESERVED_NAMES: frozenset[str] = frozenset(
    {
        "con",
        "prn",
        "aux",
        "nul",
        *(f"com{i}" for i in range(1, 10)),
        *(f"lpt{i}" for i in range(1, 10)),
    }
)


def normalize_reviewer_name(raw_name: str, max_length: int = 64) -> str:
    """Normalize a human reviewer name into a deterministic, filesystem-safe ASCII slug.

    Examples:
        >>> normalize_reviewer_name("  Dr. José  García-López! ")
        'dr_jose_garcia_lopez'
    """
    if max_length < 12:
        raise ValueError("max_length must be at least 12 characters.")

    ascii_text = (
        unicodedata.normalize("NFKD", raw_name)
        .encode("ascii", "ignore")
        .decode("ascii")
        .lower()
        .strip()
    )
    slug = _NON_ALNUM_RE.sub("_", ascii_text).strip("_")
    if not slug:
        raise ValueError("Reviewer name must contain at least one Latin letter or digit.")

    if slug in _WINDOWS_RESERVED_NAMES:
        slug = f"reviewer_{slug}"

    slug = slug[:max_length].rstrip("_")
    if not slug or not _SAFE_SLUG_RE.fullmatch(slug):
        raise ValueError("Reviewer name could not be normalized to a safe filename slug.")

    return slug


def validate_reviewer_email(raw_email: str) -> str:
    """Validate email syntax offline (no DNS lookup) and return normalized lowercase email."""
    cleaned = raw_email.strip()
    if not cleaned:
        raise ValueError("Reviewer email is required.")
    try:
        validated = validate_email(cleaned, check_deliverability=False)
    except EmailNotValidError as exc:
        raise ValueError(f"Invalid email address: {exc}") from exc
    return validated.normalized.lower()


def build_reviewer_info(raw_name: str, raw_email: str) -> ReviewerInfo:
    """Validate and construct a ReviewerInfo value object from raw form inputs."""
    display_name = _MULTI_SPACE_RE.sub(" ", raw_name.strip())
    if not display_name:
        raise ValueError("Reviewer name is required.")
    normalized_name = normalize_reviewer_name(display_name)
    normalized_email = validate_reviewer_email(raw_email)
    return ReviewerInfo(
        name=display_name,
        normalized_name=normalized_name,
        email=normalized_email,
    )


def format_filename_timestamp(timestamp: datetime, tz_name: str = "UTC") -> str:
    """Format a datetime into a lexicographically sortable, filesystem-safe string."""
    aware = timestamp if timestamp.tzinfo is not None else timestamp.replace(tzinfo=UTC)
    if tz_name.strip().upper() == "UTC":
        return aware.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
    target_tz = ZoneInfo(tz_name.strip())
    return aware.astimezone(target_tz).strftime("%Y%m%dT%H%M%S")


def build_output_filename(
    run_id: str,
    normalized_name: str,
    timestamp: datetime,
    tz_name: str = "UTC",
) -> str:
    """Construct `{timestamp}_{RUN}_{normalized_name}.csv` with strict safety checks."""
    if not RUN_ID_PATTERN.fullmatch(run_id):
        raise ValueError(f"Unsafe RUN identifier: {run_id!r}")
    if not _SAFE_SLUG_RE.fullmatch(normalized_name):
        raise ValueError(f"Unsafe normalized reviewer name: {normalized_name!r}")

    ts_part = format_filename_timestamp(timestamp, tz_name=tz_name)
    return f"{ts_part}_{run_id}_{normalized_name}.csv"


def sanitize_csv_cell(value: str) -> str:
    """Neutralize spreadsheet formula triggers by prefixing a single quote."""
    if value and value.startswith(_FORMULA_TRIGGERS):
        return f"'{value}"
    return value
