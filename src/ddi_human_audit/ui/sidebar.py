from __future__ import annotations

from collections.abc import Sequence

import streamlit as st

from ddi_human_audit.models import AuditSample, ReviewerInfo
from ddi_human_audit.normalizer import build_reviewer_info
from ddi_human_audit.service import AuditSubmissionService
from ddi_human_audit.ui.state import (
    ACTIVE_REVIEWER_ID_KEY,
    ACTIVE_REVIEWER_KEY,
    CURRENT_INDEX_KEY,
    DRAFT_RESUMED_MSG_KEY,
    SAMPLE_JUMP_SELECT_KEY,
    SAMPLE_JUMP_SYNCED_LABEL_KEY,
    apply_draft_payload,
    get_annotations,
    get_current_index,
    get_submission_receipt,
    has_any_user_edits,
)


def _resolve_jump_selection(chosen: object, samples: Sequence[AuditSample]) -> int | None:
    """Resolve a selectbox value (int index or stale formatted label) into a valid sample index."""
    total = len(samples)
    if chosen is None or total <= 0:
        return None

    if isinstance(chosen, int) and not isinstance(chosen, bool):
        return max(0, min(chosen, total - 1))

    if isinstance(chosen, str):
        text = chosen.strip()
        if not text:
            return None
        try:
            idx = int(text)
            return max(0, min(idx, total - 1))
        except ValueError:
            pass

        # Streamlit's SelectboxSerde returns the raw formatted string when an option's
        # label changed (e.g. "[ ] AUDIT_001 (1/50)" -> "[x] AUDIT_001 (1/50)") or was
        # filtered out between reruns. Recover the sample index by exact audit_id token.
        id_to_idx = {sample.audit_id: idx for idx, sample in enumerate(samples)}
        for token in text.split():
            if token in id_to_idx:
                return id_to_idx[token]

    return None


def _on_jump_select_change(samples: Sequence[AuditSample]) -> None:
    chosen = st.session_state.get(SAMPLE_JUMP_SELECT_KEY)
    resolved = _resolve_jump_selection(chosen, samples)
    if resolved is not None:
        st.session_state[CURRENT_INDEX_KEY] = resolved
    if not isinstance(chosen, int) or isinstance(chosen, bool):
        st.session_state[SAMPLE_JUMP_SYNCED_LABEL_KEY] = None


def _on_reload_draft_click(
    service: AuditSubmissionService,
    reviewer: ReviewerInfo,
    samples: Sequence[AuditSample],
) -> None:
    existing_draft = service.load_draft(reviewer)
    if existing_draft is None:
        return
    restored_n = apply_draft_payload(existing_draft, samples)
    st.session_state[DRAFT_RESUMED_MSG_KEY] = (
        f"Reloaded draft from disk ({restored_n}/{len(samples)} completed)."
    )


