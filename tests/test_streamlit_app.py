from __future__ import annotations

import csv
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from ddi_human_audit.models import AuditSample
from ddi_human_audit.rubric import CLINICAL_RUBRIC_MARKDOWN, load_codebook_markdown
from ddi_human_audit.ui.sidebar import _resolve_jump_selection
from tests.conftest import write_sample_audit_csv

REPO_ROOT = Path(__file__).resolve().parent.parent
APP_PATH = str(REPO_ROOT / "app.py")


@pytest.fixture()
def ui_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    reports_dir = tmp_path / "reports"
    outputs_dir = tmp_path / "outputs"
    run_id = "run_20261201"
    write_sample_audit_csv(reports_dir / run_id / "human_audit.csv", n_rows=2)

    monkeypatch.setenv("RUN", run_id)
    monkeypatch.setenv("REPORTS_DIR", str(reports_dir))
    monkeypatch.setenv("OUTPUTS_DIR", str(outputs_dir))
    monkeypatch.setenv("DRAFTS_ENABLED", "true")
    monkeypatch.setenv("ALLOW_PARTIAL_SUBMIT", "false")
    monkeypatch.setenv("TIMESTAMP_TZ", "UTC")
    return outputs_dir


def test_app_initializes_unset_radios_and_blocks_incomplete_submit(ui_env: Path) -> None:
    at = AppTest.from_file(APP_PATH, default_timeout=15)
    at.run()
    assert not at.exception

    # Radios MUST default strictly to None (never pre-selecting 0 or 1)
    assert at.radio(key="halluc_AUDIT_001").value is None
    assert at.radio(key="consist_AUDIT_001").value is None

    # Clicking submit without reviewer & annotations shows clear error and writes nothing
    at.button(key="submit_audit_btn").click().run()
    assert not at.exception
    assert len(at.error) >= 1
    assert not list(ui_env.glob("*.csv"))


