from __future__ import annotations

import logging
from pathlib import Path

import streamlit as st
from pydantic import ValidationError

from ddi_human_audit.config import load_settings
from ddi_human_audit.models import AuditSample
from ddi_human_audit.repository import CsvAuditLoader
from ddi_human_audit.rubric import load_codebook_markdown, resolve_codebook_path
from ddi_human_audit.service import AuditSubmissionService
from ddi_human_audit.ui.how_to_panel import render_how_to_panel
from ddi_human_audit.ui.review_panel import render_review_panel
from ddi_human_audit.ui.sidebar import render_sidebar
from ddi_human_audit.ui.state import init_session_state
from ddi_human_audit.ui.submit_panel import render_submit_panel

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)


@st.cache_data(show_spinner=False)
def _cached_load_samples(csv_path_str: str, mtime_ns: int) -> tuple[AuditSample, ...]:
    """Load immutable blinded samples keyed by file path and modification timestamp."""
    _ = mtime_ns
    return CsvAuditLoader().load(Path(csv_path_str))


@st.cache_data(show_spinner=False)
def _cached_load_codebook(codebook_path_str: str | None, mtime_ns: int) -> str:
    """Load the scoring codebook keyed by file path and modification timestamp."""
    _ = mtime_ns
    path = Path(codebook_path_str) if codebook_path_str is not None else None
    return load_codebook_markdown(path)


def main() -> None:
    try:
        settings = load_settings()
    except ValidationError as exc:
        st.set_page_config(page_title="DDI-RAG Human Audit — Configuration Error", layout="wide")
        st.error("Invalid application configuration in `.env` / environment variables.")
        st.code(str(exc))
        st.stop()
        return

    st.set_page_config(page_title=settings.app_title, layout="wide")

    try:
        csv_path = settings.ensure_source_csv_exists()
        samples = _cached_load_samples(str(csv_path), csv_path.stat().st_mtime_ns)
    except (FileNotFoundError, ValueError, OSError) as exc:
        st.title(settings.app_title)
        st.error(f"Failed to load blinded audit source CSV: {exc}")
        st.stop()
        return

    service = AuditSubmissionService.from_settings(settings)
    init_session_state(samples)

    codebook_path = resolve_codebook_path()
    codebook_markdown = _cached_load_codebook(
        str(codebook_path) if codebook_path is not None else None,
        codebook_path.stat().st_mtime_ns if codebook_path is not None else 0,
    )

    st.title(settings.app_title)
    st.caption(
        f"Blinded Clinical Evaluation Form | Run `{settings.run}` | "
        f"{len(samples)} Stratified Samples"
    )

    with st.expander("How to Score — Clinical Audit Codebook (Click to expand)", expanded=False):
        st.markdown(codebook_markdown)

    reviewer = render_sidebar(service, samples)

    tab_workbench, tab_submit, tab_how_to = st.tabs(
        ["1. Audit Workbench", "2. Review & Submit", "3. How to Score"]
    )
    with tab_workbench:
        render_review_panel(service, samples)
    with tab_submit:
        render_submit_panel(service, samples, reviewer)
    with tab_how_to:
        render_how_to_panel(codebook_markdown)


if __name__ == "__main__":
    main()
