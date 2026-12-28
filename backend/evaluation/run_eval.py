"""
Compare ReadNum's retrieval methods on a labelled question set.

    python -m evaluation.run_eval                     # local model, no API key
    python -m evaluation.run_eval --embedder gemini   # production embeddings

It indexes the fixed corpus into a temporary ChromaDB through the app's own
EmbeddingService and RAGService, so the numbers describe the real code path.
"""

import argparse
import csv
import json
import logging
import os
import platform
import random
import tempfile
import time
from pathlib import Path
from typing import Any, Callable, Dict, List

# The app's settings are read at import time, so configure them first.
_TEMP_DIR = tempfile.TemporaryDirectory(
    prefix="readnum-eval-", ignore_cleanup_errors=True
)
os.environ["CHROMA_PERSIST_DIR"] = _TEMP_DIR.name
os.environ["CHROMA_HOST"] = ""
os.environ["CHROMA_PORT"] = "8000"
os.environ["ANONYMIZED_TELEMETRY"] = "False"
# chromadb 0.4.24 logs a harmless telemetry error on every call
logging.getLogger("chromadb.telemetry").setLevel(logging.CRITICAL)

RESULTS_DIR = Path(__file__).parent / "results"
WORKSPACE_ID = 1
TOP_K = 5  # what the app passes to the LLM (top_n=5)
RERANK_CANDIDATES = 20
SEED = 42

Retriever = Callable[[str], List[Dict[str, Any]]]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Evaluate ReadNum retrieval.")
    parser.add_argument("--embedder", choices=["minilm", "gemini"], default="minilm")
    parser.add_argument("--no-rerank", action="store_true", help="skip the reranker")
    parser.add_argument("--repeats", type=int, default=3, help="timed runs per query")
    parser.add_argument(
        "--reviewed-only", action="store_true", help="use only accepted questions"
    )
    parser.add_argument(
        "--update-readme", action="store_true", help="write the table into README.md"
    )
    return parser.parse_args()


def build_services(embedder: str):
    """Create the app's real services; only swap the embedding call for MiniLM."""
    if embedder == "minilm":
        os.environ.setdefault("GEMINI_API_KEY", "unused-by-local-evaluation")

    from app.config import settings
    from app.services.embedding_service import EmbeddingService
    from app.services.rag_service import RAGService

    if embedder == "gemini":
        if not settings.GEMINI_API_KEY or "PASTE" in settings.GEMINI_API_KEY:
            raise SystemExit("Set GEMINI_API_KEY in backend/.env first.")
        service = EmbeddingService()
        model_name = settings.GEMINI_EMBEDDING_MODEL
    else:
        from evaluation.models import EMBEDDER, MiniLMEmbedder

        local_model = MiniLMEmbedder()

        class LocalEmbeddingService(EmbeddingService):
            def get_text_embeddings(self, texts, is_query=False):
                return local_model.embed(texts)

        service = LocalEmbeddingService()
        model_name = EMBEDDER.name
    return service, RAGService(service), model_name


def build_retrievers(service, rag, use_reranker: bool) -> Dict[str, Retriever]:
    systems: Dict[str, Retriever] = {
        "BM25 only": lambda q: rag.retrieve_sparse_chunks(WORKSPACE_ID, q, TOP_K),
        "Dense only": lambda q: service.search_similar_chunks(WORKSPACE_ID, q, TOP_K),
        "Hybrid (RRF)": lambda q: rag.retrieve_hybrid_context(WORKSPACE_ID, q, TOP_K),
    }
    if use_reranker:
        from evaluation.models import CrossEncoderReranker

        reranker = CrossEncoderReranker()
        systems["Hybrid + reranker"] = lambda q: reranker.rerank(
            q,
            rag.retrieve_hybrid_context(WORKSPACE_ID, q, RERANK_CANDIDATES),
            TOP_K,
        )
    return systems


def measure_latency(
    systems: Dict[str, Retriever], questions: List[dict], repeats: int
) -> Dict[str, List[float]]:
    """Milliseconds per query. Order is shuffled so no system gets a warm cache."""
    for retrieve in systems.values():  # warm-up, not recorded
        for q in questions[:5]:
            retrieve(q["question"])

    jobs = [(name, q["question"]) for name in systems for q in questions] * repeats
    random.Random(SEED).shuffle(jobs)
    timings: Dict[str, List[float]] = {name: [] for name in systems}
    for name, query in jobs:
        start = time.perf_counter()
        systems[name](query)
        timings[name].append((time.perf_counter() - start) * 1000)
    return timings


