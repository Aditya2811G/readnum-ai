# Retrieval evaluation results

| Method | Recall@1 | Recall@5 (95% CI) | MRR@5 | p50 latency | p95 latency |
|---|---|---|---|---|---|
| BM25 only | 0.350 | 0.533 (0.40-0.67) | 0.421 | 166.1 ms | 324.4 ms |
| Dense only | 0.433 | 0.583 (0.45-0.70) | 0.494 | 52.0 ms | 121.3 ms |
| Hybrid (RRF) | 0.400 | 0.667 (0.55-0.78) | 0.512 | 239.8 ms | 422.3 ms |
| Hybrid + reranker | 0.567 | 0.733 (0.62-0.85) | 0.633 | 1767.6 ms | 2943.5 ms |

60 questions, 4 documents, 660 chunks. Dense embeddings: `all-MiniLM-L6-v2`. Latency: 180 timed queries per method on a 12-core CPU. All 60 questions were reviewed by a person.

![Retrieval quality and latency by method](chart.png)

| Recall@5 by question style | Keyword (n=24) | Paraphrase (n=36) |
|---|---|---|
| BM25 only | 0.875 | 0.306 |
| Dense only | 0.833 | 0.417 |
| Hybrid (RRF) | 0.958 | 0.472 |
| Hybrid + reranker | 0.958 | 0.583 |

| Hybrid (RRF) compared with | Recall@5 difference (95% CI) | MRR@5 difference (95% CI) |
|---|---|---|
| BM25 only | +0.133 (+0.03 to +0.23) | +0.091 (+0.01 to +0.17) |
| Dense only | +0.083 (+0.02 to +0.17) | +0.018 (-0.04 to +0.08) |
| Hybrid + reranker | -0.067 (-0.15 to +0.00) | -0.121 (-0.19 to -0.06) |
