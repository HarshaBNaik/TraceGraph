"""Hybrid retrieval (RRF), deterministic 1-hop graph expansion, and citation validation."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

try:
    from scripts.common import load_json
    from scripts.extract_entities import extract as extract_entities_from_text
except ModuleNotFoundError:
    from common import load_json
    from extract_entities import extract as extract_entities_from_text

SHARED_ENTITY_NODE_TYPES = {"domain", "url", "file", "sha256", "ip_address"}
EXCLUDED_NODE_IDS = {"case::tracegraph"}
EXCLUDED_RELATIONSHIPS = {"contains_evidence"}
CORRELATION_RELATIONSHIPS = {"correlated_by_domain"}


def reciprocal_rank_fusion(
    rankings: dict[str, list[dict[str, Any]]],
    k: int = 60,
    top_k: int | None = None,
) -> list[dict[str, Any]]:
    """Fuse multiple ranked evidence lists using Reciprocal Rank Fusion.

    RRF(d) = sum(1 / (k + rank_i(d))) where 1-based ranks are computed per ranking.
    Documents missing from one ranking only receive contributions from the rankings
    in which they appear. Ties break deterministically by evidence_id.
    """
    if k < 0:
        raise ValueError("RRF constant k must be non-negative.")

    fused: dict[str, dict[str, Any]] = {}
    for method_name, ranked_items in rankings.items():
        seen_in_method: set[str] = set()
        rank = 0
        for item in ranked_items:
            if not isinstance(item, dict):
                continue
            eid = item.get("evidence_id")
            if not eid or eid in seen_in_method:
                continue
            seen_in_method.add(eid)
            rank += 1
            contribution = 1.0 / (k + rank)

            entry = fused.get(eid)
            if entry is None:
                entry = {
                    "evidence_id": eid,
                    "source_file": item.get("source_file"),
                    "row_number": item.get("row_number"),
                    "record": item.get("record"),
                    "rrf_score": 0.0,
                    "component_ranks": {},
                    "component_scores": {},
                }
                if "verbalized_text" in item:
                    entry["verbalized_text"] = item["verbalized_text"]
                fused[eid] = entry

            entry["rrf_score"] += contribution
            entry["component_ranks"][method_name] = rank
            if "score" in item and item["score"] is not None:
                entry["component_scores"][method_name] = round(float(item["score"]), 6)

    ordered = sorted(
        fused.values(),
        key=lambda row: (-round(float(row["rrf_score"]), 12), str(row["evidence_id"])),
    )
    for row in ordered:
        row["rrf_score"] = round(float(row["rrf_score"]), 6)
        row["score"] = row["rrf_score"]
        row["retrieval_role"] = "retrieved"

    return ordered[:top_k] if top_k is not None else ordered


def _load_graph_structure(out_dir: Path | None) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]], str | None]:
    """Load graph nodes and edges from graph_data.json (or evidence_graph.graphml fallback)."""
    if out_dir is None:
        return {}, [], "No output directory provided; graph expansion skipped."

    graph_json_path = out_dir / "graph_data.json"
    if graph_json_path.exists():
        try:
            data = load_json(graph_json_path, {})
            nodes = {
                str(node["id"]): dict(node)
                for node in data.get("nodes", [])
                if isinstance(node, dict) and node.get("id")
            }
            edges = [
                dict(edge)
                for edge in data.get("edges", [])
                if isinstance(edge, dict) and edge.get("from") and edge.get("to")
            ]
            return nodes, edges, None
        except (json.JSONDecodeError, OSError, TypeError, ValueError) as exc:
            return {}, [], f"Failed to read graph_data.json ({exc}); graph expansion skipped."

    graphml_path = out_dir / "evidence_graph.graphml"
    if graphml_path.exists():
        try:
            import networkx as nx

            nx_graph = nx.read_graphml(graphml_path)
            nodes = {str(nid): {"id": str(nid), **dict(attrs)} for nid, attrs in nx_graph.nodes(data=True)}
            edges = [
                {"from": str(u), "to": str(v), **dict(attrs)}
                for u, v, attrs in nx_graph.edges(data=True)
            ]
            return nodes, edges, None
        except Exception as exc:
            return {}, [], f"Failed to read evidence_graph.graphml ({exc}); graph expansion skipped."

    return {}, [], "Graph artifact (graph_data.json / evidence_graph.graphml) not found; graph expansion skipped."


def _node_evidence_id(node_id: str, nodes: dict[str, dict[str, Any]]) -> str | None:
    node = nodes.get(node_id, {})
    eid = node.get("evidence_id")
    if eid:
        return str(eid)
    if node_id.startswith("event::"):
        return node_id.split("::", 1)[1]
    if node_id.startswith("claim::"):
        return node_id.split("::", 1)[1]
    return None


def _resolve_graph(
    out_dir: Path | None = None,
    graph_data: dict[str, Any] | None = None,
) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]], str | None, bool]:
    """Return (nodes_by_id, edges, warning, graph_available)."""
    if graph_data is not None:
        if not isinstance(graph_data, dict):
            return {}, [], "Invalid graph_data payload; graph provenance could not be checked.", False
        nodes = {
            str(node["id"]): dict(node)
            for node in graph_data.get("nodes", [])
            if isinstance(node, dict) and node.get("id")
        }
        edges = [
            dict(edge)
            for edge in graph_data.get("edges", [])
            if isinstance(edge, dict) and edge.get("from") and edge.get("to")
        ]
        if not nodes and not edges:
            return {}, [], "Knowledge graph is empty.", False
        return nodes, edges, None, True

    nodes, edges, load_warning = _load_graph_structure(out_dir)
    if load_warning:
        return {}, [], load_warning, False
    if not nodes and not edges:
        return {}, [], "Knowledge graph is empty.", False
    return nodes, edges, None, True


def _build_filtered_adjacency(
    edges: list[dict[str, Any]],
) -> tuple[dict[str, list[tuple[str, dict[str, Any]]]], dict[str, list[tuple[str, dict[str, Any]]]]]:
    """Build outgoing and incoming adjacency lists excluding case::tracegraph and contains_evidence."""
    out_adj: dict[str, list[tuple[str, dict[str, Any]]]] = {}
    in_adj: dict[str, list[tuple[str, dict[str, Any]]]] = {}
    for edge in edges:
        src = str(edge.get("from", ""))
        dst = str(edge.get("to", ""))
        rel = str(edge.get("relationship", ""))
        if not src or not dst:
            continue
        if src in EXCLUDED_NODE_IDS or dst in EXCLUDED_NODE_IDS:
            continue
        if rel in EXCLUDED_RELATIONSHIPS:
            continue
        out_adj.setdefault(src, []).append((dst, edge))
        in_adj.setdefault(dst, []).append((src, edge))
    return out_adj, in_adj


def _one_hop_neighbors(
    seed_eid: str,
    nodes: dict[str, dict[str, Any]],
    out_adj: dict[str, list[tuple[str, dict[str, Any]]]],
    in_adj: dict[str, list[tuple[str, dict[str, Any]]]],
    evidence_map: dict[str, dict[str, Any]],
    include_shared_entities: bool = True,
) -> list[tuple[int, str, str]]:
    """Return sorted (priority, target_evidence_id, relationship_label) 1-hop links from seed_eid."""
    candidate_seed_nodes: list[str] = []
    event_node_id = f"event::{seed_eid}"
    claim_node_id = f"claim::{seed_eid}"
    if event_node_id in nodes:
        candidate_seed_nodes.append(event_node_id)
    elif claim_node_id in nodes:
        candidate_seed_nodes.append(claim_node_id)
    else:
        return []

    neighbors: list[tuple[int, str, str]] = []
    for seed_node in candidate_seed_nodes:
        # 1) Direct correlation edges in BOTH directions (priority 0).
        for neighbor_id, edge in out_adj.get(seed_node, []) + in_adj.get(seed_node, []):
            rel = str(edge.get("relationship", ""))
            if rel in CORRELATION_RELATIONSHIPS and neighbor_id.startswith("event::"):
                target_eid = _node_evidence_id(neighbor_id, nodes)
                if target_eid and target_eid != seed_eid and target_eid in evidence_map:
                    domain = edge.get("shared_domain")
                    rel_label = f"correlated_by_domain ({domain})" if domain else "correlated_by_domain"
                    neighbors.append((0, target_eid, rel_label))

        # 2) Shared-entity 1-hop event-to-event links via domain/url/file/sha256/ip_address (priority 1).
        if include_shared_entities:
            for entity_node_id, out_edge in out_adj.get(seed_node, []):
                entity_meta = nodes.get(entity_node_id, {})
                entity_type = str(entity_meta.get("type", ""))
                if entity_type not in SHARED_ENTITY_NODE_TYPES:
                    continue
                out_rel = str(out_edge.get("relationship", ""))
                entity_label = entity_meta.get("label", entity_node_id)
                for linked_node_id, in_edge in in_adj.get(entity_node_id, []):
                    if linked_node_id == seed_node or not linked_node_id.startswith("event::"):
                        continue
                    target_eid = _node_evidence_id(linked_node_id, nodes)
                    if target_eid and target_eid != seed_eid and target_eid in evidence_map:
                        in_rel = str(in_edge.get("relationship", ""))
                        rel_desc = f"shared_{entity_type}:{entity_label} ({out_rel} <-> {in_rel})"
                        neighbors.append((1, target_eid, rel_desc))

    neighbors.sort(key=lambda item: (item[0], item[1], item[2]))
    return neighbors


def expand_with_graph(
    retrieved_items: list[dict[str, Any]],
    evidence_index: list[dict[str, Any]],
    out_dir: Path | None = None,
    graph_data: dict[str, Any] | None = None,
    max_expanded: int = 5,
    include_shared_entities: bool = True,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Deterministically expand retrieved evidence by 1 meaningful hop in the knowledge graph.

    Policy:
    - Original retrieved items keep their exact ranking at the front with retrieval_role='retrieved'.
    - Graph-expanded items are appended afterwards with retrieval_role='expanded',
      expanded_from=<seed evidence_id>, and relationship=<edge/entity path description>.
    - Never traverses case::tracegraph or contains_evidence edges.
    - Traverses correlated_by_domain edges in both directions.
    - Optionally traverses 1 shared-entity hop (event -> entity_node <- event) across
      domain, url, file, sha256, and ip_address nodes.
    - Stops strictly at 1 logical hop and never adds records missing from evidence_index.
    """
    warnings: list[str] = []
    evidence_map = {
        item["evidence_id"]: item
        for item in evidence_index
        if isinstance(item, dict) and item.get("evidence_id")
    }

    normalized_retrieved: list[dict[str, Any]] = []
    retrieved_ids: set[str] = set()
    for item in retrieved_items:
        if not isinstance(item, dict):
            continue
        eid = item.get("evidence_id")
        if not eid or eid in retrieved_ids:
            continue
        retrieved_ids.add(eid)
        entry = dict(item)
        entry["retrieval_role"] = "retrieved"
        entry.pop("expanded_from", None)
        entry.pop("relationship", None)
        normalized_retrieved.append(entry)

    if not normalized_retrieved or max_expanded <= 0:
        return normalized_retrieved, warnings

    nodes, edges, load_warning, graph_available = _resolve_graph(out_dir=out_dir, graph_data=graph_data)
    if not graph_available:
        if load_warning:
            warnings.append(load_warning)
        return normalized_retrieved, warnings

    out_adj, in_adj = _build_filtered_adjacency(edges)
    expanded_items: list[dict[str, Any]] = []
    seen_ids = set(retrieved_ids)

    for seed in normalized_retrieved:
        seed_eid = seed["evidence_id"]
        candidates = _one_hop_neighbors(
            seed_eid,
            nodes,
            out_adj,
            in_adj,
            evidence_map,
            include_shared_entities=include_shared_entities,
        )
        for _, target_eid, rel_desc in candidates:
            if target_eid in seen_ids:
                continue
            seen_ids.add(target_eid)
            base_record = evidence_map[target_eid]
            expanded_items.append({
                "score": 0.0,
                "evidence_id": base_record["evidence_id"],
                "source_file": base_record["source_file"],
                "row_number": base_record["row_number"],
                "record": base_record["record"],
                "retrieval_role": "expanded",
                "expanded_from": seed_eid,
                "relationship": rel_desc,
            })
            if len(expanded_items) >= max_expanded:
                return normalized_retrieved + expanded_items, warnings

    return normalized_retrieved + expanded_items, warnings


