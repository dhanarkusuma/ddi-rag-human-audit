from __future__ import annotations

import csv
from pathlib import Path

import pytest

from ddi_human_audit.config import AppSettings
from ddi_human_audit.models import CANONICAL_CSV_COLUMNS


def write_sample_audit_csv(csv_path: Path, n_rows: int = 3) -> Path:
    """Create a synthetic blinded human_audit.csv matching the canonical 9-column schema."""
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with open(csv_path, mode="w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=list(CANONICAL_CSV_COLUMNS),
            lineterminator="\n",
        )
        writer.writeheader()
        for idx in range(1, n_rows + 1):
            has_inter = 1 if idx % 2 == 1 else 0
            writer.writerow(
                {
                    "audit_id": f"AUDIT_{idx:03d}",
                    "user_query": f"Assess DDI risk for regimen #{idx}.",
                    "retrieved_context": f"Line 1 of context #{idx}\nLine 2: DrugA + DrugB (Major)",
                    "llm_answer": (
                        "Major interaction between DrugA and DrugB."
                        if has_inter
                        else "No documented interaction found in context."
                    ),
                    "has_interaction_predicted": has_inter,
                    "interactions_predicted": "DrugA + DrugB (Major)" if has_inter else "",
                    "human_extrinsic_hallucination": "",
                    "human_json_consistency": "",
                    "human_notes": "",
                }
            )
    return csv_path


@pytest.fixture()
def sandbox_settings(tmp_path: Path) -> AppSettings:
    reports_dir = tmp_path / "reports"
    outputs_dir = tmp_path / "outputs"
    run_id = "run_20261201"
    write_sample_audit_csv(reports_dir / run_id / "human_audit.csv", n_rows=3)
    return AppSettings(
        _env_file=None,  # type: ignore[call-arg]
        RUN=run_id,
        REPORTS_DIR=reports_dir,
        OUTPUTS_DIR=outputs_dir,
    )
