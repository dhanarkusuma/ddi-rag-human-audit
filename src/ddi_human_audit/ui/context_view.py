from __future__ import annotations

import streamlit as st

from ddi_human_audit.graph_parser import build_graphviz_dot, parse_graph_context

_LEGEND_CAPTION = (
    "Legend — **Ingredient** (blue) · **PreciseIngredient** (indigo) · "
    "**Brand/Product** (gray) · **Synonym** (amber) · "
    "**DDI** diamond: Major (red) / Moderate (orange) / Minor (yellow) / Unknown (slate)"
)


def render_retrieved_context(raw_context: str) -> None:
    """Render retrieved_context with automatic Graphviz visualization for KG contexts."""
    if not raw_context.strip():
        with st.container(height=420, border=True):
            st.caption("(Empty retrieved context)")
        return

    parsed = parse_graph_context(raw_context)
    if parsed is None:
        with st.container(height=420, border=True):
            st.code(raw_context, language=None, wrap_lines=True)
        return

    tab_visual, tab_raw = st.tabs(["Graph & Summary", "Raw Context"])

    with tab_visual:
        st.caption(_LEGEND_CAPTION)
        with st.container(border=True):
            st.graphviz_chart(build_graphviz_dot(parsed), width="stretch")

        st.markdown("**Interactions**")
        if parsed.interactions:
            interaction_rows = [
                {
                    "Drug A": item.drug_a,
                    "Drug B": item.drug_b,
                    "Severity": item.severity,
                    "Source": item.source,
                    "Categories": item.categories,
                }
                for item in parsed.interactions
            ]
            st.dataframe(interaction_rows, width="stretch", hide_index=True)
        elif parsed.interactions_notice:
            st.info(parsed.interactions_notice)
        else:
            st.caption("(No interactions listed)")

        if parsed.pairwise_statuses:
            st.markdown("**Pairwise Retrieval Status**")
            status_rows = [
                {
                    "Drug A": item.drug_a,
                    "Drug B": item.drug_b,
                    "Status": item.status,
                }
                for item in parsed.pairwise_statuses
            ]
            st.dataframe(status_rows, width="stretch", hide_index=True)

        if parsed.unparsed_lines:
            st.warning(
                f"{len(parsed.unparsed_lines)} additional context line(s) did not match standard "
                "graph tuple syntax and are shown verbatim below:"
            )
            st.code("\n".join(parsed.unparsed_lines), language=None, wrap_lines=True)

    with tab_raw:
        with st.container(height=420, border=True):
            st.code(raw_context, language=None, wrap_lines=True)
