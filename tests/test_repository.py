from __future__ import annotations

import csv
from datetime import UTC, datetime
from pathlib import Path

import pytest

from ddi_human_audit.models import OUTPUT_CSV_COLUMNS, AuditAnnotation, ReviewerInfo
from ddi_human_audit.repository import AtomicCsvWriter, CsvAuditLoader, DraftStore
from tests.conftest import write_sample_audit_csv

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_load_real_run_20261201_csv() -> None:
    real_csv = REPO_ROOT / "evaluation" / "reports" / "run_20261201" / "human_audit.csv"
    samples = CsvAuditLoader().load(real_csv)
    assert len(samples) == 50
    assert samples[0].audit_id == "AUDIT_001"
    assert samples[-1].audit_id == "AUDIT_050"


def test_blinding_firewall_refuses_key_json_and_codebase_never_references_key_file(
    tmp_path: Path,
) -> None:
    key_file = tmp_path / "human_audit.key.json"
    key_file.write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="unblinded key file"):
        CsvAuditLoader().load(key_file)

    # Verify application code never mentions human_audit.key.json
    app_files = [REPO_ROOT / "app.py", *list((REPO_ROOT / "src").rglob("*.py"))]
    for py_file in app_files:
        content = py_file.read_text(encoding="utf-8")
        assert "human_audit.key.json" not in content, f"Blinding violation in {py_file}"


def test_loader_rejects_missing_columns_and_duplicate_ids(tmp_path: Path) -> None:
    bad_cols = tmp_path / "bad_cols.csv"
    bad_cols.write_text("audit_id,user_query\nAUDIT_001,hi\n", encoding="utf-8")
    with pytest.raises(ValueError, match="missing required columns"):
        CsvAuditLoader().load(bad_cols)

    dup_csv = tmp_path / "dup.csv"
    write_sample_audit_csv(dup_csv, n_rows=2)
    with open(dup_csv, encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    rows[1]["audit_id"] = rows[0]["audit_id"]
    with open(dup_csv, mode="w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    with pytest.raises(ValueError, match="Duplicate audit_id"):
        CsvAuditLoader().load(dup_csv)


def test_draft_store_atomic_round_trip_and_corrupt_fallback(tmp_path: Path) -> None:
    store = DraftStore(tmp_path / ".drafts")
    reviewer = ReviewerInfo(
        name="Budi Santoso",
        normalized_name="budi_santoso",
        email="budi@example.org",
    )
    annotations = {
        "AUDIT_001": AuditAnnotation(
            audit_id="AUDIT_001",
            human_extrinsic_hallucination=0,
            human_json_consistency=1,
            human_notes="Grounded",
        )
    }

    draft_file = store.save("run_20261201", reviewer, annotations, current_index=2)
    assert draft_file.is_file()

    loaded = store.load("run_20261201", reviewer)
    assert loaded is not None
    assert loaded.current_index == 2
    assert loaded.annotations["AUDIT_001"].human_extrinsic_hallucination == 0

    # Corrupt file should gracefully return None without raising
    draft_file.write_text("{corrupt json", encoding="utf-8")
    assert store.load("run_20261201", reviewer) is None

    store.delete("run_20261201", reviewer)
    assert not draft_file.exists()


def test_atomic_csv_writer_schema_multiline_and_collision_safety(tmp_path: Path) -> None:
    csv_in = write_sample_audit_csv(tmp_path / "human_audit.csv", n_rows=2)
    samples = CsvAuditLoader().load(csv_in)
    outputs_dir = tmp_path / "outputs"
    writer = AtomicCsvWriter(outputs_dir, sanitize_formulas=False)

    reviewer = ReviewerInfo(
        name="Dhanar Kusuma",
        normalized_name="dhanar_kusuma",
        email="dhanar@example.org",
    )
    annotations = {
        "AUDIT_001": AuditAnnotation(
            audit_id="AUDIT_001",
            human_extrinsic_hallucination=0,
            human_json_consistency=1,
            human_notes="Line A\nLine B, with comma",
        ),
        "AUDIT_002": AuditAnnotation(
            audit_id="AUDIT_002",
            human_extrinsic_hallucination=1,
            human_json_consistency=0,
            human_notes="",
        ),
    }
    fixed_ts = datetime(2026, 12, 2, 10, 57, 51, tzinfo=UTC)

    path1, _ = writer.write_submission(
        run_id="run_20261201",
        reviewer=reviewer,
        samples=samples,
        annotations=annotations,
        submitted_at=fixed_ts,
    )
    path2, _ = writer.write_submission(
        run_id="run_20261201",
        reviewer=reviewer,
        samples=samples,
        annotations=annotations,
        submitted_at=fixed_ts,
    )

    assert path1.name == "20261202T105751Z_run_20261201_dhanar_kusuma.csv"
    assert path2.name == "20261202T105751Z_run_20261201_dhanar_kusuma_2.csv"
    assert not list(outputs_dir.glob(".tmp_*"))

    with open(path1, encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        assert tuple(reader.fieldnames or ()) == OUTPUT_CSV_COLUMNS
        rows = list(reader)

    assert len(rows) == 2
    assert rows[0]["retrieved_context"] == samples[0].retrieved_context
    assert rows[0]["human_notes"] == "Line A\nLine B, with comma"
    assert rows[0]["reviewer_name"] == "Dhanar Kusuma"
    assert rows[0]["reviewer_name_normalized"] == "dhanar_kusuma"
    assert rows[0]["reviewer_email"] == "dhanar@example.org"
    assert rows[0]["run_id"] == "run_20261201"
    assert rows[0]["submitted_at"] == "2026-12-02T10:57:51Z"
