from __future__ import annotations

import streamlit as st

from ddi_human_audit.rubric import CLINICAL_RUBRIC_MARKDOWN


def render_how_to_panel(codebook_markdown: str) -> None:
    """Render the full Human Clinical Audit Codebook and scoring instructions."""
    with st.container(border=True):
        st.markdown(codebook_markdown)

    if codebook_markdown.strip() != CLINICAL_RUBRIC_MARKDOWN.strip():
        with st.expander("English Quick Reference Rubric (LLM-Judge Alignment)", expanded=False):
            st.markdown(CLINICAL_RUBRIC_MARKDOWN)
