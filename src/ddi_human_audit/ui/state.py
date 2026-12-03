from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Literal

import streamlit as st

from ddi_human_audit.models import (
    AuditAnnotation,
    AuditSample,
    DraftPayload,
    ReviewerInfo,
    SubmissionReceipt,
)
from ddi_human_audit.service import AuditSubmissionService

ANNOTATIONS_KEY = "annotations"
CURRENT_INDEX_KEY = "current_index"
ACTIVE_REVIEWER_KEY = "active_reviewer"
ACTIVE_REVIEWER_ID_KEY = "active_reviewer_identity"
SUBMISSION_RECEIPT_KEY = "submission_receipt"
DRAFT_RESUMED_MSG_KEY = "draft_resumed_message"


SAMPLE_JUMP_SELECT_KEY = "sample_jump_select"
SAMPLE_JUMP_SYNCED_LABEL_KEY = "_sample_jump_synced_label"


def hall_widget_key(audit_id: str) -> str:
    return f"halluc_{audit_id}"


def consist_widget_key(audit_id: str) -> str:
    return f"consist_{audit_id}"


def notes_widget_key(audit_id: str) -> str:
    return f"notes_{audit_id}"


def init_session_state(samples: Sequence[AuditSample]) -> None:
    """Initialize per-browser session state keys idempotently."""
    if ANNOTATIONS_KEY not in st.session_state:
        st.session_state[ANNOTATIONS_KEY] = {
            sample.audit_id: AuditAnnotation(audit_id=sample.audit_id) for sample in samples
        }
    else:
        existing: dict[str, AuditAnnotation] = st.session_state[ANNOTATIONS_KEY]
        for sample in samples:
            if sample.audit_id not in existing:
                existing[sample.audit_id] = AuditAnnotation(audit_id=sample.audit_id)

    if CURRENT_INDEX_KEY not in st.session_state:
        st.session_state[CURRENT_INDEX_KEY] = 0
    else:
        idx = int(st.session_state[CURRENT_INDEX_KEY])
        st.session_state[CURRENT_INDEX_KEY] = max(0, min(idx, max(0, len(samples) - 1)))

    st.session_state.setdefault(ACTIVE_REVIEWER_KEY, None)
    st.session_state.setdefault(ACTIVE_REVIEWER_ID_KEY, None)
    st.session_state.setdefault(SUBMISSION_RECEIPT_KEY, None)
    st.session_state.setdefault(DRAFT_RESUMED_MSG_KEY, None)
    st.session_state.setdefault(SAMPLE_JUMP_SYNCED_LABEL_KEY, None)


def get_annotations() -> dict[str, AuditAnnotation]:
    return st.session_state[ANNOTATIONS_KEY]


def get_current_index() -> int:
    return int(st.session_state[CURRENT_INDEX_KEY])


def set_current_index(index: int, total_samples: int) -> None:
    if total_samples <= 0:
        st.session_state[CURRENT_INDEX_KEY] = 0
        return
    st.session_state[CURRENT_INDEX_KEY] = max(0, min(index, total_samples - 1))


def get_active_reviewer() -> ReviewerInfo | None:
    return st.session_state.get(ACTIVE_REVIEWER_KEY)


def get_submission_receipt() -> SubmissionReceipt | None:
    return st.session_state.get(SUBMISSION_RECEIPT_KEY)


def set_submission_receipt(receipt: SubmissionReceipt | None) -> None:
    st.session_state[SUBMISSION_RECEIPT_KEY] = receipt


def has_any_user_edits(annotations: Mapping[str, AuditAnnotation]) -> bool:
    return any(
        ann.human_extrinsic_hallucination is not None
        or ann.human_json_consistency is not None
        or bool(ann.human_notes.strip())
        for ann in annotations.values()
    )


