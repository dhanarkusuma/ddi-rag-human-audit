# Implementation Plan: Knowledge Graph Visualization for Retrieved Context

| Field | Value |
| :--- | :--- |
| **Target Repository** | `dhanarkusuma/ddi-rag-human-audit` |
| **Primary Stack** | Python `>=3.11`, Streamlit (`st.graphviz_chart` native), Pydantic v2 / `dataclasses`, `pytest`, `ruff`, `pyright` |
| **New Runtime Dependencies** | **None (0)** — uses Streamlit's built-in client-side Graphviz DOT renderer (`st.graphviz_chart`) so deployment on `share.streamlit.app` requires no extra pip packages or system binaries |
| **Affected Modules** | `src/ddi_human_audit/graph_parser.py` (new), `src/ddi_human_audit/ui/context_view.py` (new), `src/ddi_human_audit/ui/review_panel.py`, `tests/test_graph_parser.py` (new), `tests/test_streamlit_app.py` |
| **Blinding & Grounding Invariant** | 100% derived verbatim from `sample.retrieved_context`; zero external lookup, zero extra clinical facts, zero references to unblinded key files |
| **Out of Scope** | Force-directed JS libraries (`pyvis`/`streamlit-agraph`), modifying `human_audit.csv` schema, modifying the `evaluation` submodule |

---

## 1. Problem Statement & Dataset Audit

### Problem
When auditing Knowledge-Graph-based RAG samples, `retrieved_context` is currently displayed as a flat raw text block via `st.code(...)` in `src/ddi_human_audit/ui/review_panel.py`. Clinical reviewers have to manually trace opaque node IDs across lines (e.g., `syn_251f... -> 3435 <- ddi_d576... -> 10432 <- 404450 <- 220239`) to verify:
1. How brand names, synonyms, products, and active ingredients resolve to each other.
2. Which ingredient pairs participate in which DDI nodes and at what severity.
3. Whether every drug pair in a polypharmacy query was actually found (`DDI_FOUND`) or absent (`NO_DDI_FOUND_IN_RETRIEVAL`).

### Verified Format Analysis (`run_20261201/human_audit.csv`)
Auditing all 50 samples in `data/reports/run_20261201/human_audit.csv` confirms two clean context formats:
- **Document-chunk contexts (40/50 rows)**: start with `[Document 1 | ID: ...]` — must continue rendering unchanged as raw text.
- **Graph contexts (10/50 rows)**: contain structured sections `Question:`, `Nodes:`, `Edges:`, `Interactions:`, and optionally `Pairwise Retrieval Status:`.

