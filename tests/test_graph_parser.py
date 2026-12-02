from __future__ import annotations

import csv
from pathlib import Path

from ddi_human_audit.graph_parser import (
    GraphEdge,
    GraphNode,
    ParsedGraphContext,
    build_graphviz_dot,
    parse_graph_context,
)

REPO_ROOT = Path(__file__).resolve().parent.parent

POLYPHARMACY_SAMPLE = "\n".join(
    [
        "Question:",
        "Assess pairwise drug interaction risks among diiodohydroxyquinoline, Thalomid, "
        "and Navelbine in a polypharmacy regimen.",
        "",
        "Nodes:",
        "(syn_251f54996fcee1e748661959784fff13a1bc85260b2362fa2acdb7e91c59faf2, "
        "Synonym, diiodohydroxyquinoline)",
        "(220239, Brand, Thalomid)",
        "(53557, Brand, Navelbine)",
        "(3435, Ingredient, iodoquinol)",
        "(ddi_d5763367efdd7f59, DDI, Moderate)",
        "(10432, Ingredient, thalidomide)",
        "(404450, Product, thalidomide 200 MG Oral Capsule [Thalomid])",
        "(ddi_e9539e4118181eb1, DDI, Moderate)",
        "(39541, Ingredient, vinorelbine)",
        "(1729423, Product, 5 ML vinorelbine 10 MG/ML Injection [Navelbine])",
        "(ddi_e58958942a3e06a2, DDI, Major)",
        "",
        "Edges:",
        "(syn_251f54996fcee1e748661959784fff13a1bc85260b2362fa2acdb7e91c59faf2, SYNONYM_OF, 3435)",
        "(ddi_d5763367efdd7f59, HAS_PARTICIPANT, 3435)",
        "(ddi_d5763367efdd7f59, HAS_PARTICIPANT, 10432)",
        "(404450, HAS_INGREDIENT, 10432)",
        "(220239, HAS_PRODUCT, 404450)",
        "(ddi_e9539e4118181eb1, HAS_PARTICIPANT, 3435)",
        "(ddi_e9539e4118181eb1, HAS_PARTICIPANT, 39541)",
        "(1729423, HAS_INGREDIENT, 39541)",
        "(53557, HAS_PRODUCT, 1729423)",
        "(ddi_e58958942a3e06a2, HAS_PARTICIPANT, 10432)",
        "(ddi_e58958942a3e06a2, HAS_PARTICIPANT, 39541)",
        "",
        "Interactions:",
        "(iodoquinol, thalidomide, Moderate, DDInter 2.0, "
        "Categories: Interaction involving antineoplastic and immunomodulating agents drugs)",
        "(iodoquinol, vinorelbine, Moderate, DDInter 2.0, "
        "Categories: Interaction involving antineoplastic and immunomodulating agents drugs)",
        "(thalidomide, vinorelbine, Major, DDInter 2.0, "
        "Categories: Interaction involving antineoplastic and immunomodulating agents drugs)",
        "",
        "Pairwise Retrieval Status:",
        "(iodoquinol, thalidomide, DDI_FOUND)",
        "(iodoquinol, vinorelbine, DDI_FOUND)",
        "(thalidomide, vinorelbine, DDI_FOUND)",
    ]
)


def test_parse_polypharmacy_graph_context() -> None:
    parsed = parse_graph_context(POLYPHARMACY_SAMPLE)
    assert parsed is not None
    assert "diiodohydroxyquinoline" in parsed.question
    assert len(parsed.nodes) == 11
    assert len(parsed.edges) == 11
    assert len(parsed.interactions) == 3
    assert parsed.interactions_notice is None
    assert len(parsed.pairwise_statuses) == 3
    assert parsed.unparsed_lines == ()

    assert parsed.nodes[0].node_type == "Synonym"
    assert parsed.nodes[0].label == "diiodohydroxyquinoline"
    assert parsed.interactions[2].drug_a == "thalidomide"
    assert parsed.interactions[2].drug_b == "vinorelbine"
    assert parsed.interactions[2].severity == "Major"
    assert parsed.interactions[2].source == "DDInter 2.0"
    assert parsed.interactions[2].categories.startswith("Interaction involving")
    assert parsed.pairwise_statuses[0].status == "DDI_FOUND"


def test_parse_single_pair_without_pairwise_status_section() -> None:
    raw = "\n".join(
        [
            "Question:",
            "Is there an interaction between capecitabine and thalidomide?",
            "",
            "Nodes:",
            "(1998, Ingredient, capecitabine)",
            "(10432, Ingredient, thalidomide)",
            "(ddi_1, DDI, Major)",
            "",
            "Edges:",
            "(ddi_1, HAS_PARTICIPANT, 1998)",
            "(ddi_1, HAS_PARTICIPANT, 10432)",
            "",
            "Interactions:",
            "(capecitabine, thalidomide, Major, DDInter 2.0, "
            "Categories: Interaction involving antineoplastic drugs)",
        ]
    )
    parsed = parse_graph_context(raw)
    assert parsed is not None
    assert len(parsed.nodes) == 3
    assert len(parsed.edges) == 2
    assert len(parsed.interactions) == 1
    assert parsed.pairwise_statuses == ()
    assert parsed.unparsed_lines == ()


