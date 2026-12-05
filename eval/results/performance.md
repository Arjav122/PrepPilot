| Model call | Calls | Avg ms | p95 ms | Tokens / interview | Cost / interview |
| --- | --- | --- | --- | --- | --- |
| ask | 19 | 865 | 2860 | 2449 | $0.0003 |
| evaluate | 19 | 5446 | 7778 | 12725 | $0.0225 |
| parse_job | 3 | 794 | 930 | 354 | $0.0001 |
| parse_resume | 3 | 1949 | 2322 | 779 | $0.0002 |
| retrieval | 11 | 413 | 1215 | 61 | $0.0000 |

3 interviews of 6 questions, 6.3 answers each with follow-ups. Next question: 1.46 s avg, 3.0 s p95. Answer feedback: 5.61 s avg, 7.92 s p95. Cost per interview $0.0230 ($0.0228 without reading the resume and job).

Measured 2026-12-05, openai provider, commit fe8acab.
