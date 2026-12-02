from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path

from ddi_human_audit.config import AppSettings
from ddi_human_audit.models import (
    AuditAnnotation,
    AuditSample,
    DraftPayload,
    ProgressSummary,
    ReviewerInfo,
    SubmissionReceipt,
)
from ddi_human_audit.normalizer import build_reviewer_info
from ddi_human_audit.repository import AtomicCsvWriter, CsvAuditLoader, DraftStore

logger = logging.getLogger(__name__)


class IncompleteAuditError(ValueError):
    """Raised when attempting final submission with missing required sample scores."""

    def __init__(self, missing_ids: Sequence[str]) -> None:
        self.missing_ids = tuple(missing_ids)
        preview = ", ".join(self.missing_ids[:8])
        suffix = f" (+{len(self.missing_ids) - 8} more)" if len(self.missing_ids) > 8 else ""
        super().__init__(
            f"Cannot submit incomplete audit ({len(self.missing_ids)} unanswered): "
            f"{preview}{suffix}"
        )


class AuditSubmissionService:
    """Application service coordinating sample loading, draft persistence, and CSV export."""

    def __init__(
        self,
        settings: AppSettings,
        *,
        loader: CsvAuditLoader | None = None,
        writer: AtomicCsvWriter | None = None,
        draft_store: DraftStore | None = None,
    ) -> None:
        self.settings = settings
        self.loader = loader or CsvAuditLoader()
        self.writer = writer or AtomicCsvWriter(
            settings.outputs_dir,
            sanitize_formulas=settings.sanitize_csv_formulas,
        )
        self.draft_store = draft_store or DraftStore(settings.drafts_dir)

    @classmethod
    def from_settings(cls, settings: AppSettings) -> AuditSubmissionService:
        return cls(settings)

    def load_samples(self) -> tuple[AuditSample, ...]:
        """Validate source CSV existence and load all blinded samples."""
        csv_path = self.settings.ensure_source_csv_exists()
        samples = self.loader.load(csv_path)
        logger.info(
            "Loaded %d blinded samples for run_id=%s from %s",
            len(samples),
            self.settings.run,
            csv_path,
        )
        return samples

    @staticmethod
    def compute_progress(
        samples: Sequence[AuditSample],
        annotations: Mapping[str, AuditAnnotation],
    ) -> ProgressSummary:
        total = len(samples)
        missing: list[str] = []
        completed = 0
        for sample in samples:
            ann = annotations.get(sample.audit_id)
            if ann is not None and ann.is_complete:
                completed += 1
            else:
                missing.append(sample.audit_id)

        pct = round((completed / total) * 100.0, 1) if total > 0 else 0.0
        return ProgressSummary(
            total=total,
            completed=completed,
            remaining=total - completed,
            completion_pct=pct,
            missing_ids=tuple(missing),
        )

    def save_draft(
        self,
        reviewer: ReviewerInfo,
        annotations: Mapping[str, AuditAnnotation],
        current_index: int = 0,
        now: datetime | None = None,
    ) -> Path | None:
        if not self.settings.drafts_enabled:
            return None
        return self.draft_store.save(
            run_id=self.settings.run,
            reviewer=reviewer,
            annotations=annotations,
            current_index=current_index,
            now=now,
        )

    def load_draft(self, reviewer: ReviewerInfo) -> DraftPayload | None:
        if not self.settings.drafts_enabled:
            return None
        return self.draft_store.load(run_id=self.settings.run, reviewer=reviewer)

    def submit(
        self,
        *,
        reviewer: ReviewerInfo,
        samples: Sequence[AuditSample],
        annotations: Mapping[str, AuditAnnotation],
        now: datetime | None = None,
    ) -> SubmissionReceipt:
        """Validate completeness, atomically write output CSV, and clean up active draft."""
        if not samples:
            raise ValueError("Cannot submit audit with zero samples.")

        validated_reviewer = build_reviewer_info(reviewer.name, reviewer.email)
        progress = self.compute_progress(samples, annotations)

        if not self.settings.allow_partial_submit and progress.missing_ids:
            raise IncompleteAuditError(progress.missing_ids)

        ts = now if now is not None else datetime.now(UTC)
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=UTC)

        output_path, csv_bytes = self.writer.write_submission(
            run_id=self.settings.run,
            reviewer=validated_reviewer,
            samples=samples,
            annotations=annotations,
            submitted_at=ts,
            tz_name=self.settings.timestamp_tz,
        )

        if self.settings.drafts_enabled:
            self.draft_store.delete(self.settings.run, validated_reviewer)

        annotated_count = 0
        hallucination_count = 0
        inconsistent_count = 0
        for sample in samples:
            ann = annotations.get(sample.audit_id)
            if ann is not None and ann.is_complete:
                annotated_count += 1
                if ann.human_extrinsic_hallucination == 1:
                    hallucination_count += 1
                if ann.human_json_consistency == 0:
                    inconsistent_count += 1

        logger.info(
            "Submitted human audit run_id=%s reviewer_slug=%s file=%s annotated=%d/%d",
            self.settings.run,
            validated_reviewer.normalized_name,
            output_path.name,
            annotated_count,
            len(samples),
        )

        return SubmissionReceipt(
            output_path=output_path,
            filename=output_path.name,
            run_id=self.settings.run,
            reviewer=validated_reviewer,
            submitted_at=ts,
            total_samples=len(samples),
            annotated_count=annotated_count,
            hallucination_count=hallucination_count,
            inconsistent_count=inconsistent_count,
            csv_bytes=csv_bytes,
        )
