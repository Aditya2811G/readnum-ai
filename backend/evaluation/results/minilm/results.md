# Retrieval evaluation results

| Method | Recall@1 | Recall@5 (95% CI) | MRR@5 | p50 latency | p95 latency |
|---|---|---|---|---|---|
| BM25 only | 0.356 | 0.542 (0.41-0.66) | 0.429 | 170.4 ms | 276.0 ms |
| Dense only | 0.441 | 0.593 (0.46-0.71) | 0.503 | 39.8 ms | 104.8 ms |
| Hybrid (RRF) | 0.407 | 0.678 (0.56-0.80) | 0.521 | 267.0 ms | 387.6 ms |
| Hybrid + reranker | 0.559 | 0.729 (0.61-0.83) | 0.627 | 1663.9 ms | 2363.3 ms |

59 questions, 4 documents, 660 chunks. Dense embeddings: `all-MiniLM-L6-v2`. Latency: 177 timed queries per method on a 12-core CPU. All 59 questions were reviewed by a person.

![Retrieval quality and latency by method](chart.png)

| Recall@5 by question style | Keyword (n=24) | Paraphrase (n=35) |
|---|---|---|
| BM25 only | 0.875 | 0.314 |
| Dense only | 0.833 | 0.429 |
| Hybrid (RRF) | 0.958 | 0.486 |
| Hybrid + reranker | 0.958 | 0.571 |

| Hybrid (RRF) compared with | Recall@5 difference (95% CI) | MRR@5 difference (95% CI) |
|---|---|---|
| BM25 only | +0.136 (+0.05 to +0.24) | +0.093 (+0.01 to +0.18) |
| Dense only | +0.085 (+0.02 to +0.17) | +0.018 (-0.05 to +0.08) |
| Hybrid + reranker | -0.051 (-0.12 to +0.02) | -0.106 (-0.17 to -0.05) |
