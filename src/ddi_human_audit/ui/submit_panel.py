from __future__ import annotations

from collections.abc import Sequence

import streamlit as st

from ddi_human_audit.models import AuditSample, ReviewerInfo
from ddi_human_audit.normalizer import build_reviewer_info
from ddi_human_audit.service import AuditSubmissionService, IncompleteAuditError
from ddi_human_audit.ui.state import (
    get_annotations,
    get_submission_receipt,
    reset_audit_session,
    set_submission_receipt,
)


def render_submit_panel(
    service: AuditSubmissionService,
    samples: Sequence[AuditSample],
    reviewer: ReviewerInfo | None,
) -> None:
    """Render completeness summary table, final submission action, and receipt view."""
    receipt = get_submission_receipt()

    if receipt is not None:
        st.success(f"Audit successfully submitted and saved to `{receipt.output_path}`")

        col1, col2, col3, col4 = st.columns(4)
        col1.metric("Total Samples", receipt.total_samples)
        col2.metric("Annotated", receipt.annotated_count)
        col3.metric("Hallucinations (1)", receipt.hallucination_count)
        col4.metric("Inconsistencies (0)", receipt.inconsistent_count)

        st.markdown(
            f"- **Reviewer**: {receipt.reviewer.name} (`{receipt.reviewer.email}`)\n"
            f"- **Normalized Slug**: `{receipt.reviewer.normalized_name}`\n"
            f"- **Evaluation Run**: `{receipt.run_id}`\n"
            f"- **Output Filename**: `{receipt.filename}`"
        )

        action_col1, action_col2 = st.columns([1, 1])
        with action_col1:
            st.download_button(
                "Download Submitted CSV Backup",
                data=receipt.csv_bytes,
                file_name=receipt.filename,
                mime="text/csv",
                width="stretch",
                key="download_receipt_btn",
            )
        with action_col2:
            st.button(
                "Start New Audit Session",
                width="stretch",
                key="new_session_btn",
                on_click=reset_audit_session,
                args=(samples,),
            )
        return

    annotations = get_annotations()
    progress = service.compute_progress(samples, annotations)

    st.subheader("Pre-Submission Checklist & Summary")

    if reviewer is None:
        st.warning(
            "Reviewer identity incomplete: please enter a valid Full Name "
            "and Email Address in the left sidebar."
        )
    else:
        st.info(
            f"Submitting as **{reviewer.name}** (`{reviewer.email}`) -> "
            f"filename suffix `_{service.settings.run}_{reviewer.normalized_name}.csv`"
        )

    if progress.missing_ids:
        preview = ", ".join(progress.missing_ids[:10])
        more = (
            f" (+{len(progress.missing_ids) - 10} more)" if len(progress.missing_ids) > 10 else ""
        )
        if service.settings.allow_partial_submit:
            st.warning(
                f"Partial submission enabled: {len(progress.missing_ids)} sample(s) "
                f"currently unanswered ({preview}{more})."
            )
        else:
            st.warning(
                f"{len(progress.missing_ids)} sample(s) still require both scores "
                f"before submission: {preview}{more}."
            )
    else:
        st.success(f"All {progress.total} samples are complete and ready for submission!")

    summary_rows = []
    for sample in samples:
        ann = annotations[sample.audit_id]
        summary_rows.append(
            {
                "audit_id": sample.audit_id,
                "extrinsic_hallucination": (
                    str(ann.human_extrinsic_hallucination)
                    if ann.human_extrinsic_hallucination is not None
                    else "—"
                ),
                "json_consistency": (
                    str(ann.human_json_consistency)
                    if ann.human_json_consistency is not None
                    else "—"
                ),
                "notes": ann.human_notes.strip(),
                "status": "Complete" if ann.is_complete else "Pending",
            }
        )

    st.dataframe(summary_rows, width="stretch", hide_index=True)

    if st.button(
        "Submit Final Human Audit",
        type="primary",
        width="stretch",
        key="submit_audit_btn",
    ):
        raw_name = str(st.session_state.get("reviewer_name_input", ""))
        raw_email = str(st.session_state.get("reviewer_email_input", ""))
        try:
            resolved_reviewer = (
                reviewer if reviewer is not None else build_reviewer_info(raw_name, raw_email)
            )
            saved_receipt = service.submit(
                reviewer=resolved_reviewer,
                samples=samples,
                annotations=annotations,
            )
            set_submission_receipt(saved_receipt)
            st.rerun()
        except (IncompleteAuditError, ValueError, OSError) as exc:
            st.error(str(exc))
