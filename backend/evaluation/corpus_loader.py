"""Load the fixed evaluation corpus through the app's own chunking code."""

from pathlib import Path
from typing import Any, Dict, List

from app.services.document_processor import process_document

CORPUS_DIR = Path(__file__).parent / "corpus"
SUPPORTED = {".pdf", ".docx", ".txt"}


def corpus_files() -> List[Path]:
    return sorted(p for p in CORPUS_DIR.iterdir() if p.suffix.lower() in SUPPORTED)


def load_chunks() -> Dict[str, List[Dict[str, Any]]]:
    """Return {document name: chunks}, chunked exactly as an upload would be."""
    return {p.name: process_document(str(p), p.name) for p in corpus_files()}