Observed entity/edge vocabulary and edge cases across all 10 graph rows:
- **Node types (6)**: `Brand`, `Product`, `Synonym`, `Ingredient`, `PreciseIngredient`, `DDI`
- **DDI severity labels**: `Major`, `Moderate`, `Minor`, `Unknown`
- **Edge types (5)**: `HAS_PRODUCT`, `HAS_INGREDIENT`, `SYNONYM_OF`, `FORM_OF`, `HAS_PARTICIPANT`
- **Pairwise Retrieval Status values**: `DDI_FOUND`, `NO_DDI_FOUND_IN_RETRIEVAL`
- **Verified edge cases to handle explicitly**:
  1. `Pairwise Retrieval Status:` is **absent** on single-pair queries (e.g., `AUDIT_034`, `AUDIT_040`, `AUDIT_042`) and present on polypharmacy queries.
  2. `Interactions:` can contain a plain-text sentinel (`No interaction found in the knowledge graph.`, e.g., `AUDIT_026`) instead of tuples.
  3. `Categories:` inside `Interactions:` tuples contains **commas and semicolons** (e.g., `AUDIT_043`: `...systemic hormonal preparations, excluding sex hormones and insulins drugs`), so splitting interaction tuples must use `maxsplit=4`.
  4. `Product` labels contain brackets `[...]`, slashes `/`, spaces, and long text (e.g., `5 ML vinorelbine 10 MG/ML Injection [Navelbine]`), so node tuple splitting must use `maxsplit=2` and Graphviz labels must wrap and escape special characters (`\`, `"`).
  5. `Synonym` IDs are long SHA-256 hex strings (`syn_251f5499...`), which should remain unique internal DOT node IDs while displaying concise human-readable labels.

---

## 2. Architecture & Data Flow

```mermaid
flowchart TD
    RAW["sample.retrieved_context (raw str)"] --> PARSER["parse_graph_context(raw)<br/>src/ddi_human_audit/graph_parser.py"]
    PARSER -->|"None (document-chunk or empty)"| PLAIN["Render existing st.code() verbatim"]
    PARSER -->|"ParsedGraphContext"| TABS["st.tabs(['Graph & Summary', 'Raw Context'])"]
    TABS --> TAB1["Tab 1: Graph & Summary"]
    TABS --> TAB2["Tab 2: Raw Context<br/>verbatim st.code()"]
    TAB1 --> DOT["build_graphviz_dot(parsed)<br/>st.graphviz_chart(dot, width='stretch')"]
    TAB1 --> INT["Interactions Table / Empty Notice"]
    TAB1 --> PRS["Pairwise Retrieval Status Table (if present)"]
    TAB1 --> WARN["Unparsed Lines Notice (if any, never silent drop)"]
```

### Separation of Concerns
- **Pure Domain / Parser Layer (`src/ddi_human_audit/graph_parser.py`)**:
  - Zero Streamlit imports; 100% deterministic and unit-testable.
  - Exposes immutable models (`GraphNode`, `GraphEdge`, `GraphInteraction`, `PairwiseStatus`, `ParsedGraphContext`), `parse_graph_context()`, and `build_graphviz_dot()`.
- **Presentation Layer (`src/ddi_human_audit/ui/context_view.py` + `review_panel.py`)**:
  - `render_retrieved_context(raw_context: str)` replaces the raw `st.code` block in `review_panel.py`.
  - Automatically switches between tabbed Graph + Summary view (for graph contexts) and plain verbatim view (for non-graph contexts).

---

## 3. Visual Encoding & Safety Specification

### 3.1 Node Styling (Graphviz DOT)
| Node Type | Shape | Fill Color | Border Color | Label Format |
| :--- | :--- | :--- | :--- | :--- |
| `Ingredient` | `box` (`rounded,filled`) | `#DBEAFE` (soft blue) | `#1D4ED8` | `Ingredient\n<label>` |
| `PreciseIngredient` | `box` (`rounded,filled`) | `#E0E7FF` (indigo tint) | `#4338CA` | `PreciseIngredient\n<label>` |
| `Brand` | `box` (`filled`) | `#F3F4F6` (neutral gray) | `#4B5563` | `Brand\n<label>` |
| `Product` | `note` (`filled`) | `#F9FAFB` (light gray) | `#6B7280` | `Product\n<wrapped label>` |
| `Synonym` | `ellipse` (`filled`) | `#FEF3C7` (soft yellow) | `#B45309` | `Synonym\n<label>` |
| `DDI` (`Major`) | `diamond` (`filled`) | `#FEE2E2` (soft red) | `#B91C1C` | `DDI\nMajor` |
| `DDI` (`Moderate`) | `diamond` (`filled`) | `#FFEDD5` (soft orange) | `#C2410C` | `DDI\nModerate` |
| `DDI` (`Minor`) | `diamond` (`filled`) | `#FEF9C3` (pale yellow) | `#A16207` | `DDI\nMinor` |
| `DDI` (`Unknown` / other) | `diamond` (`filled`) | `#E2E8F0` (slate) | `#475569` | `DDI\n<severity>` |
| Unknown/fallback type | `box` (`filled`) | `#FFFFFF` | `#64748B` | `<node_type>\n<label>` |

### 3.2 Edge & Layout Rules
- **Layout**: `digraph DDIContext { rankdir=LR; graph [splines=true, nodesep=0.35, ranksep=0.55, bgcolor="transparent"]; node [fontname="Helvetica", fontsize=10]; edge [fontname="Helvetica", fontsize=9, color="#64748B"]; }`.
- **Edge styling**:
  - `HAS_PARTICIPANT`: bold/accented stroke matching the connected `DDI` node severity (e.g., red for `Major`, orange for `Moderate`) with label `HAS_PARTICIPANT`.
  - Resolution edges (`SYNONYM_OF`, `HAS_PRODUCT`, `HAS_INGREDIENT`, `FORM_OF`): subtle slate arrow with concise edge label.
- **DOT safety**:
  - Assign safe synthetic DOT identifiers (`n0`, `n1`, ...) mapped from raw `node_id` so arbitrary characters or long hashes in `node_id` can never break DOT syntax.
  - Escape `\` and `"` and wrap labels longer than ~28 chars with `\n` (`textwrap.fill`).
  - If an edge references an endpoint ID not listed in `Nodes:`, auto-emit a placeholder node with that raw ID instead of failing or dropping the edge.

### 3.3 Grounding & Fidelity Guarantees
- **Never hide raw evidence**: `Raw Context` tab always displays the exact unmodified `sample.retrieved_context`.
- **Never silently drop information**: Any non-empty line in a graph section that does not match a known tuple pattern is collected in `ParsedGraphContext.unparsed_lines` and rendered transparently under a subtle warning/code box in the summary view.
- **Blinding firewall intact**: Zero references to any key file; passes `test_blinding_firewall_refuses_key_json_and_codebase_never_references_key_file`.

---

## 4. Phase-by-Phase Implementation Roadmap

### Phase 1: Pure Graph Context Parser
**Target File:** `src/ddi_human_audit/graph_parser.py`

- [x] **T1.1** — Define frozen dataclasses:
  - `GraphNode(node_id: str, node_type: str, label: str)`
  - `GraphEdge(source_id: str, relation: str, target_id: str)`
  - `GraphInteraction(drug_a: str, drug_b: str, severity: str, source: str, categories: str)`
  - `PairwiseStatus(drug_a: str, drug_b: str, status: str)`
  - `ParsedGraphContext(question: str, nodes: tuple[GraphNode, ...], edges: tuple[GraphEdge, ...], interactions: tuple[GraphInteraction, ...], interactions_notice: str | None, pairwise_statuses: tuple[PairwiseStatus, ...], unparsed_lines: tuple[str, ...])`
- [x] **T1.2** — Implement `parse_graph_context(raw_context: str) -> ParsedGraphContext | None`:
  - Detect graph structure strictly (must contain both `Nodes:` and `Edges:` section headers and parse at least one node).
  - Parse `Nodes:` tuples with `split(",", maxsplit=2)`.
  - Parse `Edges:` tuples with `split(",", maxsplit=2)`.
  - Parse `Interactions:` tuples with `split(",", maxsplit=4)` (strip optional `Categories:` prefix cleanly), and capture non-tuple sentinel lines (e.g., `No interaction found in the knowledge graph.`) into `interactions_notice`.
  - Parse optional `Pairwise Retrieval Status:` tuples with `split(",", maxsplit=2)`.
  - Preserve any unexpected non-empty lines in `unparsed_lines` without raising exceptions.

**Acceptance Criteria:**
- Returns `None` for all 40 document-chunk rows in `run_20261201/human_audit.csv` and for empty strings.
- Parses all 10 graph rows in `run_20261201/human_audit.csv` with `len(unparsed_lines) == 0`.

---

### Phase 2: Graphviz DOT Builder
**Target File:** `src/ddi_human_audit/graph_parser.py`

- [x] **T2.1** — Implement `_escape_dot_label(text: str, *, wrap_width: int = 28) -> str` for safe DOT string quoting and readable multiline wrapping.
- [x] **T2.2** — Implement `build_graphviz_dot(parsed: ParsedGraphContext) -> str`:
  - Map every `node_id` to a safe deterministic DOT ID (`n0`, `n1`, ...).
  - Apply node styling table (Section 3.1) including severity-aware coloring for `DDI` nodes.
  - Emit edges with severity-aware styling on `HAS_PARTICIPANT` edges and graceful handling of any dangling endpoint IDs.

**Acceptance Criteria:**
- Output is always valid Graphviz DOT (`digraph DDIContext { ... }`) even with quotes, backslashes, brackets, or unknown node types.
- Deterministic output for identical inputs (suitable for `@st.cache_data` if needed).

---

### Phase 3: Streamlit UI Integration
**Target Files:**
- `src/ddi_human_audit/ui/context_view.py` (new)
- `src/ddi_human_audit/ui/review_panel.py`

- [x] **T3.1** — Implement `render_retrieved_context(raw_context: str) -> None` in `context_view.py`:
  - If empty: render `st.caption("(Empty retrieved context)")`.
  - Call `parse_graph_context(raw_context)`.
  - If `None`: keep existing `with st.container(height=420, border=True): st.code(raw_context, language=None, wrap_lines=True)`.
  - If parsed: render `tab_visual, tab_raw = st.tabs(["Graph & Summary", "Raw Context"])`:
    - **`Graph & Summary`**:
      - Compact node-type/severity color legend (`st.caption(...)`).
      - `st.graphviz_chart(build_graphviz_dot(parsed), width="stretch")` inside a bordered container.
      - **Interactions** section: `st.dataframe(...)` with columns `Drug A`, `Drug B`, `Severity`, `Source`, `Categories` (or `st.info(parsed.interactions_notice)` when no interactions found).
      - **Pairwise Retrieval Status** section (only when `parsed.pairwise_statuses` is non-empty): `st.dataframe(...)` with `Drug A`, `Drug B`, `Status`.
      - If `parsed.unparsed_lines`: render a visible warning + code block so zero evidence is ever hidden.
    - **`Raw Context`**:
      - Exact verbatim `st.code(raw_context, language=None, wrap_lines=True)` inside a scrollable container.
- [x] **T3.2** — Replace lines 98–103 in `src/ddi_human_audit/ui/review_panel.py` with `render_retrieved_context(sample.retrieved_context)`.

**Acceptance Criteria:**
- Graph samples render visual diagram + structured tables by default, with 1-click access to verbatim raw context.
- Document-chunk samples look 100% identical to before.
- No regressions to radio button state, draft autosave, navigation, or CSV submission.

---

### Phase 4: Automated Tests & Quality Gates
**Target Files:**
- `tests/test_graph_parser.py` (new)
- `tests/test_streamlit_app.py`

- [x] **T4.1** — Unit tests in `tests/test_graph_parser.py`:
  - Parse polypharmacy sample with all 5 sections (`AUDIT_001` shape).
  - Parse single-pair sample without `Pairwise Retrieval Status:` (`AUDIT_034` shape).
  - Parse empty-interaction sample (`No interaction found in the knowledge graph.`, `AUDIT_026` shape).
  - Parse interaction with embedded commas & semicolons in `Categories:` (`AUDIT_043` shape).
  - Verify `parse_graph_context()` returns `None` on document-chunk and empty contexts.
  - Verify DOT escaping with quotes, backslashes, brackets, unknown node types, and dangling edge IDs.
  - Regression test across all 50 real rows of `data/reports/run_20261201/human_audit.csv` verifying exact 10 graph rows parse cleanly with zero `unparsed_lines` and valid DOT output.
- [x] **T4.2** — Headless Streamlit `AppTest` verification in `tests/test_streamlit_app.py`:
  - Verify `test_app_smoke_against_real_run_20261201` (where sample 1 is `AUDIT_001`, a graph sample!) renders without exceptions and displays both `Graph & Summary` and `Raw Context` tabs while preserving unset radios (`None`).
- [x] **T4.3** — Run full quality gates: `make check` (`ruff check`, `ruff format --check`, `pyright`, `pytest`).

---

## 5. Verification Plan

1. **Automated**: `make check` — all lint, formatting, static typing (`pyright` 0 errors), and unit + `AppTest` tests pass.
2. **Manual UI Check**: Launch `make app-run` and visually inspect:
   - `AUDIT_001` (polypharmacy, 3 DDIs: 2 Moderate + 1 Major, Synonym + Brand + Product resolution).
   - `AUDIT_026` (no interaction found in KG).
   - `AUDIT_034` (single-pair without `Pairwise Retrieval Status`).
   - `AUDIT_043` (`Unknown` severity + multi-category string with commas/semicolons).
   - `AUDIT_002` (document-chunk context — confirm untouched rendering).
3. **Cloud Compatibility**: Confirm zero changes to `pyproject.toml` / `requirements.txt` so `share.streamlit.app` renders graphs natively with zero extra dependencies.
