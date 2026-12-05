| Retrieval | Notes recall@5 | Notes MRR | Questions recall@5 | Questions MRR | Latency ms (median / p95) |
| --- | --- | --- | --- | --- | --- |
| dense only | 0.75 | 0.677 | 0.765 | 0.559 | 348 / 385 |
| BM25 only | 0.84 | 0.702 | 0.398 | 0.269 | 20 / 23 |
| hybrid (RRF) | 0.92 | 0.772 | 0.684 | 0.459 | 314 / 345 |
| hybrid + rerank | 0.9 | 0.789 | 0.52 | 0.416 | 1607 / 1743 |
| hybrid + rerank + MMR | 0.88 | 0.779 | 0.531 | 0.424 | 1608 / 1791 |

Reranker alone: 1070 ms median, 1580 ms p95 for 30 passages per query.

| Questions repeated across 5 interviews | Repeat rate |
| --- | --- |
| with the already-asked filter | 12% |
| without it | 100% |

Measured 2026-12-05, openai provider, commit fe8acab.
