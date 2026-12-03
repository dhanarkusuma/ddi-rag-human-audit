from __future__ import annotations

from collections.abc import Sequence
from typing import Literal

import streamlit as st

from ddi_human_audit.models import AuditSample
from ddi_human_audit.rubric import CONSISTENCY_LABELS, HALLUCINATION_LABELS
from ddi_human_audit.service import AuditSubmissionService
from ddi_human_audit.ui.context_view import render_retrieved_context
from ddi_human_audit.ui.state import (
    consist_widget_key,
    get_annotations,
    get_current_index,
    get_submission_receipt,
    hall_widget_key,
    notes_widget_key,
    set_current_index,
    sync_widget_callback,
    update_sample_annotation,
)

_HALLUC_OPTIONS: list[Literal[0, 1]] = [0, 1]
_CONSIST_OPTIONS: list[Literal[0, 1]] = [1, 0]


def _find_next_unanswered_index(
    samples: Sequence[AuditSample],
    start_idx: int,
) -> int | None:
    annotations = get_annotations()
    total = len(samples)
    for offset in range(1, total + 1):
        candidate = (start_idx + offset) % total
        if not annotations[samples[candidate].audit_id].is_complete:
            return candidate
    return None


def _navigate_relative(delta: int, total_samples: int) -> None:
    set_current_index(get_current_index() + delta, total_samples)


def _navigate_next_unanswered(samples: Sequence[AuditSample]) -> None:
    target = _find_next_unanswered_index(samples, get_current_index())
    if target is not None:
        set_current_index(target, len(samples))


def render_review_panel(
    service: AuditSubmissionService,
    samples: Sequence[AuditSample],
) -> None:
    """Render the single-sample blinded clinical evidence & scoring workbench."""
    if not samples:
        st.warning("No audit samples loaded.")
        return

    is_submitted = get_submission_receipt() is not None
    current_idx = get_current_index()
    sample = samples[current_idx]
    annotations = get_annotations()
    ann = annotations[sample.audit_id]

    # Top navigation bar
    nav_col1, nav_col2, nav_col3, nav_col4 = st.columns([3, 1, 1, 1.4])
    with nav_col1:
        status_badge = "Completed" if ann.is_complete else "Pending"
        st.subheader(
            f"Sample {current_idx + 1} of {len(samples)} — `{sample.audit_id}` ({status_badge})"
        )
    with nav_col2:
        st.button(
            "Previous",
            width="stretch",
            disabled=current_idx <= 0,
            key="prev_sample_btn",
            on_click=_navigate_relative,
            args=(-1, len(samples)),
        )
    with nav_col3:
        st.button(
            "Next",
            width="stretch",
            disabled=current_idx >= len(samples) - 1,
            key="next_sample_btn",
            on_click=_navigate_relative,
            args=(1, len(samples)),
        )
    with nav_col4:
        next_unanswered = _find_next_unanswered_index(samples, current_idx)
        st.button(
            "Next Unanswered",
            width="stretch",
            disabled=next_unanswered is None,
            key="next_unanswered_btn",
            on_click=_navigate_next_unanswered,
            args=(samples,),
        )

    left_col, right_col = st.columns([1.15, 1.0], gap="large")

    with left_col:
        st.markdown("#### User Query")
        st.info(sample.user_query)

        st.markdown("#### Retrieved Context *(Sole Grounding Reference)*")
        render_retrieved_context(sample.retrieved_context)

    with right_col:
        st.markdown("#### Model Narrative (`llm_answer`)")
        with st.container(border=True):
            if sample.llm_answer.strip():
                st.write(sample.llm_answer)
            else:
                st.caption("(Empty model answer)")

        st.markdown("#### Structured Model Fields")
        with st.container(border=True):
            polarity_text = (
                "1 (Yes — Interaction Predicted)"
                if sample.has_interaction_predicted == 1
                else "0 (No — No Interaction Predicted)"
            )
            st.markdown(f"- **`has_interaction_predicted`**: `{polarity_text}`")
            items = sample.interaction_items
            if items:
                st.markdown("- **`interactions_predicted`**:")
                for item in items:
                    st.markdown(f"  - `{item}`")
            else:
                st.markdown("- **`interactions_predicted`**: *(none)*")

        st.markdown("#### Human Clinical Audit Verdict")
        with st.container(border=True):
            hall_key = hall_widget_key(sample.audit_id)
            cons_key = consist_widget_key(sample.audit_id)
            notes_key = notes_widget_key(sample.audit_id)

            if hall_key not in st.session_state:
                st.session_state[hall_key] = (
                    ann.human_extrinsic_hallucination
                    if ann.human_extrinsic_hallucination in _HALLUC_OPTIONS
                    else None
                )
            if cons_key not in st.session_state:
                st.session_state[cons_key] = (
                    ann.human_json_consistency
                    if ann.human_json_consistency in _CONSIST_OPTIONS
                    else None
                )
            if notes_key not in st.session_state:
                st.session_state[notes_key] = ann.human_notes

            selected_halluc = st.radio(
                "1. Extrinsic Hallucination "
                "(Faithfulness of LLM Answer ONLY to Retrieved Context) *",
                options=_HALLUC_OPTIONS,
                index=None,
                format_func=lambda val: HALLUCINATION_LABELS[val],
                key=hall_key,
                disabled=is_submitted,
                on_change=sync_widget_callback,
                args=(service, sample.audit_id),
            )

            selected_consist = st.radio(
                "2. JSON Consistency (Agreement between LLM Answer & Structured Model Fields) *",
                options=_CONSIST_OPTIONS,
                index=None,
                format_func=lambda val: CONSISTENCY_LABELS[val],
                key=cons_key,
                disabled=is_submitted,
                on_change=sync_widget_callback,
                args=(service, sample.audit_id),
            )

            entered_notes = st.text_area(
                "3. Reviewer Notes (Optional rationale or edge-case observations)",
                placeholder=(
                    "Optional: note specific unsupported claims, missing pairs, "
                    "or severity mismatches..."
                ),
                height=90,
                key=notes_key,
                disabled=is_submitted,
                on_change=sync_widget_callback,
                args=(service, sample.audit_id),
            )

            if not is_submitted:
                update_sample_annotation(
                    service,
                    sample.audit_id,
                    hallucination=selected_halluc,
                    consistency=selected_consist,
                    notes=entered_notes,
                )
