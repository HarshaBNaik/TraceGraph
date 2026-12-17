"""Hybrid forensic evidence retrieval combining TF-IDF, local CPU semantic embeddings, RRF, and 1-hop graph expansion."""
from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

try:
    from scripts.common import build_evidence_index, write_json
    from scripts.rag_hybrid import expand_with_graph, reciprocal_rank_fusion, validate_results
    from scripts.rag_semantic import DEFAULT_MODEL_NAME, semantic_retrieve
    from scripts.rag_verbalizer import verbalize_evidence_index
except ModuleNotFoundError:
    from common import build_evidence_index, write_json
    from rag_hybrid import expand_with_graph, reciprocal_rank_fusion, validate_results
    from rag_semantic import DEFAULT_MODEL_NAME, semantic_retrieve
    from rag_verbalizer import verbalize_evidence_index


def tfidf_retrieve(
    evidence_items: list[dict[str, Any]],
    question: str,
    top_k: int | None = None,
    positive_only: bool = False,
    use_verbalized: bool = True,
) -> list[dict[str, Any]]:
    """Rank indexed evidence using TF-IDF (1-2 grams) and cosine similarity."""
    if not evidence_items:
        return []
    if not question or not str(question).strip():
        return [] if positive_only else [
            {
                "score": 0.0,
                "evidence_id": item["evidence_id"],
                "source_file": item["source_file"],
                "row_number": item["row_number"],
                "record": item["record"],
                "verbalized_text": item.get("verbalized_text", "") if use_verbalized else "",
                "retrieval_role": "retrieved",
            }
            for item in sorted(evidence_items, key=lambda x: x["evidence_id"])[:top_k]
        ]

    texts = []
    for item in evidence_items:
        raw_vals = " ".join(str(v) for v in item.get("record", {}).values())
        verb = item.get("verbalized_text", "") if use_verbalized else ""
        texts.append(f"{verb} {raw_vals}".strip() if verb else raw_vals)

    vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2))
    try:
        matrix = vectorizer.fit_transform(texts + [str(question)])
        scores = cosine_similarity(matrix[-1], matrix[:-1]).ravel().tolist()
    except ValueError:
        scores = [0.0] * len(evidence_items)

    ranked = sorted(
        zip(scores, evidence_items),
        key=lambda pair: (-round(float(pair[0]), 12), str(pair[1]["evidence_id"])),
    )
    if positive_only:
        ranked = [(score, item) for score, item in ranked if float(score) > 0.0]
    if top_k is not None:
        ranked = ranked[:top_k]

    return [
        {
            "score": round(float(score), 4),
            "evidence_id": item["evidence_id"],
            "source_file": item["source_file"],
            "row_number": item["row_number"],
            "record": item["record"],
            **(
                {"verbalized_text": item.get("verbalized_text", "")}
                if use_verbalized and item.get("verbalized_text")
                else {}
            ),
            "retrieval_role": "retrieved",
        }
        for score, item in ranked
    ]


