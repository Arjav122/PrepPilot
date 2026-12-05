| Model call | Calls | Avg ms | p95 ms | Tokens / interview | Cost / interview |
| --- | --- | --- | --- | --- | --- |
| ask | 18 | 744 | 1167 | 2111 | $0.0003 |
| evaluate | 18 | 6023 | 8276 | 12304 | $0.0223 |
| parse_job | 3 | 1021 | 1235 | 370 | $0.0001 |
| parse_resume | 3 | 2902 | 4414 | 827 | $0.0002 |
| retrieval | 11 | 292 | 314 | 59 | $0.0000 |

3 interviews of 6 questions, 6.0 answers each with follow-ups. Next question: 0.99 s avg, 1.62 s p95. Answer feedback: 6.18 s avg, 8.5 s p95. Cost per interview $0.0229 ($0.0226 without reading the resume and job).

Measured 2026-12-05, openai provider, commit d0c18a1.