def _record_entity_values(record: dict[str, Any]) -> dict[str, set[str]]:
    raw_text = " ".join(str(v) for v in record.values() if v is not None)
    extracted = extract_entities_from_text(raw_text)
    return {k: {v.lower() for v in vals} for k, vals in extracted.items()}


def _relationship_matches_graph(claimed_rel: str, actual_rels: list[str]) -> bool:
    if claimed_rel in actual_rels:
        return True
    if claimed_rel == "correlated_by_domain":
        return any(
            rel == "correlated_by_domain" or rel.startswith("correlated_by_domain (")
            for rel in actual_rels
        )
    return False


def validate_results(
    results: list[dict[str, Any]],
    evidence_index: list[dict[str, Any]],
    question: str = "",
    out_dir: Path | None = None,
    graph_data: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Validate citations, exact record integrity, provenance, graph expansion, and entity consistency."""
    index_map = {
        item["evidence_id"]: item
        for item in evidence_index
        if isinstance(item, dict) and item.get("evidence_id")
    }
    warnings: list[str] = []
    invalid_citations: list[dict[str, Any]] = []
    duplicate_ids: list[str] = []
    seen_ids: set[str] = set()
    retrieved_ids: set[str] = set()
    expanded_items: list[dict[str, Any]] = []

    for item in results:
        if not isinstance(item, dict):
            invalid_citations.append({"reason": "Non-dict result entry"})
            continue
        eid = item.get("evidence_id")
        if not eid or eid not in index_map:
            invalid_citations.append({
                "evidence_id": eid,
                "reason": "Evidence ID does not exist in indexed evidence.",
            })
            continue
        if eid in seen_ids:
            duplicate_ids.append(eid)
        seen_ids.add(eid)

        indexed = index_map[eid]
        if item.get("source_file") != indexed.get("source_file") or item.get("row_number") != indexed.get("row_number"):
            invalid_citations.append({
                "evidence_id": eid,
                "reason": "Source filename or row number does not match indexed provenance.",
                "expected": {"source_file": indexed.get("source_file"), "row_number": indexed.get("row_number")},
                "actual": {"source_file": item.get("source_file"), "row_number": item.get("row_number")},
            })

        actual_record = item.get("record")
        expected_record = indexed.get("record")
        if "record" not in item or actual_record is None or not isinstance(actual_record, dict):
            invalid_citations.append({
                "evidence_id": eid,
                "reason": "Missing or invalid record dictionary in returned evidence.",
            })
        elif actual_record != expected_record:
            invalid_citations.append({
                "evidence_id": eid,
                "reason": "Returned record content does not match original indexed record.",
            })

        role = item.get("retrieval_role", "retrieved")
        if role == "retrieved":
            retrieved_ids.add(eid)
        elif role == "expanded":
            expanded_items.append(item)
        else:
            invalid_citations.append({
                "evidence_id": eid,
                "reason": f"Invalid retrieval_role '{role}'.",
            })

    nodes, edges, graph_warning, graph_available = _resolve_graph(out_dir=out_dir, graph_data=graph_data)
    out_adj: dict[str, list[tuple[str, dict[str, Any]]]] = {}
    in_adj: dict[str, list[tuple[str, dict[str, Any]]]] = {}
    if graph_available:
        out_adj, in_adj = _build_filtered_adjacency(edges)

    graph_provenance_checked = False
    if expanded_items:
        if graph_available:
            graph_provenance_checked = True
        else:
            warnings.append(
                "Graph provenance of expanded results could not be independently checked"
                + (f": {graph_warning}" if graph_warning else ".")
            )

    for exp in expanded_items:
        eid = exp.get("evidence_id")
        origin = exp.get("expanded_from")
        rel = exp.get("relationship")
        origin_valid = bool(origin and origin in index_map and origin in retrieved_ids and origin != eid)
        if not origin_valid:
            invalid_citations.append({
                "evidence_id": eid,
                "reason": f"Expanded evidence has invalid or non-retrieved expanded_from '{origin}'.",
            })
        if not rel or not isinstance(rel, str):
            invalid_citations.append({
                "evidence_id": eid,
                "reason": "Expanded evidence is missing a graph relationship label.",
            })
        if graph_available and origin_valid and isinstance(rel, str) and rel and eid in index_map:
            neighbors = _one_hop_neighbors(
                str(origin),
                nodes,
                out_adj,
                in_adj,
                index_map,
                include_shared_entities=True,
            )
            actual_rels = [rel_label for _, target_id, rel_label in neighbors if target_id == eid]
            if not actual_rels:
                invalid_citations.append({
                    "evidence_id": eid,
                    "reason": (
                        f"Graph does not contain a valid 1-hop relationship between "
                        f"'{origin}' and '{eid}'."
                    ),
                })
            elif not _relationship_matches_graph(rel, actual_rels):
                invalid_citations.append({
                    "evidence_id": eid,
                    "reason": (
                        f"Expanded relationship '{rel}' is inconsistent with actual graph "
                        f"relationship(s) between '{origin}' and '{eid}': {actual_rels}."
                    ),
                })

    if duplicate_ids:
        warnings.append(f"Duplicate evidence IDs detected: {', '.join(sorted(set(duplicate_ids)))}.")

    # Entity consistency checks using returned records and case entities.json (if present).
    case_entities: dict[str, set[str]] = {}
    entities_file = (out_dir / "entities.json") if out_dir is not None else None
    if entities_file and entities_file.exists():
        loaded_entities = load_json(entities_file, {})
        if isinstance(loaded_entities, dict):
            case_entities = {
                cat: {str(v).lower() for v in vals}
                for cat, vals in loaded_entities.items()
                if isinstance(vals, list)
            }

    returned_entities: dict[str, set[str]] = {}
    for item in results:
        if not isinstance(item, dict):
            continue
        eid = item.get("evidence_id")
        if eid not in index_map:
            continue
        rec = item.get("record") if isinstance(item.get("record"), dict) else {}
        rec_entities = _record_entity_values(rec)
        for cat, vals in rec_entities.items():
            returned_entities.setdefault(cat, set()).update(vals)
            if case_entities and cat in case_entities:
                unindexed = sorted(vals - case_entities[cat])
                if unindexed:
                    warnings.append(
                        f"Evidence {eid} contains {cat} values not listed in entities.json: {', '.join(unindexed)}."
                    )

    query_entities_raw = extract_entities_from_text(question) if question else {}
    query_entities = sorted({
        val
        for cat in ("emails", "urls", "ip_addresses", "hashes", "filenames", "domains")
        for val in query_entities_raw.get(cat, [])
    })
    all_returned_flat = {val for vals in returned_entities.values() for val in vals}
    all_returned_text = " ".join(
        " ".join(str(v) for v in item.get("record", {}).values())
        for item in results
        if isinstance(item, dict) and item.get("evidence_id") in index_map and isinstance(item.get("record"), dict)
    ).lower()

    matched_query_entities: list[str] = []
    unmatched_query_entities: list[str] = []
    for entity in query_entities:
        low = entity.lower()
        if low in all_returned_flat or low in all_returned_text:
            matched_query_entities.append(entity)
        else:
            unmatched_query_entities.append(entity)

    if unmatched_query_entities:
        warnings.append(
            "Query indicator(s) not present in returned evidence records: "
            + ", ".join(unmatched_query_entities)
        )

    valid = not invalid_citations and not duplicate_ids
    return {
        "valid": valid,
        "checked_count": len(results),
        "retrieved_count": len(retrieved_ids),
        "expanded_count": len(expanded_items),
        "graph_provenance_checked": graph_provenance_checked,
        "duplicate_ids": sorted(set(duplicate_ids)),
        "invalid_citations": invalid_citations,
        "entity_consistency": {
            "query_entities": query_entities,
            "matched_query_entities": matched_query_entities,
            "unmatched_query_entities": unmatched_query_entities,
            "case_entities_loaded": bool(case_entities),
        },
        "warnings": warnings,
    }
