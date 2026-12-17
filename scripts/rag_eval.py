"""Offline retrieval evaluation harness (Recall@1, Recall@3, Recall@5) for TraceGraph Hybrid RAG."""
from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

try:
    from scripts.common import build_evidence_index, load_json, write_json
    from scripts.forensic_rag import retrieve
    from scripts.rag_semantic import DEFAULT_MODEL_NAME, get_embedder
except ModuleNotFoundError:
    from common import build_evidence_index, load_json, write_json
    from forensic_rag import retrieve
    from rag_semantic import DEFAULT_MODEL_NAME, get_embedder

DEFAULT_CASE_ALPHA_BENCHMARK: list[dict[str, Any]] = [
    {
        "id": "Q1",
        "question": "Which records support a suspicious browsing and download sequence?",
        "expected_ids": ["E-BROWSER-001", "E-BROWSER-002", "E-DOWNLOAD-001", "E-NETWORK-001"],
        "justification": (
            "E-BROWSER-001 and E-BROWSER-002 record visits to banksecure-verification.com, "
            "E-DOWNLOAD-001 records AccountDetails.exe downloaded from that domain, and "
            "E-NETWORK-001 records the corresponding network connection."
        ),
    },
    {
        "id": "Q2",
        "question": "Which web pages did the user open before the executable was saved?",
        "expected_ids": ["E-BROWSER-001", "E-BROWSER-002"],
        "justification": (
            "E-BROWSER-001 (10:14:59) and E-BROWSER-002 (10:17:22) are browser visits occurring "
            "before the 10:20:00 executable download in E-DOWNLOAD-001."
        ),
    },
    {
        "id": "Q3",
        "question": "What outbound TLS connection communicated with the verification host?",
        "expected_ids": ["E-NETWORK-001"],
        "justification": "E-NETWORK-001 logs the TLS port 443 connection to banksecure-verification.com.",
    },
    {
        "id": "Q4",
        "question": "Did anyone deny downloading software from banksecure-verification.com?",
        "expected_ids": ["E-CLAIM-001"],
        "justification": "E-CLAIM-001 contains the negative_event claim denying a download from that domain.",
    },
    {
        "id": "Q5",
        "question": "What email or sender IP address initiated the phishing incident?",
        "expected_ids": ["E-NARRATIVE-001", "E-NARRATIVE-002"],
        "justification": (
            "E-NARRATIVE-001 describes the verification email from support@banksecure.com, "
            "and E-NARRATIVE-002 records sender IP 192.168.10.45 and the landing URL."
        ),
    },
    {
        "id": "Q6",
        "question": "What did the user do to reset credentials afterwards?",
        "expected_ids": ["E-BROWSER-003", "E-NARRATIVE-004"],
        "justification": (
            "E-BROWSER-003 records the Password Reset visit at 10:30:00 and "
            "E-NARRATIVE-004 mentions resetting passwords."
        ),
    },
]


def recall_at_k(retrieved_ids: list[str], expected_ids: list[str], k: int) -> float:
    """Compute Recall@k for a single query given ordered retrieved IDs and ground-truth IDs."""
    if k <= 0 or not expected_ids:
        return 0.0
    expected_set = set(expected_ids)
    hits = len(set(retrieved_ids[:k]) & expected_set)
    return hits / len(expected_set)


