# Implementation Plan: DDI-RAG Blinded Human Audit Streamlit Web Application

| Field | Value |
| :--- | :--- |
| **Architecture Reference** | [`architecture.md`](./architecture.md) |
| **Target Repository** | `dhanarkusuma/ddi-rag-human-audit` (`v0.1.0`) |
| **Primary Stack** | Python `>=3.11`, `uv`, Streamlit, Pydantic v2, `pydantic-settings`, `pytest`, `ruff`, `pyright` |
| **Input Source** | `evaluation/reports/${RUN}/human_audit.csv` (configured via `.env`, e.g., `RUN=run_20261201`) |
| **Output Artifact** | `./outputs/${timestamp}_${RUN}_${normalized_reviewer_name}.csv` |
| **Out of Scope** | Modifying the `evaluation` git submodule, authentication/SSO login, database backend (SQLite/Postgres), multi-annotator consensus dashboard (can be added in `v0.2.0`) |

---

## 1. Execution Dependency Graph

```mermaid
flowchart TD
    P0["Phase 0: Project Scaffolding & Env Config<br/>pyproject.toml, .env.example, .gitignore, Makefile"] --> P1["Phase 1: Config, Domain Models & Rubric<br/>config.py, models.py, rubric.py"]
    P1 --> P2["Phase 2: Reviewer Normalizer & Validation<br/>normalizer.py"]
    P1 --> P3["Phase 3: CSV Loader, DraftStore & Atomic Writer<br/>repository.py"]
    P2 & P3 --> P4["Phase 4: Application Service Layer<br/>service.py"]
    P4 --> P5["Phase 5: Streamlit UI Workbench<br/>app.py, ui/state.py, ui/sidebar.py, ui/review_panel.py, ui/submit_panel.py"]
    P5 --> P6["Phase 6: Automated Test Suite & Scorer Contract Tests<br/>tests/test_*.py + Streamlit AppTest"]
    P6 --> P7["Phase 7: Quality Gates, Smoke Run & Documentation<br/>ruff + pyright + pytest + manual run_20261201 E2E verification"]
```

---

## 2. Phase-by-Phase Engineering Roadmap

### Phase 0: Project Scaffolding & Environment Setup
**Target Files:**
- `pyproject.toml`
- `.env.example`
- `.env` (local only, gitignored)
- `.gitignore`
- `Makefile`
- `outputs/.gitkeep`
- `src/ddi_human_audit/__init__.py`

**Implementation Tasks:**
- [x] **T0.1** — Initialize `pyproject.toml` using `uv` (`requires-python = ">=3.11"`, `uv_build` or `hatchling` backend) with runtime dependencies:
  - `streamlit>=1.40.0`
  - `pydantic[email]>=2.10.0`
  - `pydantic-settings>=2.7.0`
  And `[dependency-groups]` `dev` dependencies:
  - `pytest>=9.0.0`
  - `ruff>=0.11.0`
  - `pyright>=1.1.400`
- [x] **T0.2** — Configure `[tool.ruff]` and `[tool.pyright]` in `pyproject.toml` (excluding `evaluation/` submodule from root lint/typecheck runs so submodule files remain untouched).
- [x] **T0.3** — Create `.env.example` documenting `RUN=run_20261201`, `REPORTS_DIR=evaluation/reports`, `OUTPUTS_DIR=./outputs`, `DRAFTS_ENABLED=true`, `ALLOW_PARTIAL_SUBMIT=false`, `TIMESTAMP_TZ=UTC`, `SANITIZE_CSV_FORMULAS=false`, and `APP_TITLE="DDI-RAG Human Audit"`.
- [x] **T0.4** — Update `.gitignore` to exclude runtime submissions and drafts (`outputs/*.csv`, `outputs/.drafts/`, while keeping `outputs/.gitkeep`).
- [x] **T0.5** — Update root `Makefile` with clean developer targets: `app-run`, `lint`, `typecheck`, `test`, `check` (preserving existing submodule targets).

**Acceptance Criteria:**
- `uv sync` resolves and locks cleanly without touching `evaluation/`.
- `.env` is ignored by git; `outputs/.gitkeep` exists while `outputs/*.csv` and `outputs/.drafts/` are ignored.