def test_parse_empty_interactions_notice_and_commas_in_categories() -> None:
    raw_no_ddi = "\n".join(
        [
            "Question:",
            "Check polypharmacy.",
            "",
            "Nodes:",
            "(1, Ingredient, azilsartan medoxomil)",
            "(2, Ingredient, nitric oxide)",
            "",
            "Edges:",
            "(3, HAS_INGREDIENT, 1)",
            "",
            "Interactions:",
            "No interaction found in the knowledge graph.",
            "",
            "Pairwise Retrieval Status:",
            "(azilsartan medoxomil, nitric oxide, NO_DDI_FOUND_IN_RETRIEVAL)",
        ]
    )
    parsed_no_ddi = parse_graph_context(raw_no_ddi)
    assert parsed_no_ddi is not None
    assert parsed_no_ddi.interactions == ()
    assert parsed_no_ddi.interactions_notice == "No interaction found in the knowledge graph."
    assert parsed_no_ddi.pairwise_statuses[0].status == "NO_DDI_FOUND_IN_RETRIEVAL"
    assert parsed_no_ddi.unparsed_lines == ()

    raw_commas = "\n".join(
        [
            "Nodes:",
            "(1, Ingredient, chlordiazepoxide)",
            "(2, Ingredient, dexamethasone)",
            "(ddi_u, DDI, Unknown)",
            "",
            "Edges:",
            "(ddi_u, HAS_PARTICIPANT, 1)",
            "(ddi_u, HAS_PARTICIPANT, 2)",
            "",
            "Interactions:",
            "(chlordiazepoxide, dexamethasone, Unknown, DDInter 2.0, "
            "Categories: Interaction involving alimentary tract; "
            "systemic hormonal preparations, excluding sex hormones and insulins drugs)",
        ]
    )
    parsed_commas = parse_graph_context(raw_commas)
    assert parsed_commas is not None
    assert len(parsed_commas.interactions) == 1
    assert parsed_commas.interactions[0].severity == "Unknown"
    assert "excluding sex hormones and insulins drugs" in parsed_commas.interactions[0].categories
    assert parsed_commas.unparsed_lines == ()


def test_parse_returns_none_for_non_graph_and_empty_contexts() -> None:
    assert parse_graph_context("") is None
    assert parse_graph_context("   \n\t ") is None
    assert (
        parse_graph_context(
            "[Document 1 | ID: doc_123 | Level: D0 | Type: DDI]\n"
            "Warfarin and aspirin increase bleeding risk."
        )
        is None
    )
    assert parse_graph_context("Nodes:\nEdges:\n") is None


def test_build_graphviz_dot_escaping_styles_and_dangling_edges() -> None:
    parsed = ParsedGraphContext(
        question="Test",
        nodes=(
            GraphNode("n_a", "Product", 'Drug "Alpha" \\ 10 MG/ML [Brand]'),
            GraphNode("n_b", "DDI", "Major"),
            GraphNode("n_c", "CustomType", "Unseen Node Type"),
        ),
        edges=(
            GraphEdge("n_b", "HAS_PARTICIPANT", "n_a"),
            GraphEdge("n_c", "CUSTOM_REL", "dangling_id_99"),
        ),
        interactions=(),
        interactions_notice=None,
        pairwise_statuses=(),
        unparsed_lines=(),
    )
    dot = build_graphviz_dot(parsed)
    assert dot.startswith("digraph DDIContext {")
    assert dot.endswith("}")
    assert r"Drug \"Alpha\" \\ 10 MG/ML" in dot
    assert 'fillcolor="#FEE2E2"' in dot  # Major DDI fill
    assert 'color="#B91C1C"' in dot  # Major DDI border + HAS_PARTICIPANT edge
    assert "dangling_id_99" in dot  # Auto-emitted placeholder node for dangling edge
    assert "n0" in dot and "n3" in dot


def test_all_real_run_20261201_rows_parse_cleanly() -> None:
    csv_path = REPO_ROOT / "data" / "reports" / "run_20261201" / "human_audit.csv"
    with open(csv_path, encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))

    assert len(rows) == 50
    parsed_graph_ids: list[str] = []

    for row in rows:
        parsed = parse_graph_context(row["retrieved_context"])
        if parsed is None:
            continue
        parsed_graph_ids.append(row["audit_id"])
        assert parsed.unparsed_lines == (), (
            f"Unexpected unparsed lines in {row['audit_id']}: {parsed.unparsed_lines}"
        )
        dot = build_graphviz_dot(parsed)
        assert dot.startswith("digraph DDIContext {")
        assert dot.endswith("}")

    assert len(parsed_graph_ids) == 10
    assert "AUDIT_001" in parsed_graph_ids
    assert "AUDIT_026" in parsed_graph_ids
    assert "AUDIT_043" in parsed_graph_ids
