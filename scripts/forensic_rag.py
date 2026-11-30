from __future__ import annotations
import argparse
from pathlib import Path
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
try:
    from scripts.common import build_evidence_index, write_json
except ModuleNotFoundError:
    from common import build_evidence_index, write_json


def retrieve(case_dir: Path, question: str, top_k: int = 5) -> dict:
    evidence = build_evidence_index(case_dir)
    if not evidence:
        return {"question": question, "method": "TF-IDF lexical retrieval", "top_evidence": [],
                "limitation": "No supported evidence records were found."}
    texts = [" ".join(str(v) for v in item["record"].values()) for item in evidence]
    vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2))
    try:
        matrix = vectorizer.fit_transform(texts + [question])
        scores = cosine_similarity(matrix[-1], matrix[:-1]).ravel()
    except ValueError:
        scores = [0.0] * len(evidence)
    ranked = sorted(zip(scores, evidence), key=lambda pair: (-float(pair[0]), pair[1]["evidence_id"]))[:top_k]
    return {
        "question": question,
        "method": "TF-IDF lexical retrieval (not a generative AI model)",
        "top_evidence": [{"score": round(float(score), 4), "evidence_id": item["evidence_id"],
                           "source_file": item["source_file"], "row_number": item["row_number"],
                           "record": item["record"]} for score, item in ranked],
        "limitation": "Similarity scores indicate text overlap only. They are not probabilities, proof, or an assessment of evidential reliability.",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Retrieve relevant evidence using TF-IDF and return source references.")
    parser.add_argument("--case", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--question", default="Which artifacts support the phishing incident?")
    args = parser.parse_args()
    result = retrieve(Path(args.case), args.question)
    write_json(Path(args.out) / "rag_answer.json", result)
    print(f"Retrieved {len(result['top_evidence'])} evidence records.")

if __name__ == "__main__":
    main()
