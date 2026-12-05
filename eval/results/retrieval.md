| Retrieval | Notes recall@5 | Notes MRR | Questions recall@5 | Questions MRR | Latency ms (median / p95) |
| --- | --- | --- | --- | --- | --- |
| dense only | 0.75 | 0.677 | 0.765 | 0.559 | 334 / 467 |
| BM25 only | 0.84 | 0.702 | 0.398 | 0.266 | 20 / 23 |
| hybrid (RRF) | 0.92 | 0.792 | 0.684 | 0.459 | 323 / 350 |
| hybrid + MMR (the app's default) | 0.91 | 0.782 | 0.684 | 0.458 | 333 / 450 |
| hybrid + rerank | 0.9 | 0.789 | 0.52 | 0.416 | 1234 / 1398 |
| hybrid + rerank + MMR | 0.88 | 0.779 | 0.531 | 0.424 | 1315 / 1714 |

Reranker alone: 1310 ms median, 3157 ms p95 for 30 passages per query.

| Questions repeated across 5 interviews | Repeat rate |
| --- | --- |
| with the already-asked filter | 12% |
| without it | 100% |

Measured 2026-12-05, openai provider, commit d0c18a1.
