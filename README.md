# DDI-RAG Human Audit Web Application

Blinded clinical human evaluation web application built with **Streamlit** for auditing Drug-Drug Interaction (DDI) RAG predictions exported by the [`evaluation`](./evaluation) submodule (`evaluation-ddi-rag`).

See [`architecture.md`](./architecture.md) for system design and [`plan.md`](./plan.md) for the engineering roadmap.

## Quickstart

1. **Install dependencies** (requires Python `>=3.11` and [`uv`](https://docs.astral.sh/uv/)):
   ```bash
   uv sync
   ```

2. **Configure environment**:
   ```bash
   cp .env.example .env
   ```
   Ensure `RUN` in `.env` points to a valid evaluation run folder under `evaluation/reports/` containing `human_audit.csv` (e.g., `RUN=run_20261201`).

3. **Launch the Streamlit web application**:
   ```bash
   make app-run
   # or directly:
   uv run streamlit run app.py
   ```

## Configuration (`.env`)

| Variable | Required | Default | Description |
| :--- | :---: | :--- | :--- |
| `RUN` | **Yes** | *(none)* | Run identifier resolving to `${REPORTS_DIR}/${RUN}/human_audit.csv` (must match `^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$`). |
| `REPORTS_DIR` | No | `evaluation/reports` | Base directory containing `<RUN>/human_audit.csv` (automatically falls back to `data/reports` when `evaluation/` submodule is absent, e.g. on Streamlit Community Cloud). |
| `FALLBACK_REPORTS_DIR` | No | `data/reports` | Bundled fallback directory for blinded `<RUN>/human_audit.csv` snapshots. |
| `OUTPUTS_DIR` | No | `./outputs` | Output folder for completed submissions and `.drafts/`. |
| `DRAFTS_ENABLED` | No | `true` | Enables automatic per-reviewer draft persistence across page reloads. |
| `ALLOW_PARTIAL_SUBMIT` | No | `false` | Require 100% of rows to be scored (`0` or `1`) before final submission when `false`. |
| `TIMESTAMP_TZ` | No | `UTC` | IANA timezone for filename timestamps (`YYYYMMDDTHHMMSSZ` for `UTC`, `YYYYMMDDTHHMMSS` otherwise). |
| `SANITIZE_CSV_FORMULAS` | No | `false` | Prefix leading `=`, `+`, `-`, `@` in free-text cells with `'` for spreadsheet safety. |
| `APP_TITLE` | No | `DDI-RAG Human Audit` | Application header title. |

## Output Contract & Downstream Scoring

Completed audits are written atomically to:

```text
./outputs/{timestamp}_{RUN}_{normalized_reviewer_name}.csv
```

Example: `./outputs/20261202T105751Z_run_20261201_dhanar_kusuma.csv`.

Every exported CSV preserves the exact 9 canonical columns expected by `evaluation-ddi-rag` (`audit_id` through `human_notes`), followed by 5 trailing provenance columns (`reviewer_name`, `reviewer_name_normalized`, `reviewer_email`, `run_id`, `submitted_at`).

To score a completed human audit CSV against the Blind LLM Judge (Cohen's $\kappa$ and % agreement):

```bash
cd evaluation
uv run evaluation-ddi-rag score-human-audit \
  --human-csv ../outputs/20261202T105751Z_run_20261201_dhanar_kusuma.csv \
  --key-file reports/run_20261201/human_audit.key.json \
  --judge-dir reports/run_20261201/judge_outputs \
  --out reports/run_20261201/human_audit_agreement_dhanar_kusuma.json
```

## Deploying to Streamlit Community Cloud (`share.streamlit.app`)

Streamlit Community Cloud does not clone Git submodules (`evaluation/`), so the blinded `human_audit.csv` snapshot is bundled in `data/reports/<RUN>/human_audit.csv` (never including `human_audit.key.json`):

1. After exporting a new run in `evaluation/`, sync the blinded CSV into the main repository and commit it:
   ```bash
   make sync-audit-data RUN=run_20261201
   ```
2. In your Streamlit Community Cloud app **Settings → Secrets**, configure at least:
   ```toml
   RUN = "run_20261201"
   ```
3. Note that Streamlit Community Cloud storage (`./outputs/`) is ephemeral across restarts/sleeps, so reviewers should always click **Download Submitted CSV Backup** after submitting.

## Development & Quality Gates

```bash
make lint       # Ruff linter + format check
make typecheck  # Pyright static type analysis
make test       # Pytest unit, scorer-contract, and headless Streamlit AppTest suite
make check      # Run lint + typecheck + test
```
