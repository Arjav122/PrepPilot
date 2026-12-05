# Phase 8: Evaluation

## What we built

```text
eval/retrieval_set.json   50 questions a user might type, each with the notes and bank questions that answer it
eval/answers_labeled.json 30 answers from excellent to wrong, each with the owner's mark from 1 to 10
eval/run_eval.py          four parts: retrieval, scoring, interviews (speed, cost, cache), quiz
eval/results/             what each run measured, as JSON, and the tables for the README
```

Every number in the README comes from `eval/results/`, and each file names the date, commit, provider and
models it ran with.

## How to run it

The evaluation runs on the laptop against the Docker stack. The real model is switched on only for these
commands, never in `.env`, so the stack itself stays on the fake provider.

```powershell
docker compose up -d
cd server
$env:LLM_PROVIDER = "openai"
uv run python -m scripts.ingest                 # embeds the notes with the real model (vectors of two models cannot be mixed)
uv run python ../eval/run_eval.py all           # about $0.70 at the prices in .env.example
uv run python ../eval/run_eval.py scoring --marks-only   # after new marks: no model calls
Remove-Item Env:LLM_PROVIDER
uv run python -m scripts.ingest                 # back to the fake vectors for local development
```

Without `LLM_PROVIDER=openai` the same script runs on the fake provider for free. That checks that the script
works, and the results go to `eval/results/offline/`, which git ignores, so fake numbers never reach the
README.

## Key concepts

**Recall@5 and MRR.** For each test question we wrote down which notes answer it. Recall@5 is the share
of those notes that appear in the first five results. MRR (mean reciprocal rank) looks at the first
correct result: 1 if it is first, 1/2 if second, 0 if none is in the list, averaged over all questions.
Recall says "did we find it", MRR says "how high up".

**An ablation.** Each line of the retrieval table adds one technique to the line before: dense only, BM25
only, both fused with RRF, then the cross-encoder, then MMR. If a line is not better than the one before,
the technique does not earn its cost. The brief says to keep a technique only if the evaluation shows it
helps.

**Why MMR can lower recall.** MMR picks the next result for being relevant *and* different from those already
chosen. When two notes both answer a question and are similar to each other, MMR may replace the second with
something different. That costs recall on this test and gives the interviewer more varied material. The
test measures the cost; whether variety is worth it is a judgement.

**Spearman correlation and MAE.** Spearman compares the order: do the answers the owner marked higher also get
higher scores from the evaluator? 1 is the same order, 0 no relation. It does not care if the evaluator is
two points stricter throughout. MAE (mean absolute error) does: the average distance between the two scores
in points. Together they say whether the evaluator ranks well and whether its scale matches a person's.

**Consistency.** The same answer is scored three times. The standard deviation of those scores shows how much
the score depends on chance. A low temperature and a fixed rubric keep it small.

**Median and p95.** The median is the typical request. The 95th percentile is the slowest of twenty, which is
what users remember. Averages hide slow outliers, so both are reported.

**Cold and warm.** The same interview runs twice with an empty cache and then a filled one. The difference shows
which calls the cache saves (embeddings and search results). Model answers are never cached, because every
answer is different, so the saving is in calls and milliseconds, not in the expensive part.

**Measuring cost from `usage_logs`.** Every model call already writes its tokens, cost and latency to
`usage_logs`. Each simulated interview runs as a new user, so its rows can be summed exactly.

## Files to read, in order

1. `eval/run_eval.py`: the metric functions at the top, then one part after the other
2. `server/tests/test_eval.py`: the metrics on small cases worked out by hand
3. `eval/retrieval_set.json` and `eval/answers_labeled.json`
4. `eval/results/*.md`, then the Results section of the README
