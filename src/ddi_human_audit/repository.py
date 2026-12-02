from __future__ import annotations

import csv
import hashlib
import io
import logging
import os
import tempfile
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import ValidationError

from ddi_human_audit.models import (
    CANONICAL_CSV_COLUMNS,
    OUTPUT_CSV_COLUMNS,
    AuditAnnotation,
    AuditSample,
    DraftPayload,
    ReviewerInfo,
)
from ddi_human_audit.normalizer import build_output_filename, sanitize_csv_cell

logger = logging.getLogger(__name__)

_MAX_COLLISION_RETRIES = 100


class CsvAuditLoader:
    """Read-only loader for blinded evaluation/reports/<RUN>/human_audit.csv files."""

    def load(self, csv_path: Path) -> tuple[AuditSample, ...]:
        resolved = csv_path.resolve()
        if resolved.name.endswith(".key.json"):
            raise ValueError("Refusing to load unblinded key file in human audit application.")
        if not resolved.is_file():
            raise FileNotFoundError(f"Audit CSV file does not exist: {resolved}")

        with open(resolved, encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            if reader.fieldnames is None:
                raise ValueError(f"Audit CSV has no header row: {resolved}")

            missing_cols = [col for col in CANONICAL_CSV_COLUMNS if col not in reader.fieldnames]
            if missing_cols:
                raise ValueError(
                    f"Audit CSV is missing required columns {missing_cols}: {resolved}"
                )

            samples: list[AuditSample] = []
            seen_ids: set[str] = set()

            for row_num, row in enumerate(reader, start=2):
                raw_id = (row.get("audit_id") or "").strip()
                if not raw_id:
                    raise ValueError(f"Row {row_num} has an empty audit_id in {resolved}")
                if raw_id in seen_ids:
                    raise ValueError(
                        f"Duplicate audit_id {raw_id!r} at row {row_num} in {resolved}"
                    )
                seen_ids.add(raw_id)

                raw_has_inter = (row.get("has_interaction_predicted") or "").strip()
                if raw_has_inter not in {"0", "1"}:
                    raise ValueError(
                        f"Row {row_num} ({raw_id}) has invalid "
                        f"has_interaction_predicted={raw_has_inter!r}; expected '0' or '1'."
                    )
                has_inter: Literal[0, 1] = 1 if raw_has_inter == "1" else 0

                samples.append(
                    AuditSample(
                        audit_id=raw_id,
                        user_query=row.get("user_query") or "",
                        retrieved_context=row.get("retrieved_context") or "",
                        llm_answer=row.get("llm_answer") or "",
                        has_interaction_predicted=has_inter,
                        interactions_predicted=row.get("interactions_predicted") or "",
                    )
                )

        if not samples:
            raise ValueError(f"Audit CSV contains zero sample rows: {resolved}")

        return tuple(samples)


class DraftStore:
    """Atomic per-reviewer JSON draft persistence under ./outputs/.drafts/."""

    def __init__(self, drafts_dir: Path) -> None:
        self._drafts_dir = drafts_dir

    def draft_path(self, run_id: str, reviewer: ReviewerInfo) -> Path:
        base_resolved = self._drafts_dir.resolve()
        email_hash = hashlib.sha256(reviewer.email.encode("utf-8")).hexdigest()[:8]
        filename = f"{run_id}__{reviewer.normalized_name}__{email_hash}.draft.json"
        candidate = (base_resolved / filename).resolve()
        if not candidate.is_relative_to(base_resolved):
            raise ValueError(f"Draft path {candidate} escapes {base_resolved}")
        return candidate

    def save(
        self,
        run_id: str,
        reviewer: ReviewerInfo,
        annotations: Mapping[str, AuditAnnotation],
        current_index: int = 0,
        now: datetime | None = None,
    ) -> Path:
        self._drafts_dir.mkdir(parents=True, exist_ok=True)
        target = self.draft_path(run_id, reviewer)
        ts = now if now is not None else datetime.now(UTC)
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=UTC)

        payload = DraftPayload(
            run_id=run_id,
            reviewer=reviewer,
            current_index=max(0, current_index),
            updated_at=ts,
            annotations=dict(annotations),
        )
        serialized = payload.model_dump_json(indent=2)

        tmp_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=self._drafts_dir,
                prefix=".tmp_draft_",
                suffix=".json",
                delete=False,
            ) as tmp_file:
                tmp_path = Path(tmp_file.name)
                tmp_file.write(serialized)
                tmp_file.flush()
                os.fsync(tmp_file.fileno())
            os.replace(tmp_path, target)
            tmp_path = None
        finally:
            if tmp_path is not None:
                tmp_path.unlink(missing_ok=True)

        return target

    def load(self, run_id: str, reviewer: ReviewerInfo) -> DraftPayload | None:
        target = self.draft_path(run_id, reviewer)
        if not target.is_file():
            return None
        try:
            raw_json = target.read_text(encoding="utf-8")
            payload = DraftPayload.model_validate_json(raw_json)
        except (OSError, ValidationError, ValueError) as exc:
            logger.warning("Ignoring unreadable or invalid draft file %s: %s", target, exc)
            return None

        if payload.run_id != run_id:
            logger.warning(
                "Draft run_id mismatch (%s != %s) in %s; ignoring.",
                payload.run_id,
                run_id,
                target,
            )
            return None
        return payload

    def delete(self, run_id: str, reviewer: ReviewerInfo) -> None:
        target = self.draft_path(run_id, reviewer)
        target.unlink(missing_ok=True)