def validate_benchmark(
    benchmark: list[dict[str, Any]],
    evidence_index: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[str]]:
    """Validate benchmark queries and ground-truth IDs against indexed case evidence.

    Raises ValueError on empty benchmark, empty questions, missing expected_ids,
    or unknown evidence IDs. Deduplicates repeated expected_ids safely with warnings.
    """
    if not isinstance(benchmark, list) or not benchmark:
        raise ValueError("Benchmark must be a non-empty list of query entries.")

    known_ids = {
        item["evidence_id"]
        for item in evidence_index
        if isinstance(item, dict) and item.get("evidence_id")
    }
    errors: list[str] = []
    warnings: list[str] = []
    normalized_entries: list[dict[str, Any]] = []

    for idx, entry in enumerate(benchmark):
        if not isinstance(entry, dict):
            errors.append(f"Benchmark entry #{idx} must be a dict.")
            continue

        label = str(entry.get("id") or f"entry#{idx}")
        question = entry.get("question")
        if not isinstance(question, str) or not question.strip():
            errors.append(f"Benchmark {label} has an empty or invalid question.")

        raw_expected = entry.get("expected_ids")
        if not isinstance(raw_expected, list) or not raw_expected:
            errors.append(f"Benchmark {label} must define at least one expected evidence ID.")
            continue

        deduped_expected: list[str] = []
        seen_expected: set[str] = set()
        duplicate_expected: list[str] = []
        for raw_eid in raw_expected:
            if not isinstance(raw_eid, str) or not raw_eid.strip():
                errors.append(f"Benchmark {label} contains an empty or non-string expected evidence ID.")
                continue
            eid = raw_eid.strip()
            if eid not in known_ids:
                errors.append(f"Benchmark {label} references unknown evidence ID '{eid}'.")
                continue
            if eid in seen_expected:
                duplicate_expected.append(eid)
                continue
            seen_expected.add(eid)
            deduped_expected.append(eid)

        if duplicate_expected:
            warnings.append(
                f"Benchmark {label} contained duplicate expected_ids removed during normalization: "
                + ", ".join(sorted(set(duplicate_expected)))
            )

        if not deduped_expected and not any(label in err for err in errors):
            errors.append(f"Benchmark {label} has no valid expected evidence IDs.")

        normalized_entries.append({
            **entry,
            "question": question.strip() if isinstance(question, str) else "",
            "expected_ids": deduped_expected,
        })

    if errors:
        raise ValueError("Invalid retrieval benchmark: " + " | ".join(errors))
    return normalized_entries, warnings


def load_benchmark(benchmark_path: Path | None = None) -> list[dict[str, Any]]:
    """Load an external JSON benchmark list or return the curated Case Alpha demonstration benchmark."""
    if benchmark_path is None:
        return DEFAULT_CASE_ALPHA_BENCHMARK
    loaded = load_json(benchmark_path, [])
    if not isinstance(loaded, list) or not loaded:
        raise ValueError(f"Benchmark file must contain a non-empty JSON list: {benchmark_path}")
    return loaded