def test_app_end_to_end_annotation_draft_resume_and_submission(ui_env: Path) -> None:
    # Session 1: Reviewer enters identity and annotates sample 1, creating an autosaved draft
    at1 = AppTest.from_file(APP_PATH, default_timeout=15)
    at1.run()

    at1.text_input(key="reviewer_name_input").set_value("Dr. José Kusuma").run()
    at1.text_input(key="reviewer_email_input").set_value("Jose.Kusuma@Example.ORG").run()

    at1.radio(key="halluc_AUDIT_001").set_value(0).run()
    at1.radio(key="consist_AUDIT_001").set_value(1).run()
    at1.text_area(key="notes_AUDIT_001").set_value("Verified grounded.").run()

    draft_files = list((ui_env / ".drafts").glob("*.draft.json"))
    assert len(draft_files) == 1

    # Session 2: Simulate browser reload -> re-entering identity restores AUDIT_001 automatically
    at2 = AppTest.from_file(APP_PATH, default_timeout=15)
    at2.run()
    at2.text_input(key="reviewer_name_input").set_value("Dr. José Kusuma").run()
    at2.text_input(key="reviewer_email_input").set_value("jose.kusuma@example.org").run()

    assert at2.radio(key="halluc_AUDIT_001").value == 0
    assert at2.radio(key="consist_AUDIT_001").value == 1

    # Navigate to sample 2 (AUDIT_002) and complete annotation
    at2.button(key="next_sample_btn").click().run()
    assert at2.radio(key="halluc_AUDIT_002").value is None
    at2.radio(key="halluc_AUDIT_002").set_value(1).run()
    at2.radio(key="consist_AUDIT_002").set_value(0).run()

    # Submit final audit
    at2.button(key="submit_audit_btn").click().run()
    assert not at2.exception

    exported = list(ui_env.glob("*_run_20261201_dr_jose_kusuma.csv"))
    assert len(exported) == 1

    # Active draft is cleaned up after successful submission
    assert not list((ui_env / ".drafts").glob("*.draft.json"))

    with open(exported[0], encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 2
    assert rows[0]["audit_id"] == "AUDIT_001"
    assert rows[0]["human_extrinsic_hallucination"] == "0"
    assert rows[0]["human_json_consistency"] == "1"
    assert rows[0]["human_notes"] == "Verified grounded."
    assert rows[0]["reviewer_name"] == "Dr. José Kusuma"
    assert rows[0]["reviewer_email"] == "jose.kusuma@example.org"
    assert rows[1]["audit_id"] == "AUDIT_002"
    assert rows[1]["human_extrinsic_hallucination"] == "1"
    assert rows[1]["human_json_consistency"] == "0"

    # Clicking "Start New Audit Session" unlocks a fresh review session
    at2.button(key="new_session_btn").click().run()
    assert not at2.exception
    assert at2.radio(key="halluc_AUDIT_001").value is None

    # Sidebar sample_jump_select dropdown jumps directly to AUDIT_002
    at2.selectbox(key="sample_jump_select").set_value(1).run()
    assert not at2.exception
    assert at2.radio(key="halluc_AUDIT_002").value is None


def test_app_smoke_against_real_run_20261201(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Smoke-test app.py against real .env RUN=run_20261201 (50 blinded samples)."""
    monkeypatch.delenv("RUN", raising=False)
    monkeypatch.delenv("REPORTS_DIR", raising=False)
    monkeypatch.setenv("OUTPUTS_DIR", str(tmp_path / "outputs"))

    at = AppTest.from_file(APP_PATH, default_timeout=15)
    at.run()
    assert not at.exception
    assert len(at.selectbox(key="sample_jump_select").options) == 50
    assert at.radio(key="halluc_AUDIT_001").value is None
    assert at.radio(key="consist_AUDIT_001").value is None

    # AUDIT_001 is a graph-formatted context -> Graph & Summary + Raw Context tabs appear
    tab_labels = [tab.label for tab in at.tabs]
    assert "Graph & Summary" in tab_labels
    assert "Raw Context" in tab_labels

    # AUDIT_002 is a document-chunk context -> renders verbatim without graph tabs
    at.selectbox(key="sample_jump_select").set_value(1).run()
    assert not at.exception
    tab_labels_doc = [tab.label for tab in at.tabs]
    assert "Graph & Summary" not in tab_labels_doc


def test_resolve_jump_selection_handles_int_and_stale_formatted_labels() -> None:
    samples = [
        AuditSample(
            audit_id="AUDIT_01",
            user_query="q1",
            retrieved_context="c1",
            llm_answer="a1",
            has_interaction_predicted=1,
            interactions_predicted="",
        ),
        AuditSample(
            audit_id="AUDIT_010",
            user_query="q2",
            retrieved_context="c2",
            llm_answer="a2",
            has_interaction_predicted=0,
            interactions_predicted="",
        ),
    ]

    assert _resolve_jump_selection(1, samples) == 1
    assert _resolve_jump_selection(99, samples) == 1
    assert _resolve_jump_selection(-5, samples) == 0
    assert _resolve_jump_selection("1", samples) == 1
    assert _resolve_jump_selection("[ ] AUDIT_010 (2/2)", samples) == 1
    assert _resolve_jump_selection("[x] AUDIT_01 (1/2)", samples) == 0
    assert _resolve_jump_selection("not-a-valid-option", samples) is None
    assert _resolve_jump_selection(None, samples) is None
    assert _resolve_jump_selection(True, samples) is None


def test_sidebar_filter_toggle_and_completion_do_not_break_jump_select(ui_env: Path) -> None:
    """Completing a sample flips its '[ ]' label to '[x]' and changes Unanswered options."""
    _ = ui_env
    at = AppTest.from_file(APP_PATH, default_timeout=15)
    at.run()

    # Complete sample 1 (flips "[ ] AUDIT_001" -> "[x] AUDIT_001")
    at.radio(key="halluc_AUDIT_001").set_value(0).run()
    at.radio(key="consist_AUDIT_001").set_value(1).run()
    assert not at.exception

    # Switch filter to Unanswered (removes AUDIT_001 from selectbox options)
    at.radio(key="nav_filter_mode").set_value("Unanswered").run()
    assert not at.exception
    assert at.selectbox(key="sample_jump_select").options == ["[ ] AUDIT_002 (2/2)"]

    # Jump to AUDIT_002 via selectbox, then toggle back to All and jump to AUDIT_001
    at.selectbox(key="sample_jump_select").set_value(1).run()
    assert not at.exception
    assert at.radio(key="halluc_AUDIT_002").value is None
    at.radio(key="nav_filter_mode").set_value("All").run()
    assert not at.exception
    at.selectbox(key="sample_jump_select").set_value(0).run()
    assert not at.exception
    assert at.radio(key="halluc_AUDIT_001").value == 0


def test_navigation_and_completion_push_set_value_to_sidebar_selectbox(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify selectbox proto emits set_value=True so the browser ComboBox never desyncs."""
    reports_dir = tmp_path / "reports"
    outputs_dir = tmp_path / "outputs"
    run_id = "run_20261201"
    write_sample_audit_csv(reports_dir / run_id / "human_audit.csv", n_rows=3)

    monkeypatch.setenv("RUN", run_id)
    monkeypatch.setenv("REPORTS_DIR", str(reports_dir))
    monkeypatch.setenv("OUTPUTS_DIR", str(outputs_dir))
    monkeypatch.setenv("DRAFTS_ENABLED", "true")

    at = AppTest.from_file(APP_PATH, default_timeout=15)
    at.run()
    assert not at.exception

    # Complete sample 1: formatted label flips "[ ] AUDIT_001" -> "[x] AUDIT_001"
    at.radio(key="halluc_AUDIT_001").set_value(0).run()
    at.radio(key="consist_AUDIT_001").set_value(1).run()
    assert not at.exception
    sb = at.selectbox(key="sample_jump_select")
    assert sb.proto.set_value is True
    assert sb.proto.raw_value == "[x] AUDIT_001 (1/3)"

    # Click Next -> AUDIT_002 (2/3) with explicit set_value=True
    at.button(key="next_sample_btn").click().run()
    assert not at.exception
    assert at.session_state["current_index"] == 1
    sb = at.selectbox(key="sample_jump_select")
    assert sb.proto.set_value is True
    assert sb.proto.raw_value == "[ ] AUDIT_002 (2/3)"

    # Interacting on Page 2 must keep the user on Page 2 (never bounce to Page 1)
    at.radio(key="halluc_AUDIT_002").set_value(1).run()
    assert not at.exception
    assert at.session_state["current_index"] == 1
    assert at.radio(key="halluc_AUDIT_002").value == 1

    # Click Next again -> AUDIT_003 (3/3)
    at.button(key="next_sample_btn").click().run()
    assert not at.exception
    assert at.session_state["current_index"] == 2
    sb = at.selectbox(key="sample_jump_select")
    assert sb.proto.set_value is True
    assert sb.proto.raw_value == "[ ] AUDIT_003 (3/3)"

    # Click Previous -> AUDIT_002 (2/3)
    at.button(key="prev_sample_btn").click().run()
    assert not at.exception
    assert at.session_state["current_index"] == 1
    sb = at.selectbox(key="sample_jump_select")
    assert sb.proto.set_value is True
    assert sb.proto.raw_value == "[ ] AUDIT_002 (2/3)"

    # Click Next Unanswered -> AUDIT_003 (3/3)
    at.button(key="next_unanswered_btn").click().run()
    assert not at.exception
    assert at.session_state["current_index"] == 2
    sb = at.selectbox(key="sample_jump_select")
    assert sb.proto.set_value is True
    assert sb.proto.raw_value == "[ ] AUDIT_003 (3/3)"

    # Filter=Unanswered on a completed sample clears selectbox with set_value=True
    at.selectbox(key="sample_jump_select").set_value(0).run()
    at.radio(key="nav_filter_mode").set_value("Unanswered").run()
    assert not at.exception
    assert at.session_state["current_index"] == 0
    sb = at.selectbox(key="sample_jump_select")
    assert sb.proto.set_value is True
    assert sb.proto.raw_value == ""
    assert sb.value is None

    # Clicking Next from completed AUDIT_001 under Unanswered filter lands on AUDIT_002
    at.button(key="next_sample_btn").click().run()
    assert not at.exception
    assert at.session_state["current_index"] == 1
    sb = at.selectbox(key="sample_jump_select")
    assert sb.proto.set_value is True
    assert sb.proto.raw_value == "[ ] AUDIT_002 (2/3)"


def test_load_codebook_markdown_reads_file_and_falls_back(tmp_path: Path) -> None:
    loaded = load_codebook_markdown()
    assert "Human Clinical Audit Codebook" in loaded
    assert "Ringkasan Contoh Cepat (Kalibrasi)" in loaded

    custom_path = tmp_path / "custom_codebook.md"
    custom_path.write_text("# Custom Codebook\nScoring rule", encoding="utf-8")
    assert load_codebook_markdown(custom_path) == "# Custom Codebook\nScoring rule"

    missing_path = tmp_path / "does_not_exist.md"
    assert load_codebook_markdown(missing_path) == CLINICAL_RUBRIC_MARKDOWN


def test_app_renders_how_to_score_codebook_tab_and_expander(ui_env: Path) -> None:
    _ = ui_env
    at = AppTest.from_file(APP_PATH, default_timeout=15)
    at.run()
    assert not at.exception

    tab_labels = [tab.label for tab in at.tabs]
    assert "3. How to Score" in tab_labels

    expander_labels = [exp.label for exp in at.expander]
    assert any("How to Score" in label for label in expander_labels)

    rendered_markdown = "\n".join(md.value for md in at.markdown)
    assert "Human Clinical Audit Codebook" in rendered_markdown
    assert "Ringkasan Contoh Cepat (Kalibrasi)" in rendered_markdown