---

### Phase 1: Configuration, Domain Models & Clinical Rubric
**Target Files:**
- `src/ddi_human_audit/config.py`
- `src/ddi_human_audit/models.py`
- `src/ddi_human_audit/rubric.py`

**Implementation Tasks:**
- [x] **T1.1** — Implement `AppSettings(BaseSettings)` in `config.py` using `SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")`:
  - `run: str = Field(..., alias="RUN")` validated against `^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$`.
  - `reports_dir: Path = Field(default=Path("evaluation/reports"), alias="REPORTS_DIR")`
  - `outputs_dir: Path = Field(default=Path("./outputs"), alias="OUTPUTS_DIR")`
  - `drafts_enabled: bool = Field(default=True, alias="DRAFTS_ENABLED")`
  - `allow_partial_submit: bool = Field(default=False, alias="ALLOW_PARTIAL_SUBMIT")`
  - `timestamp_tz: str = Field(default="UTC", alias="TIMESTAMP_TZ")` validated via `zoneinfo.ZoneInfo`.
  - `sanitize_csv_formulas: bool = Field(default=False, alias="SANITIZE_CSV_FORMULAS")`
  - `app_title: str = Field(default="DDI-RAG Human Audit", alias="APP_TITLE")`
  - Computed properties `source_csv_path` (with `.resolve().is_relative_to(...)` path confinement guard) and `drafts_dir`.
- [x] **T1.2** — Define frozen/typed Pydantic v2 models in `models.py`:
  - `AuditSample` (frozen): `audit_id`, `user_query`, `retrieved_context`, `llm_answer`, `has_interaction_predicted: Literal[0, 1]`, `interactions_predicted: str`.
  - `AuditAnnotation`: `audit_id: str`, `human_extrinsic_hallucination: Literal[0, 1] | None = None`, `human_json_consistency: Literal[0, 1] | None = None`, `human_notes: str = ""` with helper property `is_complete: bool`.
  - `ReviewerInfo`: `name: str`, `normalized_name: str`, `email: str` (trimmed & lowercased).
  - `SubmissionReceipt`: `output_path: Path`, `filename: str`, `run_id: str`, `reviewer: ReviewerInfo`, `submitted_at: datetime`, `total_samples: int`, `annotated_count: int`, `hallucination_count: int`, `inconsistent_count: int`.
- [x] **T1.3** — Define canonical rubric text & option labels in `rubric.py` mirrored verbatim from `evaluation/src/evaluation_ddi_rag/runners/prompts.py` (`JUDGE_SYSTEM_PROMPT`) so human evaluators apply the exact same decision boundaries as the Blind LLM Judge:
  - `extrinsic_hallucination`: `0` (PASS / Grounded) vs. `1` (FAIL / Hallucinated)
  - `json_consistency`: `1` (PASS / Consistent) vs. `0` (FAIL / Contradictory)

**Acceptance Criteria:**
- Invalid `RUN` values (e.g., `../secret`, `run/2026`, empty string) raise `ValidationError` at startup.
- Invalid `TIMESTAMP_TZ` raises `ValidationError`.
- `AuditSample` instances are immutable (`frozen=True`).

---

### Phase 2: Reviewer Name Normalization & Email Validation
**Target Files:**
- `src/ddi_human_audit/normalizer.py`

**Implementation Tasks:**
- [x] **T2.1** — Implement `normalize_reviewer_name(raw_name: str, max_length: int = 64) -> str`:
  1. NFKD Unicode decomposition + ASCII encoding (`errors="ignore"`).
  2. Lowercase and `.strip()`.
  3. Replace any contiguous non-alphanumeric sequence (`[^a-z0-9]+`) with `"_"`.
  4. Strip leading/trailing `"_"`.
  5. Truncate to `max_length` and re-strip trailing `"_"`.
  6. Raise `ValueError` if empty after normalization.
  7. If the result matches a Windows reserved device name (`con`, `prn`, `aux`, `nul`, `com1`–`com9`, `lpt1`–`lpt9`), prefix with `"reviewer_"` for cross-platform safety.
