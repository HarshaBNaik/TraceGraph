"""Local CPU semantic retrieval using FastEmbed (ONNX Runtime) with offline caching and mock support."""
from __future__ import annotations

import inspect
import os
from pathlib import Path
from typing import Any

import numpy as np

try:
    from scripts.rag_verbalizer import verbalize_record
except ModuleNotFoundError:
    from rag_verbalizer import verbalize_record

DEFAULT_MODEL_NAME = "BAAI/bge-small-en-v1.5"
DEFAULT_CACHE_DIR = Path.home() / ".cache" / "tracegraph_fastembed"
_EMBEDDER_CACHE: dict[tuple[str, str], Any] = {}


def _import_text_embedding():
    from fastembed import TextEmbedding  # type: ignore

    return TextEmbedding


def _resolve_cache_dir(cache_dir: str | Path | None) -> str | None:
    if cache_dir is not None:
        return str(cache_dir)
    env_cache = os.environ.get("FASTEMBED_CACHE_PATH")
    if env_cache:
        return env_cache
    DEFAULT_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    return str(DEFAULT_CACHE_DIR)


def _build_text_embedding(
    model_name: str,
    cache_dir: str | Path | None = None,
    local_files_only: bool = False,
) -> Any:
    TextEmbedding = _import_text_embedding()
    sig = inspect.signature(TextEmbedding.__init__)
    params = sig.parameters
    accepts_kwargs = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())

    resolved_cache = _resolve_cache_dir(cache_dir)
    kwargs: dict[str, Any] = {"model_name": model_name}
    if resolved_cache is not None and ("cache_dir" in params or accepts_kwargs):
        kwargs["cache_dir"] = resolved_cache
    if "providers" in params:
        kwargs["providers"] = ["CPUExecutionProvider"]
    if "local_files_only" in params or accepts_kwargs:
        kwargs["local_files_only"] = local_files_only
    return TextEmbedding(**kwargs)


def get_embedder(
    model_name: str = DEFAULT_MODEL_NAME,
    cache_dir: str | Path | None = None,
    local_files_only: bool = False,
) -> tuple[Any | None, str | None]:
    """Load and cache a local CPU FastEmbed model, preferring already-cached local files."""
    cache_key = (model_name, str(cache_dir or ""))
    if cache_key in _EMBEDDER_CACHE:
        return _EMBEDDER_CACHE[cache_key], None

    try:
        _import_text_embedding()
    except ImportError as exc:
        return None, f"fastembed is unavailable ({exc})."

    # Prefer local cache first so already-cached models work completely offline without network calls.
    try:
        model = _build_text_embedding(model_name, cache_dir=cache_dir, local_files_only=True)
        _EMBEDDER_CACHE[cache_key] = model
        return model, None
    except Exception as local_exc:
        if local_files_only:
            return None, (
                f"Semantic model '{model_name}' is not available in local cache "
                f"(local_files_only=True): {local_exc}"
            )

    try:
        model = _build_text_embedding(model_name, cache_dir=cache_dir, local_files_only=False)
        _EMBEDDER_CACHE[cache_key] = model
        return model, None
    except Exception as exc:
        return None, f"Unable to load semantic model '{model_name}': {exc}"


def _encode_texts(embedder: Any, texts: list[str]) -> np.ndarray:
    if callable(embedder):
        raw = embedder(texts)
    elif hasattr(embedder, "embed"):
        raw = list(embedder.embed(texts))
    else:
        raise TypeError("Embedder must be callable or expose an .embed(texts) method.")

    matrix = np.asarray(raw, dtype=np.float32)
    if matrix.ndim == 1 and len(texts) == 1:
        matrix = matrix.reshape(1, -1)
    if matrix.ndim != 2 or matrix.shape[0] != len(texts):
        raise ValueError(
            f"Embedder returned shape {matrix.shape} for {len(texts)} input texts."
        )
    return matrix


def _cosine_similarities(query_vec: np.ndarray, doc_matrix: np.ndarray) -> np.ndarray:
    q_norm = float(np.linalg.norm(query_vec))
    if q_norm == 0.0:
        return np.zeros(doc_matrix.shape[0], dtype=np.float32)
    doc_norms = np.linalg.norm(doc_matrix, axis=1)
    safe_norms = np.where(doc_norms == 0.0, 1.0, doc_norms)
    dots = doc_matrix @ query_vec
    sims = dots / (safe_norms * q_norm)
    sims = np.where(doc_norms == 0.0, 0.0, sims)
    return sims


def semantic_retrieve(
    evidence_items: list[dict[str, Any]],
    question: str,
    model_name: str = DEFAULT_MODEL_NAME,
    top_k: int | None = None,
    cache_dir: str | Path | None = None,
    local_files_only: bool = False,
    embedder: Any = None,
) -> dict[str, Any]:
    """Rank evidence items using local CPU semantic embeddings and cosine similarity."""
    if not evidence_items:
        return {
            "available": True,
            "method": f"Local CPU semantic retrieval ({model_name})",
            "model": model_name,
            "results": [],
            "warning": "No supported evidence records were found.",
        }

    if not question or not str(question).strip():
        return {
            "available": True,
            "method": f"Local CPU semantic retrieval ({model_name})",
            "model": model_name,
            "results": [],
            "warning": "Empty question provided; semantic retrieval returned no ranked items.",
        }

    backend = embedder
    if backend is None:
        backend, load_error = get_embedder(
            model_name=model_name,
            cache_dir=cache_dir,
            local_files_only=local_files_only,
        )
        if backend is None:
            return {
                "available": False,
                "method": "Semantic retrieval unavailable",
                "model": model_name,
                "results": [],
                "warning": load_error,
            }

    valid_items = [item for item in evidence_items if isinstance(item, dict) and item.get("evidence_id")]
    if not valid_items:
        return {
            "available": True,
            "method": f"Local CPU semantic retrieval ({model_name})",
            "model": model_name,
            "results": [],
            "warning": "No valid indexed evidence records were available.",
        }

    doc_texts = [
        str(item.get("verbalized_text") or verbalize_record(item))
        for item in valid_items
    ]
    try:
        vectors = _encode_texts(backend, [str(question).strip(), *doc_texts])
        query_vec = vectors[0]
        doc_matrix = vectors[1:]
        scores = _cosine_similarities(query_vec, doc_matrix)
    except Exception as exc:
        return {
            "available": False,
            "method": "Semantic retrieval unavailable",
            "model": model_name,
            "results": [],
            "warning": f"Semantic embedding computation failed: {exc}",
        }

    ranked_pairs = sorted(
        zip(scores.tolist(), valid_items, doc_texts),
        key=lambda pair: (-round(float(pair[0]), 12), str(pair[1]["evidence_id"])),
    )
    if top_k is not None:
        ranked_pairs = ranked_pairs[:top_k]

    results = []
    for score, item, verb_text in ranked_pairs:
        results.append({
            "score": round(float(score), 4),
            "evidence_id": item["evidence_id"],
            "source_file": item["source_file"],
            "row_number": item["row_number"],
            "record": item["record"],
            "verbalized_text": verb_text,
        })

    return {
        "available": True,
        "method": f"Local CPU semantic retrieval ({model_name})",
        "model": model_name,
        "results": results,
        "warning": None,
    }
