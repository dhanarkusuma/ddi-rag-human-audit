from __future__ import annotations

from datetime import UTC, datetime

import pytest

from ddi_human_audit.normalizer import (
    build_output_filename,
    build_reviewer_info,
    normalize_reviewer_name,
    sanitize_csv_cell,
    validate_reviewer_email,
)


@pytest.mark.parametrize(
    ("raw_name", "expected_slug"),
    [
        ("Dhanar Kusuma", "dhanar_kusuma"),
        ("  Dr. José   García-López! ", "dr_jose_garcia_lopez"),
        ("Budi_Santoso 2", "budi_santoso_2"),
        ("../../etc/passwd", "etc_passwd"),
        ("CON", "reviewer_con"),
        ("lpt1", "reviewer_lpt1"),
        ("A", "a"),
    ],
)
def test_normalize_reviewer_name_valid(raw_name: str, expected_slug: str) -> None:
    slug = normalize_reviewer_name(raw_name)
    assert slug == expected_slug
    # Idempotence guarantee
    assert normalize_reviewer_name(slug) == slug


def test_normalize_reviewer_name_truncates_cleanly() -> None:
    long_name = "Dr " + ("Alexandra " * 10)
    slug = normalize_reviewer_name(long_name, max_length=24)
    assert len(slug) <= 24
    assert not slug.endswith("_")


@pytest.mark.parametrize(
    "invalid_name",
    [
        "",
        "     ",
        "---...___!!!",
        "😀🎉",
    ],
)
def test_normalize_reviewer_name_rejects_empty_after_ascii_fold(invalid_name: str) -> None:
    with pytest.raises(ValueError, match="Reviewer name"):
        normalize_reviewer_name(invalid_name)


def test_validate_reviewer_email() -> None:
    assert validate_reviewer_email("  Dhanar.Kusuma@Example.COM ") == "dhanar.kusuma@example.com"
    with pytest.raises(ValueError, match="Invalid email"):
        validate_reviewer_email("not-an-email")
    with pytest.raises(ValueError, match="required"):
        validate_reviewer_email("   ")


def test_build_reviewer_info() -> None:
    info = build_reviewer_info("  Siti   Nurhaliza, M.Farm  ", "Siti@Clinic.ID")
    assert info.name == "Siti Nurhaliza, M.Farm"
    assert info.normalized_name == "siti_nurhaliza_m_farm"
    assert info.email == "siti@clinic.id"


def test_build_output_filename_utc_and_named_tz() -> None:
    dt = datetime(2026, 12, 2, 10, 57, 51, tzinfo=UTC)
    utc_name = build_output_filename("run_20261201", "dhanar_kusuma", dt, tz_name="UTC")
    assert utc_name == "20261202T105751Z_run_20261201_dhanar_kusuma.csv"

    jkt_name = build_output_filename("run_20261201", "dhanar_kusuma", dt, tz_name="Asia/Jakarta")
    assert jkt_name == "20261202T175751_run_20261201_dhanar_kusuma.csv"


@pytest.mark.parametrize(
    ("raw_cell", "expected"),
    [
        ("=CMD|' /C calc'!A0", "'=CMD|' /C calc'!A0"),
        ("+SUM(A1:A2)", "'+SUM(A1:A2)"),
        ("-1+2", "'-1+2"),
        ("@import", "'@import"),
        ("Normal clinical note", "Normal clinical note"),
        ("", ""),
    ],
)
def test_sanitize_csv_cell(raw_cell: str, expected: str) -> None:
    assert sanitize_csv_cell(raw_cell) == expected