def render_sidebar(
    service: AuditSubmissionService,
    samples: Sequence[AuditSample],
) -> ReviewerInfo | None:
    """Render reviewer identity form, progress tracker, and sample jump navigator."""
    is_submitted = get_submission_receipt() is not None
    annotations = get_annotations()

    with st.sidebar:
        st.header("Reviewer Profile")
        st.caption(f"Evaluation Run: `{service.settings.run}`")

        raw_name = st.text_input(
            "Full Name *",
            placeholder="e.g., Dr. Budi Santoso",
            key="reviewer_name_input",
            disabled=is_submitted,
        )
        raw_email = st.text_input(
            "Email Address *",
            placeholder="e.g., budi.santoso@example.org",
            key="reviewer_email_input",
            disabled=is_submitted,
        )

        reviewer: ReviewerInfo | None = None
        if raw_name.strip() and raw_email.strip():
            try:
                reviewer = build_reviewer_info(raw_name, raw_email)
                st.session_state[ACTIVE_REVIEWER_KEY] = reviewer
                st.caption(f"Normalized ID: `{reviewer.normalized_name}`")

                identity_token = (
                    f"{service.settings.run}:{reviewer.normalized_name}:{reviewer.email}"
                )
                if st.session_state.get(ACTIVE_REVIEWER_ID_KEY) != identity_token:
                    st.session_state[ACTIVE_REVIEWER_ID_KEY] = identity_token
                    st.session_state[DRAFT_RESUMED_MSG_KEY] = None
                    draft = service.load_draft(reviewer)
                    if draft is not None and not is_submitted:
                        if not has_any_user_edits(annotations):
                            restored_n = apply_draft_payload(draft, samples)
                            annotations = get_annotations()
                            st.session_state[DRAFT_RESUMED_MSG_KEY] = (
                                f"Resumed saved draft ({restored_n}/{len(samples)} completed)."
                            )
                    elif has_any_user_edits(annotations) and not is_submitted:
                        service.save_draft(
                            reviewer=reviewer,
                            annotations=annotations,
                            current_index=get_current_index(),
                        )
            except ValueError as exc:
                st.session_state[ACTIVE_REVIEWER_KEY] = None
                st.warning(str(exc))
        else:
            st.session_state[ACTIVE_REVIEWER_KEY] = None
            if raw_name.strip() or raw_email.strip():
                st.info(
                    "Enter both Full Name and Email Address to enable "
                    "draft autosave and submission."
                )

        resumed_msg = st.session_state.get(DRAFT_RESUMED_MSG_KEY)
        if resumed_msg:
            st.success(resumed_msg)

        if reviewer is not None and not is_submitted and service.settings.drafts_enabled:
            existing_draft = service.load_draft(reviewer)
            if existing_draft is not None and has_any_user_edits(annotations):
                st.button(
                    "Reload Saved Draft from Disk",
                    key="reload_disk_draft_btn",
                    on_click=_on_reload_draft_click,
                    args=(service, reviewer, samples),
                )

        st.divider()

        progress = service.compute_progress(samples, get_annotations())
        st.subheader("Audit Progress")
        st.progress(progress.completed / progress.total if progress.total else 0.0)
        st.write(
            f"**{progress.completed} / {progress.total}** completed "
            f"({progress.completion_pct:.1f}%)"
        )

        st.divider()
        st.subheader("Sample Navigator")

        filter_mode = st.radio(
            "Filter samples",
            options=["All", "Unanswered"],
            horizontal=True,
            key="nav_filter_mode",
        )

        annotations = get_annotations()
        filtered_indices = [
            idx
            for idx, sample in enumerate(samples)
            if filter_mode == "All" or not annotations[sample.audit_id].is_complete
        ]

        if not filtered_indices:
            st.session_state[SAMPLE_JUMP_SYNCED_LABEL_KEY] = None
            st.success("All samples have been annotated!")
        else:
            current_idx = get_current_index()
            desired_jump: int | None = current_idx if current_idx in filtered_indices else None

            def _format_sample_option(sample_idx: int) -> str:
                sample = samples[sample_idx]
                done = annotations[sample.audit_id].is_complete
                marker = "[x]" if done else "[ ]"
                return f"{marker} {sample.audit_id} ({sample_idx + 1}/{len(samples)})"

            desired_label: str | None = (
                _format_sample_option(desired_jump) if desired_jump is not None else None
            )
            existing_jump = st.session_state.get(SAMPLE_JUMP_SELECT_KEY)
            needs_sync = (
                SAMPLE_JUMP_SELECT_KEY not in st.session_state
                or isinstance(existing_jump, bool)
                or existing_jump != desired_jump
                or st.session_state.get(SAMPLE_JUMP_SYNCED_LABEL_KEY) != desired_label
            )
            if needs_sync:
                # Explicitly assign (never pop) before instantiation so Streamlit sets
                # selectbox_proto.set_value=True and keeps the browser ComboBox in sync.
                st.session_state[SAMPLE_JUMP_SELECT_KEY] = desired_jump
            st.session_state[SAMPLE_JUMP_SYNCED_LABEL_KEY] = desired_label

            st.selectbox(
                "Jump to sample",
                options=filtered_indices,
                placeholder="Select a sample...",
                format_func=_format_sample_option,
                key=SAMPLE_JUMP_SELECT_KEY,
                on_change=_on_jump_select_change,
                args=(samples,),
            )

    return reviewer
