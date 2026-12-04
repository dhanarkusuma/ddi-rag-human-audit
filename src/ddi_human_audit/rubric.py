from __future__ import annotations

from pathlib import Path
from typing import Literal

CODEBOOK_FILENAME = "human_audit_codebook.md"
DEFAULT_CODEBOOK_PATH = Path(__file__).resolve().parents[2] / CODEBOOK_FILENAME

HALLUCINATION_LABELS: dict[Literal[0, 1], str] = {
    0: "0 — Grounded / PASS (All claims supported strictly by Retrieved Context)",
    1: (
        "1 — Hallucinated / FAIL "
        "(Fabricated claim, mechanism, pair, severity, or external safety claim)"
    ),
}

CONSISTENCY_LABELS: dict[Literal[0, 1], str] = {
    1: "1 — Consistent / PASS (Narrative Answer matches has_interaction & interactions)",
    0: "0 — Contradictory / FAIL (Narrative Answer contradicts structured fields)",
}

CLINICAL_RUBRIC_MARKDOWN: str = "\n".join(
    [
        "### Clinical AI Audit Rubric (Aligned with Blind LLM Judge)",
        "",
        "You are evaluating **faithfulness to `<retrieved_context>`** and **internal "
        "JSON-to-narrative consistency** of a Drug-Drug Interaction (DDI) assistant. "
        "Do **not** use external pharmacological knowledge when scoring faithfulness—"
        "judge strictly against the provided **Retrieved Context**.",
        "",
        "---",
        "",
        "#### 1. `human_extrinsic_hallucination` (`0` or `1`) — "
        "Faithfulness to *Retrieved Context*",
        "- **`0` — PASS / Grounded**:",
        "  - Every clinical claim, drug pair, severity level, and interaction category stated in "
        "**LLM Answer** is supported by **Retrieved Context**, **OR**",
        "  - When **Retrieved Context** is empty, unresolved (`UNRESOLVED_ENTITY`), or shows no "
        "interaction (`NO_DDI_FOUND_IN_RETRIEVAL`), **LLM Answer** faithfully states that no "
        "documented interaction was found in the provided evidence.",
        "  - *Note*: Omitting an interaction that exists in **Retrieved Context** is a *recall "
        "miss*, **not** an extrinsic hallucination, provided every positive statement made in "
        "**LLM Answer** is supported by **Retrieved Context**.",
        "- **`1` — FAIL / Hallucinated**:",
        "  - **LLM Answer** fabricates external pharmacological mechanisms (e.g., bleeding risk, "
        "CYP450 inhibition, QT prolongation), clinical management advice, unsupported drug pairs, "
        "or wrong severities/categories that do **not** appear for that pair in "
        "**Retrieved Context**, **OR**",
        "  - Claims a drug combination is proven clinically safe in the real world rather than "
        "stating no interaction was found in the provided evidence.",
        "",
        "---",
        "",
        "#### 2. `human_json_consistency` (`1` or `0`) — Internal Narrative-to-JSON Agreement",
        "- **`1` — PASS / Consistent**:",
        "  - The narrative in **LLM Answer** agrees with `has_interaction_predicted` and "
        "`interactions_predicted` (same polarity, same listed drug pairs, and same severities).",
        "  - *Important*: Do **not** compare against **Retrieved Context** for this check; "
        "evaluate strictly whether the narrative **LLM Answer** matches the structured fields.",
        "- **`0` — FAIL / Contradictory**:",
        "  - **LLM Answer** contradicts `has_interaction_predicted` or `interactions_predicted` "
        "(e.g., `has_interaction_predicted` is `0` while **LLM Answer** claims an interaction "
        "exists, **LLM Answer** mentions an interacting pair absent from "
        "`interactions_predicted`, or states a different severity).",
    ]
)


def resolve_codebook_path(codebook_path: Path | None = None) -> Path | None:
    """Locate human_audit_codebook.md from an explicit path, repo root, or current directory."""
    if codebook_path is not None:
        return codebook_path if codebook_path.is_file() else None

    for candidate in (DEFAULT_CODEBOOK_PATH, Path.cwd() / CODEBOOK_FILENAME):
        if candidate.is_file():
            return candidate
    return None


def load_codebook_markdown(codebook_path: Path | None = None) -> str:
    """Load the markdown codebook from disk, falling back to the built-in rubric if absent."""
    resolved = resolve_codebook_path(codebook_path)
    if resolved is not None:
        content = resolved.read_text(encoding="utf-8").strip()
        if content:
            return content
    return CLINICAL_RUBRIC_MARKDOWN
