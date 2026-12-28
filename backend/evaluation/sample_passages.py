"""
Print a seeded random sample of corpus chunks to write test questions from.

Sampling (instead of hand-picking) stops the author from choosing only passages
that are easy to search for. Usage: python -m evaluation.sample_passages
"""

import argparse
import random

from evaluation.corpus_loader import load_chunks


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--per-doc", type=int, default=26)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    rng = random.Random(args.seed)
    for doc_name, chunks in load_chunks().items():
        for idx in sorted(rng.sample(range(len(chunks)), args.per_doc)):
            chunk = chunks[idx]
            print(f"\n### {doc_name} | page {chunk['page']} | chunk {idx}")
            print(chunk["text"])


if __name__ == "__main__":
    main()
