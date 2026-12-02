from __future__ import annotations

from datetime import UTC, datetime

import pytest

from ddi_human_audit.config import AppSettings
from ddi_human_audit.models import AuditAnnotation
from ddi_human_audit.normalizer import build_reviewer_info
from ddi_human_audit.service import AuditSubmissionService, IncompleteAuditError


def test_service_blocks_incomplete_submission_by_default(sandbox_settings: AppSettings) -> None:
    service = AuditSubmissionService.from_settings(sandbox_settings)
    samples = service.load_samples()
    reviewer = build_reviewer_info("Dr. Andi Wijaya", "andi@hospital.id")

    annotations = {
        "AUDIT_001": AuditAnnotation(
            audit_id="AUDIT_001",
            human_extrinsic_hallucination=0,
            human_json_consistency=1,
        ),
        # AUDIT_002 only half-answered -> still incomplete
        "AUDIT_002": AuditAnnotation(
            audit_id="AUDIT_002",
            human_extrinsic_hallucination=1,
            human_json_consistency=None,
        ),
    }

    progress = service.compute_progress(samples, annotations)
    assert progress.total == 3
    assert progress.completed == 1
    assert progress.missing_ids == ("AUDIT_002", "AUDIT_003")

    with pytest.raises(IncompleteAuditError) as exc_info:
        service.submit(reviewer=reviewer, samples=samples, annotations=annotations)
    assert exc_info.value.missing_ids == ("AUDIT_002", "AUDIT_003")


def test_service_full_submission_writes_csv_and_cleans_draft(sandbox_settings: AppSettings) -> None:
    service = AuditSubmissionService.from_settings(sandbox_settings)
    samples = service.load_samples()
    reviewer = build_reviewer_info("Dr. Andi Wijaya", "andi@hospital.id")

    annotations = {
        s.audit_id: AuditAnnotation(
            audit_id=s.audit_id,
            human_extrinsic_hallucination=1 if idx == 0 else 0,
            human_json_consistency=0 if idx == 1 else 1,
            human_notes=f"Note {s.audit_id}",
        )
        for idx, s in enumerate(samples)
    }

    draft_path = service.save_draft(reviewer, annotations, current_index=1)
    assert draft_path is not None and draft_path.is_file()

    ts = datetime(2026, 12, 2, 11, 0, 0, tzinfo=UTC)
    receipt = service.submit(
        reviewer=reviewer,
        samples=samples,
        annotations=annotations,
        now=ts,
    )

    assert receipt.filename == "20261202T110000Z_run_20261201_dr_andi_wijaya.csv"
    assert receipt.output_path.is_file()
    assert receipt.total_samples == 3
    assert receipt.annotated_count == 3
    assert receipt.hallucination_count == 1
    assert receipt.inconsistent_count == 1
    assert not draft_path.exists()


def test_service_allows_partial_submission_when_configured(sandbox_settings: AppSettings) -> None:
    partial_settings = sandbox_settings.model_copy(update={"allow_partial_submit": True})
    service = AuditSubmissionService.from_settings(partial_settings)
    samples = service.load_samples()
    reviewer = build_reviewer_info("Dr. Rina", "rina@clinic.org")

    annotations = {
        "AUDIT_001": AuditAnnotation(
            audit_id="AUDIT_001",
            human_extrinsic_hallucination=0,
            human_json_consistency=1,
        )
    }
    receipt = service.submit(reviewer=reviewer, samples=samples, annotations=annotations)
    assert receipt.annotated_count == 1
    assert receipt.total_samples == 3
    assert receipt.output_path.is_file()