def retrieve(
    case_dir: Path | None,
    question: str,
    top_k: int = 5,
    out_dir: Path | None = None,
    mode: str = "auto",
    rrf_k: int = 60,
    expand_graph: bool = True,
    max_expanded: int = 5,
    model_name: str = DEFAULT_MODEL_NAME,
    cache_dir: str | Path | None = None,
    local_files_only: bool = False,
    embedder: Any = None,
    graph_data: dict[str, Any] | None = None,
    use_verbalized_tfidf: bool = True,
    positive_only: bool = False,
    evidence_index: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Retrieve and validate forensic evidence using hybrid RRF and optional 1-hop graph expansion."""
    if evidence_index is not None:
        raw_evidence = evidence_index
    elif case_dir is not None:
        raw_evidence = build_evidence_index(case_dir)
    else:
        raise ValueError("case_dir is required when no evidence_index is provided.")
    if not raw_evidence:
        return {
            "question": question,
            "method": "TF-IDF lexical retrieval",
            "retrieval_mode": "empty",
            "semantic_available": False,
            "top_evidence": [],
            "validation": {
                "valid": True,
                "checked_count": 0,
                "retrieved_count": 0,
                "expanded_count": 0,
                "duplicate_ids": [],
                "invalid_citations": [],
                "entity_consistency": {
                    "query_entities": [],
                    "matched_query_entities": [],
                    "unmatched_query_entities": [],
                    "case_entities_loaded": False,
                },
                "warnings": ["No supported evidence records were found."],
            },
            "warnings": ["No supported evidence records were found."],
            "limitation": "No supported evidence records were found.",
        }

    evidence = verbalize_evidence_index(raw_evidence)
    warnings: list[str] = []
    valid_modes = {"auto", "hybrid", "tfidf", "semantic"}
    if mode not in valid_modes:
        raise ValueError(f"Unsupported retrieval mode '{mode}'. Choose from {sorted(valid_modes)}.")

    semantic_available = False
    semantic_info: dict[str, Any] = {"available": False, "results": [], "warning": None}

    if mode in {"auto", "hybrid", "semantic"}:
        semantic_info = semantic_retrieve(
            evidence,
            question,
            model_name=model_name,
            top_k=None,
            cache_dir=cache_dir,
            local_files_only=local_files_only,
            embedder=embedder,
        )
        semantic_available = bool(semantic_info.get("available"))
        if semantic_info.get("warning"):
            warnings.append(str(semantic_info["warning"]))

    if mode == "semantic":
        if not semantic_available:
            retrieved_items: list[dict[str, Any]] = []
            active_mode = "semantic_unavailable"
            method_desc = (
                f"Semantic retrieval unavailable ({model_name}; not a generative AI model)"
            )
        else:
            retrieved_items = [
                {**item, "retrieval_role": "retrieved"}
                for item in semantic_info.get("results", [])[:top_k]
            ]
            active_mode = "semantic"
            method_desc = f"Local CPU semantic retrieval ({model_name}; not a generative AI model)"
    elif mode == "tfidf" or not semantic_available:
        retrieved_items = tfidf_retrieve(
            evidence,
            question,
            top_k=top_k,
            positive_only=positive_only,
            use_verbalized=use_verbalized_tfidf,
        )
        if mode == "tfidf":
            active_mode = "tfidf" if use_verbalized_tfidf else "tfidf_raw"
            method_desc = (
                "TF-IDF verbalized lexical retrieval (not a generative AI model)"
                if use_verbalized_tfidf
                else "TF-IDF raw-value lexical baseline (not a generative AI model)"
            )
        else:
            active_mode = "tfidf_fallback"
            method_desc = (
                "TF-IDF lexical retrieval fallback (semantic embedding model unavailable; "
                "not a generative AI model)"
            )
    else:
        tfidf_positive = tfidf_retrieve(
            evidence,
            question,
            top_k=None,
            positive_only=True,
            use_verbalized=use_verbalized_tfidf,
        )
        semantic_ranked = semantic_info.get("results", [])
        retrieved_items = reciprocal_rank_fusion(
            {"tfidf": tfidf_positive, "semantic": semantic_ranked},
            k=rrf_k,
            top_k=top_k,
        )
        active_mode = "hybrid"
        method_desc = (
            f"Hybrid retrieval (TF-IDF lexical + local CPU semantic embeddings [{model_name}] "
            f"via Reciprocal Rank Fusion k={rrf_k}; not a generative AI model)"
        )

    final_evidence = retrieved_items
    expanded_used = False
    if expand_graph and retrieved_items:
        expanded_list, graph_warnings = expand_with_graph(
            retrieved_items,
            raw_evidence,
            out_dir=out_dir,
            graph_data=graph_data,
            max_expanded=max_expanded,
        )
        warnings.extend(graph_warnings)
        expanded_used = any(item.get("retrieval_role") == "expanded" for item in expanded_list)
        final_evidence = expanded_list
        if expanded_used:
            active_mode = f"{active_mode}+graph"
            method_desc = method_desc.replace(
                "; not a generative AI model)",
                " + deterministic 1-hop graph expansion; not a generative AI model)",
            )

    validation = validate_results(
        final_evidence,
        raw_evidence,
        question=question,
        out_dir=out_dir,
        graph_data=graph_data,
    )
    warnings.extend(validation.get("warnings", []))
    deduped_warnings = list(dict.fromkeys(warnings))

    return {
        "question": question,
        "method": method_desc,
        "retrieval_mode": active_mode,
        "semantic_available": semantic_available,
        "ranking_policy": (
            f"Retrieved items ranked by RRF (k={rrf_k}) over TF-IDF and semantic rankings when available; "
            "deterministic 1-hop graph-expanded neighbors are appended after retrieved items without displacing them."
        ),
        "top_evidence": final_evidence,
        "validation": validation,
        "warnings": deduped_warnings,
        "limitation": (
            "Retrieval and fusion scores indicate lexical, semantic, or graph-structural relevance only. "
            "They are not probabilities, proof, or an assessment of evidential reliability, and no generative AI model is used."
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Retrieve relevant forensic evidence using Hybrid RAG (TF-IDF + local embeddings + graph expansion) with provenance."
    )
    parser.add_argument("--case", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--question", default="Which records support the phishing incident?")
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--max-expanded", type=int, default=5)
    parser.add_argument("--rrf-k", type=int, default=60)
    parser.add_argument("--mode", choices=["auto", "hybrid", "tfidf", "semantic"], default="auto")
    parser.add_argument("--no-graph", action="store_true", help="Disable 1-hop knowledge graph expansion.")
    parser.add_argument("--local-only", action="store_true", help="Require locally cached semantic model without network download.")
    args = parser.parse_args()

    out_dir = Path(args.out)
    result = retrieve(
        Path(args.case),
        args.question,
        top_k=args.top_k,
        out_dir=out_dir,
        mode=args.mode,
        rrf_k=args.rrf_k,
        expand_graph=not args.no_graph,
        max_expanded=args.max_expanded,
        local_files_only=args.local_only,
    )
    write_json(out_dir / "rag_answer.json", result)
    print(
        f"Retrieved {len(result['top_evidence'])} evidence records "
        f"(mode={result['retrieval_mode']}, valid={result['validation']['valid']})."
    )


if __name__ == "__main__":
    main()