def apply_draft_payload(draft: DraftPayload, samples: Sequence[AuditSample]) -> int:
    """Restore saved draft annotations into session state and clear cached widget keys."""
    valid_ids = {s.audit_id for s in samples}
    restored: dict[str, AuditAnnotation] = {
        s.audit_id: AuditAnnotation(audit_id=s.audit_id) for s in samples
    }
    completed = 0
    for audit_id, ann in draft.annotations.items():
        if audit_id in valid_ids:
            restored[audit_id] = ann.model_copy(deep=True)
            if ann.is_complete:
                completed += 1

    # Clear off-screen widget keys and explicitly write the target sample's widget keys
    # so Streamlit sends set_value=True to the browser even when staying on the same sample.
    set_current_index(draft.current_index, len(samples))
    target_idx = get_current_index()
    target_id = samples[target_idx].audit_id if samples else None
    for s in samples:
        if s.audit_id == target_id:
            ann = restored[s.audit_id]
            st.session_state[hall_widget_key(s.audit_id)] = ann.human_extrinsic_hallucination
            st.session_state[consist_widget_key(s.audit_id)] = ann.human_json_consistency
            st.session_state[notes_widget_key(s.audit_id)] = ann.human_notes
        else:
            st.session_state.pop(hall_widget_key(s.audit_id), None)
            st.session_state.pop(consist_widget_key(s.audit_id), None)
            st.session_state.pop(notes_widget_key(s.audit_id), None)

    st.session_state[ANNOTATIONS_KEY] = restored
    st.session_state[SAMPLE_JUMP_SYNCED_LABEL_KEY] = None
    return completed


def update_sample_annotation(
    service: AuditSubmissionService,
    audit_id: str,
    *,
    hallucination: Literal[0, 1] | None,
    consistency: Literal[0, 1] | None,
    notes: str,
) -> bool:
    """Update annotation if changed and trigger atomic draft autosave. Returns True if mutated."""
    annotations = get_annotations()
    current = annotations.get(audit_id) or AuditAnnotation(audit_id=audit_id)

    if (
        current.human_extrinsic_hallucination == hallucination
        and current.human_json_consistency == consistency
        and current.human_notes == notes
    ):
        return False

    annotations[audit_id] = AuditAnnotation(
        audit_id=audit_id,
        human_extrinsic_hallucination=hallucination,
        human_json_consistency=consistency,
        human_notes=notes,
    )

    reviewer = get_active_reviewer()
    if reviewer is not None:
        service.save_draft(
            reviewer=reviewer,
            annotations=annotations,
            current_index=get_current_index(),
        )
    return True


def sync_widget_callback(service: AuditSubmissionService, audit_id: str) -> None:
    """Streamlit on_change callback syncing widget state before sidebar/tabs render."""
    raw_hall = st.session_state.get(hall_widget_key(audit_id))
    raw_cons = st.session_state.get(consist_widget_key(audit_id))
    raw_notes = st.session_state.get(notes_widget_key(audit_id), "")

    hall_val: Literal[0, 1] | None = raw_hall if raw_hall in (0, 1) else None
    cons_val: Literal[0, 1] | None = raw_cons if raw_cons in (0, 1) else None

    update_sample_annotation(
        service,
        audit_id,
        hallucination=hall_val,
        consistency=cons_val,
        notes=str(raw_notes),
    )


def reset_audit_session(samples: Sequence[AuditSample]) -> None:
    """Reset annotations, widget keys, and submission lock to start a fresh review."""
    first_id = samples[0].audit_id if samples else None
    for sample in samples:
        if sample.audit_id == first_id:
            st.session_state[hall_widget_key(sample.audit_id)] = None
            st.session_state[consist_widget_key(sample.audit_id)] = None
            st.session_state[notes_widget_key(sample.audit_id)] = ""
        else:
            st.session_state.pop(hall_widget_key(sample.audit_id), None)
            st.session_state.pop(consist_widget_key(sample.audit_id), None)
            st.session_state.pop(notes_widget_key(sample.audit_id), None)

    st.session_state[SAMPLE_JUMP_SYNCED_LABEL_KEY] = None
    st.session_state[ANNOTATIONS_KEY] = {
        sample.audit_id: AuditAnnotation(audit_id=sample.audit_id) for sample in samples
    }
    st.session_state[CURRENT_INDEX_KEY] = 0
    st.session_state[SUBMISSION_RECEIPT_KEY] = None
    st.session_state[DRAFT_RESUMED_MSG_KEY] = None