def summarize(ranks: List, questions: List[dict], timings: List[float]) -> dict:
    from evaluation.metrics import bootstrap_ci, mrr, percentile, recall_at_k

    hits = [1.0 if r is not None else 0.0 for r in ranks]
    by_style = {}
    for style in ("keyword", "paraphrase"):
        subset = [r for r, q in zip(ranks, questions) if q["style"] == style]
        if subset:
            by_style[style] = {
                "n": len(subset),
                "recall_at_5": recall_at_k(subset, 5),
                "mrr_at_5": mrr(subset),
            }
    return {
        "recall_at_1": recall_at_k(ranks, 1),
        "recall_at_5": recall_at_k(ranks, 5),
        "recall_at_5_ci95": bootstrap_ci(hits, seed=SEED),
        "mrr_at_5": mrr(ranks),
        "latency_p50_ms": percentile(timings, 50),
        "latency_p95_ms": percentile(timings, 95),
        "by_style": by_style,
    }


def compare_to_hybrid(ranks: Dict[str, List]) -> dict:
    """Paired bootstrap: hybrid minus each other system, question by question."""
    from evaluation.metrics import bootstrap_ci

    def recall(r):
        return 1.0 if r is not None else 0.0

    def reciprocal(r):
        return 1.0 / r if r is not None else 0.0

    out = {}
    hybrid = ranks["Hybrid (RRF)"]
    for name, other in ranks.items():
        if name == "Hybrid (RRF)":
            continue
        out[name] = {}
        for metric, score in (("recall_at_5", recall), ("mrr_at_5", reciprocal)):
            diffs = [score(h) - score(o) for h, o in zip(hybrid, other)]
            out[name][metric] = {
                "difference": sum(diffs) / len(diffs),
                "ci95": bootstrap_ci(diffs, seed=SEED),
            }
    return out


def main() -> None:
    args = parse_args()
    from evaluation.corpus_loader import load_chunks
    from evaluation.dataset_loader import (
        find_label_errors,
        is_relevant,
        load_questions,
    )
    from evaluation.metrics import first_relevant_rank
    from evaluation.report import write_reports

    chunks = load_chunks()
    questions = [q for q in load_questions() if q["status"] != "rejected"]
    if args.reviewed_only:
        questions = [q for q in questions if q["status"] == "accepted"]
    if not questions:
        raise SystemExit("No questions to run. Use evaluation.review to accept some.")
    errors = find_label_errors(questions, chunks)
    if errors:
        raise SystemExit("Fix these labels first:\n" + "\n".join(errors))

    service, rag, model_name = build_services(args.embedder)
    print(f"Indexing {sum(map(len, chunks.values()))} chunks with {model_name}...")
    for doc_chunks in chunks.values():
        service.add_document_chunks(WORKSPACE_ID, doc_chunks)
    systems = build_retrievers(service, rag, use_reranker=not args.no_rerank)

    ranks: Dict[str, List] = {}
    rows = []
    for name, retrieve in systems.items():
        ranks[name] = []
        for q in questions:
            results = retrieve(q["question"])
            rank = first_relevant_rank(
                [is_relevant(r["text"], q["evidence"]) for r in results]
            )
            ranks[name].append(rank)
            rows.append(
                {
                    "system": name,
                    "id": q["id"],
                    "style": q["style"],
                    "question": q["question"],
                    "rank": rank or "miss",
                    "top_result": f"{results[0]['metadata']['doc_name']} "
                    f"p{results[0]['metadata']['page']}",
                }
            )

    print(f"Timing {len(questions)} questions x {args.repeats} per system...")
    timings = measure_latency(systems, questions, args.repeats)

    report = {
        "embedder": model_name,
        "questions": len(questions),
        "questions_reviewed_by_human": sum(
            q["status"] == "accepted" for q in questions
        ),
        "documents": len(chunks),
        "chunks": sum(map(len, chunks.values())),
        "top_k": TOP_K,
        "seed": SEED,
        "timed_runs_per_system": len(questions) * args.repeats,
        "python": platform.python_version(),
        "cpu_cores": os.cpu_count(),
        "systems": {
            name: summarize(ranks[name], questions, timings[name]) for name in systems
        },
        "hybrid_minus_other": compare_to_hybrid(ranks),
    }

    out_dir = RESULTS_DIR / args.embedder
    out_dir.mkdir(parents=True, exist_ok=True)
    with open(out_dir / "results.json", "w", encoding="utf-8", newline="\n") as f:
        json.dump(report, f, indent=2)
        f.write("\n")
    with open(out_dir / "per_question.csv", "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    write_reports(report, out_dir, update_readme=args.update_readme)
    print(f"\nSaved to {out_dir}")


if __name__ == "__main__":
    main()