- [x] **T2.2** — Implement `validate_reviewer_email(raw_email: str) -> str` using `email_validator.validate_email(..., check_deliverability=False)` (or Pydantic `TypeAdapter(EmailStr)`), returning normalized lowercase trimmed email.
- [x] **T2.3** — Implement `build_reviewer_info(raw_name: str, raw_email: str) -> ReviewerInfo` combining trimmed display name, `normalize_reviewer_name`, and `validate_reviewer_email`.
- [x] **T2.4** — Implement `build_output_filename(run_id: str, normalized_name: str, timestamp: datetime, tz_name: str = "UTC") -> str` returning `{YYYYMMDDTHHMMSSZ}_{run_id}_{normalized_name}.csv` (for UTC) or `{YYYYMMDDTHHMMSS}_{run_id}_{normalized_name}.csv` (for named IANA tz).
- [x] **T2.5** — Implement optional `sanitize_csv_cell(value: str) -> str` for CSV formula injection protection (`=`, `+`, `-`, `@` prefix handling when `sanitize_csv_formulas=True`).

**Acceptance Criteria:**
- Normalization is deterministic, idempotent (`normalize(normalize(x)) == normalize(x)`), and strictly outputs `[a-z0-9_]+`.
- Accented Unicode names (`"José García"`) normalize cleanly (`"jose_garcia"`).
- Path traversal payloads (`"../../etc/passwd"`) never produce `/`, `\`, or `..`.
- Pure punctuation/whitespace/emoji names raise clear validation errors.

---

### Phase 3: Persistence Layer (`CsvAuditLoader`, `DraftStore`, `AtomicCsvWriter`)
**Target Files:**
- `src/ddi_human_audit/repository.py`

**Implementation Tasks:**
- [x] **T3.1** — Implement `CsvAuditLoader.load(csv_path: Path) -> tuple[AuditSample, ...]`:
  - Verify file exists and is readable UTF-8.
  - Validate exact presence of all 9 canonical columns (`audit_id`, `user_query`, `retrieved_context`, `llm_answer`, `has_interaction_predicted`, `interactions_predicted`, `human_extrinsic_hallucination`, `human_json_consistency`, `human_notes`).
  - Reject empty CSVs or duplicate `audit_id`s.
  - Never open or reference `human_audit.key.json`.
- [x] **T3.2** — Implement `DraftStore`:
  - `draft_path(run_id: str, normalized_name: str, email: str) -> Path`: `{drafts_dir}/{run_id}__{normalized_name}__{sha256(email)[:8]}.draft.json`.
  - `save(run_id, reviewer, annotations, current_index) -> Path`: write JSON to temp file in `drafts_dir`, `flush` + `os.fsync`, `os.replace` atomically.
  - `load(run_id, reviewer) -> DraftPayload | None`: gracefully handle missing or corrupted drafts (log warning and return `None` instead of crashing).
  - `delete(run_id, reviewer) -> None`: remove active draft after final submission.
- [x] **T3.3** — Implement `AtomicCsvWriter`:
  - Enforce canonical column order first (9 original columns), followed by 5 provenance columns (`reviewer_name`, `reviewer_name_normalized`, `reviewer_email`, `run_id`, `submitted_at`).
  - Verify target path confinement via `.resolve().is_relative_to(outputs_dir.resolve())`.
  - Write UTF-8 RFC-4180 CSV (`newline=""`) to a temporary file inside `outputs_dir`, `flush()`, `os.fsync()`.
  - Publish atomically without silent overwrites: attempt exclusive link (`os.link(tmp, target)`); if `FileExistsError`, retry with `_2`, `_3`, ... suffix before unlinking the temp file (with clean `try/finally` temp cleanup on failure).

**Acceptance Criteria:**
- Simulated concurrent writes in the same second for the same reviewer produce distinct files (`..._dhanar_kusuma.csv`, `..._dhanar_kusuma_2.csv`) with zero data corruption and zero leftover `.tmp_*` files.
- Multiline `retrieved_context` and `human_notes` round-trip losslessly through `csv.DictReader`.

---

### Phase 4: Application Service Layer (`AuditSubmissionService`)
**Target Files:**
- `src/ddi_human_audit/service.py`

**Implementation Tasks:**
- [x] **T4.1** — Implement `AuditSubmissionService(settings, loader, writer, draft_store)`:
  - `load_samples() -> tuple[AuditSample, ...]`.
  - `validate_annotations(samples, annotations) -> list[str]`: returns missing/invalid `audit_id`s; enforces strict `0 | 1` when `allow_partial_submit=False`.
  - `compute_progress(samples, annotations) -> ProgressSummary` (`total`, `completed`, `remaining`, `pct`, `missing_ids`).
  - `submit(reviewer, samples, annotations, now=None) -> SubmissionReceipt`:
    1. Re-validate `ReviewerInfo` and annotation completeness.
    2. Assemble output rows preserving exact input sample order and verbatim input columns 1–6.
    3. Write output CSV via `AtomicCsvWriter`.
    4. Delete active draft (if drafts enabled).
    5. Log structured audit event (`run_id`, `normalized_name`, `filename`, `n_annotated`, excluding raw email).
    6. Return `SubmissionReceipt` + raw CSV bytes (for instant UI download receipt).

**Acceptance Criteria:**
- Submitting with any missing score fails with a descriptive error listing missing `audit_id`s when `ALLOW_PARTIAL_SUBMIT=false`.
- Submitting with `ALLOW_PARTIAL_SUBMIT=true` succeeds and leaves skipped scores as `""`.

---

### Phase 5: Streamlit Presentation Layer (`app.py` & `ui/`)
**Target Files:**
- `app.py`
- `src/ddi_human_audit/ui/__init__.py`
- `src/ddi_human_audit/ui/state.py`
- `src/ddi_human_audit/ui/sidebar.py`
- `src/ddi_human_audit/ui/review_panel.py`
- `src/ddi_human_audit/ui/submit_panel.py`

**Implementation Tasks:**
- [x] **T5.1** — `ui/state.py`: Typed `st.session_state` helpers (`init_state`, `get_annotation`, `update_annotation`, `restore_draft`, `reset_session`) ensuring zero key collisions and clean autosave hooks.
- [x] **T5.2** — `ui/sidebar.py`:
  - Display active `RUN` badge (e.g., `run_20261201`) and live progress bar (`Completed X / 50`).
  - Reviewer identity form (`Full Name`, `Email`) with inline validation errors, normalized slug preview, and automatic draft resume notification when matching draft exists.
  - Item navigator dropdown (`AUDIT_001`..`AUDIT_050` with `[x]` / `[ ]` status indicators) and filter toggle (`All` / `Unanswered`).
  - Collapsible **Clinical Audit Rubric** reference always one click away.
- [x] **T5.3** — `ui/review_panel.py`:
  - Render focused single-sample view:
    - Header with `audit_id` and completion badge (`Completed` / `Pending`).
    - Read-only `user_query` card.
    - Read-only `retrieved_context` inside `st.container(height=360)` monospace/text block.
    - Read-only `llm_answer` + structured prediction summary (`has_interaction_predicted` Yes/No + parsed bullet list of `interactions_predicted`).
  - Annotation controls with **no pre-selected defaults (`index=None`)**:
    - `human_extrinsic_hallucination`: `0 — Grounded (PASS)` / `1 — Hallucinated (FAIL)`
    - `human_json_consistency`: `1 — Consistent (PASS)` / `0 — Contradictory (FAIL)`
    - `human_notes`: optional multiline text area.
  - Navigation footer: `Previous`, `Next`, and `Next Unanswered` buttons, triggering immediate draft autosave.
- [x] **T5.4** — `ui/submit_panel.py`:
  - Full 50-row summary table (`audit_id`, `Extrinsic Hallucination`, `JSON Consistency`, `Notes Preview`, `Status`) with quick jump to incomplete items.
  - Pre-submit checklist verifying valid reviewer identity + 100% completion (or partial warning if enabled).
  - Final **"Submit Human Audit"** button guarded against double submission.
  - Post-submission receipt view: output path (`./outputs/...csv`), summary counts, `st.download_button` for local CSV backup, and **"Start New Session"** reset button.
- [x] **T5.5** — `app.py`: Thin entrypoint with `st.set_page_config(layout="wide")`, `@st.cache_data` wrapper around `CsvAuditLoader.load`, graceful startup error display if `.env` or `human_audit.csv` is invalid/missing, and two main tabs (`Audit Workbench` and `Review & Submit`).

**Acceptance Criteria:**
- Unanswered radio controls initialize strictly as unset (`None`), never defaulting to `0` or `1`.
- Page refresh after entering reviewer identity restores saved draft progress seamlessly.
- Zero references to `human_audit.key.json` exist anywhere in `src/` or `app.py`.

---

### Phase 6: Comprehensive Testing & Scorer Compatibility Verification
**Target Files:**
- `tests/conftest.py`
- `tests/test_config.py`
- `tests/test_normalizer.py`
- `tests/test_repository.py`
- `tests/test_service.py`
- `tests/test_scorer_compat.py`
- `tests/test_streamlit_app.py`

**Implementation Tasks:**
- [x] **T6.1** — `test_config.py`: Test `.env` loading, `RUN` regex rejection (path traversal, spaces, empty), timezone validation, missing CSV detection.
- [x] **T6.2** — `test_normalizer.py`: Parameterized tests for ASCII folding, punctuation/whitespace collapsing, max-length truncation, reserved Windows names, empty/emoji rejection, email validation, filename formatting, CSV formula sanitization.
- [x] **T6.3** — `test_repository.py`: Test loading actual `evaluation/reports/run_20261201/human_audit.csv` (50 rows), rejecting missing columns / duplicate `audit_id`s, atomic draft save/load/corrupt-fallback/delete, atomic CSV write + same-second filename collision suffixing (`_2`), lossless multiline round-trip.
- [x] **T6.4** — `test_service.py`: Test completeness enforcement, partial submit toggle, full submission receipt counts, draft cleanup post-submit.
- [x] **T6.5** — `test_scorer_compat.py`: **Critical Contract Test** — generate a submitted CSV via `AuditSubmissionService` using the real `run_20261201/human_audit.csv` schema, then validate it with `evaluation/src/evaluation_ddi_rag/evaluators/human_audit.py`'s `compute_human_audit_agreement()` (using mock `JudgeOutput` + real `human_audit.key.json`) to guarantee `n_annotated == 50` and exact Cohen's $\kappa$ computation!
- [x] **T6.6** — `test_streamlit_app.py`: Use `streamlit.testing.v1.AppTest` to test the UI headlessly:
  - App boots cleanly with configured `RUN`.
  - Reviewer enters name + email, annotates samples, navigates next/previous.
  - Incomplete submit is blocked with clear feedback.
  - Complete submit writes `./outputs/{timestamp}_{RUN}_{normalized_name}.csv` and locks submission state.

---

### Phase 7: Quality Gates & End-to-End Smoke Verification
**Implementation Tasks:**
- [x] **T7.1** — Run static analysis & tests:
  ```bash
  uv run ruff check src tests app.py
  uv run ruff format --check src tests app.py
  uv run pyright
  uv run pytest -v
  ```
- [x] **T7.2** — Manual end-to-end smoke check with `RUN=run_20261201` in `.env`:
  - Launch `make app-run`, verify 50 samples load from `evaluation/reports/run_20261201/human_audit.csv`, confirm blinding (no `system_name`/`error_bucket` shown), verify draft autosave & reload, submit a test audit, verify `./outputs/{timestamp}_run_20261201_{normalized_name}.csv`, and clean up test output before finalizing.
- [x] **T7.3** — Update `README.md` with quickstart instructions, `.env` reference, and scoring workflow handoff to `evaluation`.

---

## 3. Definition of Done

- [x] All unit, contract (`test_scorer_compat.py`), and headless Streamlit `AppTest` tests pass with zero warnings/errors.
- [x] `ruff check`, `ruff format --check`, and `pyright` pass cleanly.
- [x] Submitted CSVs match `./outputs/{timestamp}_{RUN}_{normalized_name}.csv` and are directly scorable by `evaluation`'s `compute_human_audit_agreement()`.
- [x] Blinding invariant verified: `human_audit.key.json` is never read or exposed by the web app.
- [x] Multi-reviewer concurrent submissions never overwrite each other and drafts survive browser refresh.