class AtomicCsvWriter:
    """Collision-safe, POSIX-atomic writer for completed human audit CSV submissions."""

    def __init__(self, outputs_dir: Path, *, sanitize_formulas: bool = False) -> None:
        self._outputs_dir = outputs_dir
        self._sanitize_formulas = sanitize_formulas

    def _clean_free_text(self, text: str) -> str:
        if self._sanitize_formulas:
            return sanitize_csv_cell(text)
        return text

    def write_submission(
        self,
        *,
        run_id: str,
        reviewer: ReviewerInfo,
        samples: Sequence[AuditSample],
        annotations: Mapping[str, AuditAnnotation],
        submitted_at: datetime,
        tz_name: str = "UTC",
    ) -> tuple[Path, bytes]:
        self._outputs_dir.mkdir(parents=True, exist_ok=True)
        base_resolved = self._outputs_dir.resolve()

        aware_ts = (
            submitted_at if submitted_at.tzinfo is not None else submitted_at.replace(tzinfo=UTC)
        )
        iso_utc = aware_ts.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")

        base_filename = build_output_filename(
            run_id=run_id,
            normalized_name=reviewer.normalized_name,
            timestamp=aware_ts,
            tz_name=tz_name,
        )
        base_stem = base_filename[:-4]  # strip ".csv"

        buffer = io.StringIO(newline="")
        writer = csv.DictWriter(
            buffer,
            fieldnames=list(OUTPUT_CSV_COLUMNS),
            lineterminator="\n",
        )
        writer.writeheader()

        for sample in samples:
            ann = annotations.get(sample.audit_id)
            halluc_str = (
                str(ann.human_extrinsic_hallucination)
                if ann is not None and ann.human_extrinsic_hallucination is not None
                else ""
            )
            consist_str = (
                str(ann.human_json_consistency)
                if ann is not None and ann.human_json_consistency is not None
                else ""
            )
            notes_raw = ann.human_notes.strip() if ann is not None else ""

            writer.writerow(
                {
                    "audit_id": sample.audit_id,
                    "user_query": sample.user_query,
                    "retrieved_context": sample.retrieved_context,
                    "llm_answer": sample.llm_answer,
                    "has_interaction_predicted": sample.has_interaction_predicted,
                    "interactions_predicted": sample.interactions_predicted,
                    "human_extrinsic_hallucination": halluc_str,
                    "human_json_consistency": consist_str,
                    "human_notes": self._clean_free_text(notes_raw),
                    "reviewer_name": self._clean_free_text(reviewer.name),
                    "reviewer_name_normalized": reviewer.normalized_name,
                    "reviewer_email": reviewer.email,
                    "run_id": run_id,
                    "submitted_at": iso_utc,
                }
            )

        csv_bytes = buffer.getvalue().encode("utf-8")

        tmp_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="wb",
                dir=self._outputs_dir,
                prefix=".tmp_audit_",
                suffix=".csv",
                delete=False,
            ) as tmp_file:
                tmp_path = Path(tmp_file.name)
                tmp_file.write(csv_bytes)
                tmp_file.flush()
                os.fsync(tmp_file.fileno())

            published_path: Path | None = None
            for attempt in range(1, _MAX_COLLISION_RETRIES + 1):
                candidate_name = (
                    f"{base_stem}.csv" if attempt == 1 else f"{base_stem}_{attempt}.csv"
                )
                candidate = (base_resolved / candidate_name).resolve()
                if not candidate.is_relative_to(base_resolved):
                    raise ValueError(f"Output path {candidate} escapes {base_resolved}")
                try:
                    os.link(tmp_path, candidate)
                    published_path = candidate
                    break
                except FileExistsError:
                    continue

            if published_path is None:
                raise RuntimeError(
                    "Could not allocate unique output filename after "
                    f"{_MAX_COLLISION_RETRIES} attempts."
                )

            return published_path, csv_bytes
        finally:
            if tmp_path is not None:
                tmp_path.unlink(missing_ok=True)
