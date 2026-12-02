from __future__ import annotations

import json
import sys
import types
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ddi_human_audit.config import AppSettings
from ddi_human_audit.models import AuditAnnotation
from ddi_human_audit.normalizer import build_reviewer_info
from ddi_human_audit.service import AuditSubmissionService

REPO_ROOT = Path(__file__).resolve().parent.parent
EVAL_SRC = REPO_ROOT / "evaluation" / "src"


def _load_evaluation_scorer() -> tuple[Any, Any]:
    """Import compute_human_audit_agreement & JudgeOutput without triggering CLI imports."""
    for pkg_name, pkg_dir in [
        ("evaluation_ddi_rag", EVAL_SRC / "evaluation_ddi_rag"),
        ("evaluation_ddi_rag.evaluators", EVAL_SRC / "evaluation_ddi_rag" / "evaluators"),
        ("evaluation_ddi_rag.runners", EVAL_SRC / "evaluation_ddi_rag" / "runners"),
        ("evaluation_ddi_rag.reporters", EVAL_SRC / "evaluation_ddi_rag" / "reporters"),
        ("evaluation_ddi_rag.qa_builder", EVAL_SRC / "evaluation_ddi_rag" / "qa_builder"),
        ("evaluation_ddi_rag.loaders", EVAL_SRC / "evaluation_ddi_rag" / "loaders"),
    ]:
        if pkg_name not in sys.modules:
            mod = types.ModuleType(pkg_name)
            mod.__path__ = [str(pkg_dir)]
            sys.modules[pkg_name] = mod

    if str(EVAL_SRC) not in sys.path:
        sys.path.insert(0, str(EVAL_SRC))

    from evaluation_ddi_rag.evaluators.human_audit import (  # type: ignore[import-not-found]
        compute_human_audit_agreement,
    )
    from evaluation_ddi_rag.runners.base import JudgeOutput  # type: ignore[import-not-found]

    return compute_human_audit_agreement, JudgeOutput


def test_submitted_csv_is_100_percent_compatible_with_evaluation_cohen_kappa_scorer(
    tmp_path: Path,
) -> None:
    """Verify exported CSV works directly with evaluation's compute_human_audit_agreement()."""
    compute_human_audit_agreement, JudgeOutput = _load_evaluation_scorer()

    reports_dir = REPO_ROOT / "evaluation" / "reports"
    key_path = reports_dir / "run_20261201" / "human_audit.key.json"
    key_map: dict[str, dict[str, Any]] = json.loads(key_path.read_text(encoding="utf-8"))

    settings = AppSettings(
        _env_file=None,  # type: ignore[call-arg]
        RUN="run_20261201",
        REPORTS_DIR=reports_dir,
        OUTPUTS_DIR=tmp_path / "outputs",
    )
    service = AuditSubmissionService.from_settings(settings)
    samples = service.load_samples()
    assert len(samples) == 50

    annotations: dict[str, AuditAnnotation] = {}
    judge_records: dict[str, dict[str, Any]] = {}

    for idx, sample in enumerate(samples):
        h_val = 1 if idx % 5 == 0 else 0
        c_val = 0 if idx % 7 == 0 else 1
        annotations[sample.audit_id] = AuditAnnotation(
            audit_id=sample.audit_id,
            human_extrinsic_hallucination=h_val,  # type: ignore[arg-type]
            human_json_consistency=c_val,  # type: ignore[arg-type]
            human_notes=f"Clinical review note for {sample.audit_id}",
        )

        meta = key_map[sample.audit_id]
        sys_name = meta["system_name"]
        query_id = meta["query_id"]
        judge_records.setdefault(sys_name, {})[query_id] = JudgeOutput(
            extrinsic_hallucination=h_val,
            json_consistency=c_val,
            rationale="Mock agreement check",
        )

    reviewer = build_reviewer_info("Dr. Dhanar Kusuma", "dhanar@example.com")
    receipt = service.submit(
        reviewer=reviewer,
        samples=samples,
        annotations=annotations,
        now=datetime(2026, 12, 2, 11, 15, 0, tzinfo=UTC),
    )

    metrics = compute_human_audit_agreement(
        human_csv_path=receipt.output_path,
        judge_records=judge_records,
        key_file_path=key_path,
    )

    assert metrics["n_annotated"] == 50
    assert metrics["hallucination_agreement_pct"] == 100.0
    assert metrics["hallucination_cohen_kappa"] == 1.0
    assert metrics["consistency_agreement_pct"] == 100.0
    assert metrics["consistency_cohen_kappa"] == 1.0

    # Introduce 1 disagreement and confirm Cohen's kappa reflects partial agreement
    first_meta = key_map["AUDIT_001"]
    judge_records[first_meta["system_name"]][first_meta["query_id"]] = JudgeOutput(
        extrinsic_hallucination=0,  # differs from human h_val=1 on idx=0
        json_consistency=1,  # differs from human c_val=0 on idx=0
        rationale="Controlled disagreement",
    )
    metrics_diff = compute_human_audit_agreement(
        human_csv_path=receipt.output_path,
        judge_records=judge_records,
        key_file_path=key_path,
    )
    assert metrics_diff["n_annotated"] == 50
    assert metrics_diff["hallucination_agreement_pct"] == 98.0
    assert 0.85 < metrics_diff["hallucination_cohen_kappa"] < 1.0
