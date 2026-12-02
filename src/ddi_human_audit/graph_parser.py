from __future__ import annotations

import textwrap
from dataclasses import dataclass

_SECTION_HEADERS = frozenset(
    {
        "Question:",
        "Nodes:",
        "Edges:",
        "Interactions:",
        "Pairwise Retrieval Status:",
    }
)

_NODE_STYLES: dict[str, tuple[str, str, str, str]] = {
    # node_type: (shape, style, fillcolor, color)
    "Ingredient": ("box", "rounded,filled", "#DBEAFE", "#1D4ED8"),
    "PreciseIngredient": ("box", "rounded,filled", "#E0E7FF", "#4338CA"),
    "Brand": ("box", "filled", "#F3F4F6", "#4B5563"),
    "Product": ("note", "filled", "#F9FAFB", "#6B7280"),
    "Synonym": ("ellipse", "filled", "#FEF3C7", "#B45309"),
}

_DDI_SEVERITY_STYLES: dict[str, tuple[str, str]] = {
    # severity_lower: (fillcolor, border_and_edge_color)
    "major": ("#FEE2E2", "#B91C1C"),
    "moderate": ("#FFEDD5", "#C2410C"),
    "minor": ("#FEF9C3", "#A16207"),
    "unknown": ("#E2E8F0", "#475569"),
}

_DEFAULT_NODE_STYLE = ("box", "filled", "#FFFFFF", "#64748B")
_DEFAULT_DDI_STYLE = ("#E2E8F0", "#475569")
_DEFAULT_EDGE_COLOR = "#64748B"


@dataclass(frozen=True)
class GraphNode:
    """Single node entry parsed from the Nodes: section of a graph retrieved_context."""

    node_id: str
    node_type: str
    label: str


@dataclass(frozen=True)
class GraphEdge:
    """Single directed edge parsed from the Edges: section of a graph retrieved_context."""

    source_id: str
    relation: str
    target_id: str


@dataclass(frozen=True)
class GraphInteraction:
    """Single DDI interaction entry parsed from the Interactions: section."""

    drug_a: str
    drug_b: str
    severity: str
    source: str
    categories: str


@dataclass(frozen=True)
class PairwiseStatus:
    """Single pair coverage status parsed from Pairwise Retrieval Status:."""

    drug_a: str
    drug_b: str
    status: str


@dataclass(frozen=True)
class ParsedGraphContext:
    """Structured representation of a Knowledge Graph retrieved_context payload."""

    question: str
    nodes: tuple[GraphNode, ...]
    edges: tuple[GraphEdge, ...]
    interactions: tuple[GraphInteraction, ...]
    interactions_notice: str | None
    pairwise_statuses: tuple[PairwiseStatus, ...]
    unparsed_lines: tuple[str, ...]


def _strip_outer_parens(line: str) -> str | None:
    if line.startswith("(") and line.endswith(")"):
        return line[1:-1]
    return None


def parse_graph_context(raw_context: str) -> ParsedGraphContext | None:
    """Parse structured Knowledge Graph retrieved_context text.

    Returns ``None`` if the text does not follow the graph context format
    (for example, empty text or document-chunk RAG context).
    """
    if not raw_context or not raw_context.strip():
        return None

    lines = [line.strip() for line in raw_context.splitlines()]
    seen_sections = {line for line in lines if line in _SECTION_HEADERS}
    if "Nodes:" not in seen_sections or "Edges:" not in seen_sections:
        return None

    question_parts: list[str] = []
    nodes: list[GraphNode] = []
    edges: list[GraphEdge] = []
    interactions: list[GraphInteraction] = []
    interactions_notices: list[str] = []
    pairwise_statuses: list[PairwiseStatus] = []
    unparsed_lines: list[str] = []

    current_section: str | None = None

    for line in lines:
        if not line:
            continue
        if line in _SECTION_HEADERS:
            current_section = line
            continue

        if current_section == "Question:":
            question_parts.append(line)
        elif current_section == "Nodes:":
            inner = _strip_outer_parens(line)
            if inner is None:
                unparsed_lines.append(line)
                continue
            parts = [part.strip() for part in inner.split(",", maxsplit=2)]
            if len(parts) != 3 or not parts[0] or not parts[1]:
                unparsed_lines.append(line)
                continue
            nodes.append(GraphNode(node_id=parts[0], node_type=parts[1], label=parts[2]))
        elif current_section == "Edges:":
            inner = _strip_outer_parens(line)
            if inner is None:
                unparsed_lines.append(line)
                continue
            parts = [part.strip() for part in inner.split(",", maxsplit=2)]
            if len(parts) != 3 or not parts[0] or not parts[1] or not parts[2]:
                unparsed_lines.append(line)
                continue
            edges.append(GraphEdge(source_id=parts[0], relation=parts[1], target_id=parts[2]))
        elif current_section == "Interactions:":
            inner = _strip_outer_parens(line)
            if inner is None:
                if not interactions:
                    interactions_notices.append(line)
                else:
                    unparsed_lines.append(line)
                continue
            parts = [part.strip() for part in inner.split(",", maxsplit=4)]
            if len(parts) < 4:
                unparsed_lines.append(line)
                continue
            raw_categories = parts[4] if len(parts) == 5 else ""
            if raw_categories.lower().startswith("categories:"):
                raw_categories = raw_categories[len("categories:") :].strip()
            interactions.append(
                GraphInteraction(
                    drug_a=parts[0],
                    drug_b=parts[1],
                    severity=parts[2],
                    source=parts[3],
                    categories=raw_categories,
                )
            )
        elif current_section == "Pairwise Retrieval Status:":
            inner = _strip_outer_parens(line)
            if inner is None:
                unparsed_lines.append(line)
                continue
            parts = [part.strip() for part in inner.split(",", maxsplit=2)]
            if len(parts) != 3 or not parts[0] or not parts[1] or not parts[2]:
                unparsed_lines.append(line)
                continue
            pairwise_statuses.append(
                PairwiseStatus(drug_a=parts[0], drug_b=parts[1], status=parts[2])
            )
        else:
            unparsed_lines.append(line)

    if not nodes:
        return None

    notice = " ".join(interactions_notices).strip() if interactions_notices else None

    return ParsedGraphContext(
        question=" ".join(question_parts).strip(),
        nodes=tuple(nodes),
        edges=tuple(edges),
        interactions=tuple(interactions),
        interactions_notice=notice,
        pairwise_statuses=tuple(pairwise_statuses),
        unparsed_lines=tuple(unparsed_lines),
    )


