from __future__ import annotations
import argparse
from pathlib import Path
import networkx as nx
try:
    from scripts.common import load_json, normalize_domain, write_json
except ModuleNotFoundError:
    from common import load_json, normalize_domain, write_json


def add_node(graph: nx.DiGraph, node_id: str, node_type: str, label: str, **attrs) -> None:
    graph.add_node(node_id, type=node_type, label=label, **{k: str(v) for k, v in attrs.items()})


def build_graph(out_dir: Path) -> nx.DiGraph:
    index = load_json(out_dir / "evidence_index.json", [])
    correlations = load_json(out_dir / "correlations.json", [])
    graph = nx.DiGraph()
    add_node(graph, "case::tracegraph", "case", "TraceGraph Investigation")

    for item in index:
        evidence_id = item["evidence_id"]
        source = item["source_file"]
        record = item["record"]
        evidence_node = f"evidence::{evidence_id}"
        add_node(graph, evidence_node, "evidence", f"{evidence_id}\n{source} row {item['row_number']}",
                 evidence_id=evidence_id, source_file=source, row_number=item["row_number"])
        graph.add_edge("case::tracegraph", evidence_node, relationship="contains_evidence")

        if source in {"browser_history.csv", "downloads.csv", "network_logs.csv"}:
            event_node = f"event::{evidence_id}"
            title = record.get("title") or record.get("filename") or record.get("domain") or source
            label = f"{title}\n{record.get('timestamp', 'time unknown')}"
            add_node(graph, event_node, "event", label, evidence_id=evidence_id)
            graph.add_edge(evidence_node, event_node, relationship="records_event")
            domain = normalize_domain(record.get("url") or record.get("source_url") or record.get("domain"))
            if domain:
                domain_node = f"domain::{domain}"
                add_node(graph, domain_node, "domain", domain)
                graph.add_edge(event_node, domain_node, relationship="involves_domain")
            if source == "browser_history.csv" and record.get("url"):
                url_node = f"url::{record['url']}"
                add_node(graph, url_node, "url", record["url"])
                graph.add_edge(event_node, url_node, relationship="visited_url")
            elif source == "downloads.csv":
                if record.get("filename"):
                    file_node = f"file::{record['filename']}"
                    add_node(graph, file_node, "file", record["filename"])
                    graph.add_edge(event_node, file_node, relationship="downloaded_file")
                if record.get("sha256"):
                    hash_node = f"hash::{record['sha256']}"
                    add_node(graph, hash_node, "sha256", record["sha256"])
                    graph.add_edge(event_node, hash_node, relationship="has_hash")
            elif source == "network_logs.csv":
                for field in ("src_ip", "dst_ip"):
                    if record.get(field):
                        ip_node = f"ip::{record[field]}"
                        add_node(graph, ip_node, "ip_address", record[field])
                        graph.add_edge(event_node, ip_node, relationship=f"{field}")
        elif source == "claims.csv":
            claim_node = f"claim::{evidence_id}"
            add_node(graph, claim_node, "claim", record.get("claim_text", "Investigator claim"),
                     evidence_id=evidence_id)
            graph.add_edge(evidence_node, claim_node, relationship="contains_claim")

    for correlation in correlations:
        left = f"event::{correlation['evidence_a']}"
        right = f"event::{correlation['evidence_b']}"
        if left in graph and right in graph:
            graph.add_edge(left, right, relationship="correlated_by_domain",
                           shared_domain=correlation["shared_domain"],
                           correlation_id=correlation["correlation_id"])
    return graph


def main() -> None:
    parser = argparse.ArgumentParser(description="Build a provenance-aware evidence knowledge graph.")
    parser.add_argument("--case", required=False, help="Kept for compatibility with the original project CLI.")
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    out_dir = Path(args.out); out_dir.mkdir(parents=True, exist_ok=True)
    graph = build_graph(out_dir)
    nx.write_graphml(graph, out_dir / "evidence_graph.graphml")
    # Graphviz DOT export, with robust escaping for labels and IDs.
    lines = ["digraph TraceGraph {", "  rankdir=LR;", "  graph [labelloc=t, label=\"TraceGraph Evidence Relationship Graph\"];", "  node [shape=box, style=rounded];"]
    for node_id, attrs in graph.nodes(data=True):
        lines.append(f"  {__import__('json').dumps(node_id)} [label={__import__('json').dumps(attrs.get('label', node_id))}];")
    for left, right, attrs in graph.edges(data=True):
        lines.append(f"  {__import__('json').dumps(left)} -> {__import__('json').dumps(right)} [label={__import__('json').dumps(attrs.get('relationship', 'related'))}];")
    lines.append("}")
    (out_dir / "evidence_graph.dot").write_text("\n".join(lines) + "\n", encoding="utf-8")
    write_json(out_dir / "graph_summary.json", {"nodes": graph.number_of_nodes(), "edges": graph.number_of_edges(),
                "node_types": {kind: sum(attrs.get("type") == kind for _, attrs in graph.nodes(data=True))
                               for kind in sorted({attrs.get("type", "unknown") for _, attrs in graph.nodes(data=True)})}})
    write_json(out_dir / "graph_data.json", {
        "nodes": [{"id": node_id, **attrs} for node_id, attrs in graph.nodes(data=True)],
        "edges": [{"from": left, "to": right, **attrs} for left, right, attrs in graph.edges(data=True)],
    })
    print(f"Graph nodes={graph.number_of_nodes()} edges={graph.number_of_edges()}")

if __name__ == "__main__":
    main()
