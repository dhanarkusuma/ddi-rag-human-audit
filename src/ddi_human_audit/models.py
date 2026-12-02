from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

CANONICAL_CSV_COLUMNS: tuple[str, ...] = (
    "audit_id",
    "user_query",
    "retrieved_context",
    "llm_answer",
    "has_interaction_predicted",
    "interactions_predicted",
    "human_extrinsic_hallucination",
    "human_json_consistency",
    "human_notes",
)

PROVENANCE_CSV_COLUMNS: tuple[str, ...] = (
    "reviewer_name",
    "reviewer_name_normalized",
    "reviewer_email",
    "run_id",
    "submitted_at",
)

OUTPUT_CSV_COLUMNS: tuple[str, ...] = CANONICAL_CSV_COLUMNS + PROVENANCE_CSV_COLUMNS


class AuditSample(BaseModel):
    """Immutable blinded sample loaded from evaluation/reports/<RUN>/human_audit.csv."""

    model_config = ConfigDict(frozen=True)

    audit_id: str = Field(..., min_length=1)
    user_query: str
    retrieved_context: str
    llm_answer: str
    has_interaction_predicted: Literal[0, 1]
    interactions_predicted: str

    @property
    def interaction_items(self) -> list[str]:
        """Split semicolon-delimited predicted interactions into clean display items."""
        if not self.interactions_predicted.strip():
            return []
        return [part.strip() for part in self.interactions_predicted.split(";") if part.strip()]


class AuditAnnotation(BaseModel):
    """Mutable human reviewer judgment for a single AuditSample."""

    audit_id: str = Field(..., min_length=1)
    human_extrinsic_hallucination: Literal[0, 1] | None = None
    human_json_consistency: Literal[0, 1] | None = None
    human_notes: str = ""

    @property
    def is_complete(self) -> bool:
        """Both binary dimensions must be explicitly selected (0 or 1)."""
        return (
            self.human_extrinsic_hallucination is not None
            and self.human_json_consistency is not None
        )


class ReviewerInfo(BaseModel):
    """Validated and normalized human reviewer identity."""

    model_config = ConfigDict(frozen=True)

    name: str = Field(..., min_length=1)
    normalized_name: str = Field(..., min_length=1)
    email: str = Field(..., min_length=3)


class DraftPayload(BaseModel):
    """Autosaved per-reviewer annotation draft persisted under ./outputs/.drafts/."""

    run_id: str
    reviewer: ReviewerInfo
    current_index: int = 0
    updated_at: datetime
    annotations: dict[str, AuditAnnotation] = Field(default_factory=dict)


class ProgressSummary(BaseModel):
    """Live completion summary across all samples in the active run."""

    model_config = ConfigDict(frozen=True)

    total: int
    completed: int
    remaining: int
    completion_pct: float
    missing_ids: tuple[str, ...]


class SubmissionReceipt(BaseModel):
    """Immutable confirmation artifact returned after atomic CSV export."""

    model_config = ConfigDict(frozen=True)

    output_path: Path
    filename: str
    run_id: str
    reviewer: ReviewerInfo
    submitted_at: datetime
    total_samples: int
    annotated_count: int
    hallucination_count: int
    inconsistent_count: int
    csv_bytes: bytes