def _escape_dot_str(text: str) -> str:
    """Escape a string for safe inclusion inside a double-quoted DOT attribute."""
    return text.replace("\\", "\\\\").replace('"', '\\"').replace("\r\n", "\n").replace("\n", "\\n")


def _format_node_label(node_type: str, label: str, *, wrap_width: int = 28) -> str:
    """Build a wrapped, DOT-escaped multiline node label."""
    display_text = label.strip() or "(unnamed)"
    wrapped_lines: list[str] = []
    for raw_line in display_text.splitlines():
        filled = textwrap.fill(
            raw_line.strip(),
            width=wrap_width,
            break_long_words=True,
            break_on_hyphens=False,
        )
        wrapped_lines.append(filled)
    body = "\n".join(wrapped_lines)
    return _escape_dot_str(f"{node_type}\n{body}")


def _resolve_node_style(node: GraphNode) -> tuple[str, str, str, str]:
    """Return (shape, style, fillcolor, border_color) for a GraphNode."""
    if node.node_type == "DDI":
        fill, border = _DDI_SEVERITY_STYLES.get(node.label.strip().lower(), _DEFAULT_DDI_STYLE)
        return ("diamond", "filled", fill, border)
    return _NODE_STYLES.get(node.node_type, _DEFAULT_NODE_STYLE)


def _ddi_edge_color(node: GraphNode | None) -> str:
    """Return accent color for HAS_PARTICIPANT edges connected to a DDI node."""
    if node is None or node.node_type != "DDI":
        return _DEFAULT_EDGE_COLOR
    _, border = _DDI_SEVERITY_STYLES.get(node.label.strip().lower(), _DEFAULT_DDI_STYLE)
    return border


def build_graphviz_dot(parsed: ParsedGraphContext) -> str:
    """Generate a safe, styled Graphviz DOT digraph string from ParsedGraphContext."""
    dot_lines: list[str] = [
        "digraph DDIContext {",
        "  rankdir=LR;",
        '  graph [splines=true, nodesep=0.35, ranksep=0.55, bgcolor="transparent"];',
        '  node [fontname="Helvetica", fontsize=10, fontcolor="#111827"];',
        f'  edge [fontname="Helvetica", fontsize=9, color="{_DEFAULT_EDGE_COLOR}", '
        'fontcolor="#374151"];',
    ]

    id_to_dot: dict[str, str] = {}
    id_to_node: dict[str, GraphNode] = {}

    for node in parsed.nodes:
        if node.node_id in id_to_dot:
            continue
        dot_id = f"n{len(id_to_dot)}"
        id_to_dot[node.node_id] = dot_id
        id_to_node[node.node_id] = node

        shape, style, fillcolor, border_color = _resolve_node_style(node)
        escaped_label = _format_node_label(node.node_type, node.label)
        escaped_tooltip = _escape_dot_str(f"{node.node_type}: {node.label} (ID: {node.node_id})")
        penwidth = "1.6" if node.node_type in {"DDI", "Ingredient"} else "1.1"
        dot_lines.append(
            f'  {dot_id} [label="{escaped_label}", shape="{shape}", style="{style}", '
            f'fillcolor="{fillcolor}", color="{border_color}", penwidth={penwidth}, '
            f'tooltip="{escaped_tooltip}"];'
        )

    def _ensure_dot_id(raw_id: str) -> str:
        if raw_id in id_to_dot:
            return id_to_dot[raw_id]
        dot_id = f"n{len(id_to_dot)}"
        id_to_dot[raw_id] = dot_id
        placeholder = GraphNode(node_id=raw_id, node_type="Node", label=raw_id)
        id_to_node[raw_id] = placeholder
        shape, style, fillcolor, border_color = _DEFAULT_NODE_STYLE
        escaped_label = _format_node_label("Node", raw_id)
        dot_lines.append(
            f'  {dot_id} [label="{escaped_label}", shape="{shape}", style="{style}", '
            f'fillcolor="{fillcolor}", color="{border_color}", penwidth=1.0];'
        )
        return dot_id

    for edge in parsed.edges:
        src_dot = _ensure_dot_id(edge.source_id)
        dst_dot = _ensure_dot_id(edge.target_id)
        escaped_rel = _escape_dot_str(edge.relation)

        if edge.relation == "HAS_PARTICIPANT":
            ddi_node = id_to_node.get(edge.source_id)
            if ddi_node is None or ddi_node.node_type != "DDI":
                ddi_node = id_to_node.get(edge.target_id)
            edge_color = _ddi_edge_color(ddi_node)
            dot_lines.append(
                f'  {src_dot} -> {dst_dot} [label="{escaped_rel}", '
                f'color="{edge_color}", fontcolor="{edge_color}", penwidth=1.8];'
            )
        else:
            dot_lines.append(f'  {src_dot} -> {dst_dot} [label="{escaped_rel}"];')

    dot_lines.append("}")
    return "\n".join(dot_lines)
