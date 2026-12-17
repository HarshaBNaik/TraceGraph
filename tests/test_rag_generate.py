from __future__ import annotations

import urllib.error

from scripts.rag_generate import INSUFFICIENT_EVIDENCE, generate_answer


EVIDENCE = [
    {
        "evidence_id": "download-record.alpha",
        "source_file": "downloads.csv",
        "row_number": 2,
        "record": {"file": "invoice.pdf", "domain": "example.test"},
    }
]


def fake_client(answer: str):
    return lambda messages: answer


def test_valid_answer_cites_a_provided_record_id():
    result = generate_answer(
        "Which file was downloaded?",
        EVIDENCE,
        client=fake_client("The file was invoice.pdf [download-record.alpha]."),
    )

    assert result["valid"] is True
    assert result["cited_ids"] == ["download-record.alpha"]
    assert result["invalid_cited_ids"] == []


def test_made_up_citation_is_invalid():
    result = generate_answer(
        "Which file was downloaded?",
        EVIDENCE,
        client=fake_client("The file was report.pdf [MADE-UP-ID]."),
    )

    assert result["valid"] is False
    assert result["invalid_cited_ids"] == ["MADE-UP-ID"]


def test_answer_without_citations_is_invalid():
    result = generate_answer(
        "Which file was downloaded?",
        EVIDENCE,
        client=fake_client("The file was invoice.pdf."),
    )

    assert result["valid"] is False
    assert result["uncited"] is True


def test_insufficient_evidence_answer_needs_no_citation():
    result = generate_answer(
        "Who downloaded the file?",
        EVIDENCE,
        client=fake_client(INSUFFICIENT_EVIDENCE),
    )

    assert result["valid"] is True
    assert result["cited_ids"] == []
    assert result["uncited"] is True


def test_unreachable_ollama_returns_unavailable_without_raising():
    def unreachable(_messages: list[dict[str, str]]) -> str:
        raise urllib.error.URLError("connection refused")

    result = generate_answer("Question?", EVIDENCE, client=unreachable)

    assert result["available"] is False
    assert result["answer"] is None
    assert "ollama pull gemma3:4b" in result["warning"]
