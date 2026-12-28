"""Load the labelled questions and match retrieved chunks against the labels."""

import json
import re
from pathlib import Path
from typing import Any, Dict, List

DATASET_PATH = Path(__file__).parent / "dataset" / "questions.jsonl"
STYLES = {"keyword", "paraphrase"}
STATUSES = {"draft", "accepted", "rejected"}


def normalize(text: str) -> str:
    """Make quotes and whitespace uniform so PDF text can be compared."""
    for curly, plain in (("“", '"'), ("”", '"'), ("‘", "'"), ("’", "'")):
        text = text.replace(curly, plain)
    return re.sub(r"\s+", " ", text).strip().lower()


def is_relevant(chunk_text: str, evidence: List[str]) -> bool:
    """A chunk is correct if it contains any of the question's evidence quotes."""
    haystack = normalize(chunk_text)
    return any(normalize(quote) in haystack for quote in evidence)


def load_questions(path: Path = DATASET_PATH) -> List[Dict[str, Any]]:
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def save_questions(items: List[Dict[str, Any]], path: Path = DATASET_PATH) -> None:
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for item in items:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")


def find_label_errors(
    questions: List[Dict[str, Any]], chunks: Dict[str, List[Dict[str, Any]]]
) -> List[str]:
    """Check every label against the real corpus. An empty list means all valid."""
    errors = []
    seen_ids = set()
    for q in questions:
        if q["id"] in seen_ids:
            errors.append(f"{q['id']}: duplicate id")
        seen_ids.add(q["id"])
        if q["style"] not in STYLES or q["status"] not in STATUSES:
            errors.append(f"{q['id']}: unknown style or status")
        on_page = [c for c in chunks.get(q["doc"], []) if c["page"] == q["page"]]
        if not any(is_relevant(c["text"], q["evidence"]) for c in on_page):
            errors.append(f"{q['id']}: no evidence on {q['doc']} page {q['page']}")
        for quote in q["evidence"]:
            if not any(
                is_relevant(c["text"], [quote]) for d in chunks.values() for c in d
            ):
                errors.append(f"{q['id']}: quote not in corpus: {quote[:60]}")
    return errors