def evaluate_retrieval(
    case_dir: Path,
    out_dir: Path | None = None,
    benchmark: list[dict[str, Any]] | None = None,
    ks: tuple[int, ...] = (1, 3, 5),
    model_name: str = DEFAULT_MODEL_NAME,
    cache_dir: str | Path | None = None,
    local_files_only: bool = False,
    embedder: Any = None,
    graph_data: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Evaluate raw TF-IDF, verbalized TF-IDF, semantic, hybrid RRF, and hybrid+graph retrieval."""
    raw_queries = benchmark if benchmark is not None else DEFAULT_CASE_ALPHA_BENCHMARK
    evidence_index = build_evidence_index(case_dir)
    queries, benchmark_warnings = validate_benchmark(raw_queries, evidence_index)
    max_k = max(ks) if ks else 5

    active_embedder = embedder
    semantic_error: str | None = None
    if active_embedder is None:
        active_embedder, semantic_error = get_embedder(
            model_name=model_name,
            cache_dir=cache_dir,
            local_files_only=local_files_only,
        )
    semantic_available = active_embedder is not None

    mode_descriptions = {
        "tfidf_raw": "Original raw-value TF-IDF baseline (record values only, no verbalization)",
        "tfidf_verbalized": "Verbalized TF-IDF lexical retrieval (natural-language descriptions + raw values)",
    }
    mode_configs: list[tuple[str, dict[str, Any]]] = [
        ("tfidf_raw", {"mode": "tfidf", "use_verbalized_tfidf": False, "positive_only": True, "expand_graph": False, "top_k": max_k}),
        ("tfidf_verbalized", {"mode": "tfidf", "use_verbalized_tfidf": True, "positive_only": True, "expand_graph": False, "top_k": max_k}),
    ]
    if semantic_available:
        mode_descriptions.update({
            "semantic": f"Local CPU semantic embedding retrieval ({model_name})",
            "hybrid_rrf": "Hybrid RRF (verbalized TF-IDF + local semantic embeddings, k=60)",
            "hybrid_plus_graph": (
                f"Hybrid RRF ({min(3, max_k)} retrieved seeds) + deterministic 1-hop graph expansion "
                f"(up to {max(0, max_k - min(3, max_k))} neighbors)"
            ),
        })
        mode_configs.extend([
            ("semantic", {"mode": "semantic", "expand_graph": False, "top_k": max_k}),
            ("hybrid_rrf", {"mode": "hybrid", "expand_graph": False, "top_k": max_k}),
            # Evaluate a fixed max_k budget where up to 3 seeds expand by up to 2 graph neighbors.
            ("hybrid_plus_graph", {"mode": "hybrid", "expand_graph": True, "top_k": min(3, max_k), "max_expanded": max(0, max_k - min(3, max_k))}),
        ])

    summary: dict[str, Any] = {}
    per_query: dict[str, list[dict[str, Any]]] = {}

    for mode_name, kwargs in mode_configs:
        query_rows: list[dict[str, Any]] = []
        totals = {f"recall@{k}": 0.0 for k in ks}
        for entry in queries:
            question = entry["question"]
            expected = list(entry.get("expected_ids", []))
            res = retrieve(
                case_dir,
                question,
                out_dir=out_dir,
                model_name=model_name,
                cache_dir=cache_dir,
                local_files_only=local_files_only,
                embedder=active_embedder,
                graph_data=graph_data,
                **kwargs,
            )
            retrieved_ids = [item["evidence_id"] for item in res.get("top_evidence", [])]
            metrics = {
                f"recall@{k}": round(recall_at_k(retrieved_ids, expected, k), 4)
                for k in ks
            }
            for k in ks:
                totals[f"recall@{k}"] += metrics[f"recall@{k}"]
            query_rows.append({
                "id": entry.get("id", ""),
                "question": question,
                "expected_ids": expected,
                "retrieved_ids": retrieved_ids,
                "roles": [
                    f"{item['evidence_id']}:{item.get('retrieval_role', 'retrieved')}"
                    for item in res.get("top_evidence", [])
                ],
                "valid_citations": res.get("validation", {}).get("valid", False),
                **metrics,
            })
        n = max(len(queries), 1)
        summary[mode_name] = {
            **{f"recall@{k}": round(totals[f"recall@{k}"] / n, 4) for k in ks},
            "num_queries": len(queries),
        }
        per_query[mode_name] = query_rows

    return {
        "case": case_dir.name,
        "semantic_available": semantic_available,
        "semantic_warning": semantic_error,
        "model": model_name if semantic_available else None,
        "ks": list(ks),
        "mode_descriptions": mode_descriptions,
        "benchmark_warnings": benchmark_warnings,
        "summary": summary,
        "per_query": per_query,
        "note": (
            "Case Alpha is a small synthetic demonstration benchmark (6 queries, 10 indexed records). "
            "These metrics verify retrieval behavior on known test cases and are NOT proof of real-world forensic accuracy."
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate TraceGraph retrieval methods using Recall@k.")
    parser.add_argument("--case", default="data/case_alpha")
    parser.add_argument("--out", default="outputs/case_alpha")
    parser.add_argument("--benchmark", default=None, help="Optional JSON file with custom evaluation queries.")
    parser.add_argument("--save", default=None, help="Optional path to save evaluation JSON report.")
    parser.add_argument("--local-only", action="store_true", help="Require locally cached semantic model.")
    args = parser.parse_args()

    case_dir = Path(args.case)
    out_dir = Path(args.out) if args.out else None
    benchmark = load_benchmark(Path(args.benchmark)) if args.benchmark else None
    report = evaluate_retrieval(
        case_dir,
        out_dir=out_dir,
        benchmark=benchmark,
        local_files_only=args.local_only,
    )

    print(f"TraceGraph Retrieval Evaluation ({report['case']})")
    if not report["semantic_available"]:
        print(f"Semantic unavailable: {report['semantic_warning']}")
    for mode_name, metrics in report["summary"].items():
        print(
            f"- {mode_name:18s} | Recall@1={metrics['recall@1']:.4f} "
            f"| Recall@3={metrics['recall@3']:.4f} | Recall@5={metrics['recall@5']:.4f}"
        )
    print(f"\nNote: {report['note']}")

    if args.save:
        write_json(Path(args.save), report)
        print(f"Saved evaluation report to {args.save}")


if __name__ == "__main__":
    main()
