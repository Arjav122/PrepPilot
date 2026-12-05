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

## What the numbers said

- Hybrid search beat each half alone for notes (recall@5 0.92 against 0.75 dense and 0.84 BM25).
- For bank questions, dense alone was best (0.77) and BM25 weak (0.40): the questions are short and phrased
  differently from what users type, so exact words help little. Hybrid still reached 0.68.
- The cross-encoder reranker made things worse (questions 0.68 to 0.52) and slower (over a second per
  search), so it is now off by default (decision 56). Measuring this was the point of the phase.
- The evaluator gives almost the same score three times in a row (0.15 points apart on average).
- One interview costs about $0.023, nearly all of it the evaluator.
- All 150 generated quiz questions passed the second model's check, which says more about the checker than
  about the questions; the sample review is what counts.

## Rejected alternatives

- **Generating test queries during each run.** The 50 queries and the notes that answer them were drafted once
  in Phase 2 (with the AI assistant, from the notes) and kept fixed, so every version of the pipeline is
  measured on the same set. Its weakness: the same author wrote the notes and the queries (question 10).
- **Using the evaluator's own scores as the truth.** Consistency is not correctness. Only a person's marks can
  show whether the scores mean anything, which is why that number stays "not measured" until the marks exist.
- **Marking the 30 answers by an AI assistant.** It had already seen the evaluator's scores, and the README would
  then claim agreement with a person. The quiz sample was reviewed by an AI before any scores were known, and is
  labelled as such.
- **Timing calls a second time in the script.** `usage_logs` already records tokens, cost and latency of every
  call, so each simulated interview runs as its own user and its rows are summed.
- **Keeping the reranker because it is a well-known technique.** The measurements disagreed.

## Interview questions

1. *How do you know your retrieval works?* A fixed set of 50 queries with the notes that answer them,
   Recall@5 and MRR for each version of the pipeline. Hybrid found 92% of the right notes in the top five.
2. *What is the difference between recall@5 and MRR?* Recall: how many of the right items are in the top five.
   MRR: how high the first right item is, 1/rank, averaged.
3. *Your reranker made results worse. Why could that be?* It was trained on web search passages, not short
   interview questions with key points; and our first stage was already good, so there was little to fix and
   room to break. Measured, so it is off by default.
4. *How do you evaluate an LLM grader?* Consistency (same answer several times), agreement with human marks
   (Spearman for order, MAE for scale), and attacks such as an answer that tells it to give 10/10.
5. *Why Spearman and not Pearson?* Marks are ordinal; Spearman compares the order and ignores a constant offset
   or a non-linear scale.
6. *Why report p95 and not only the average?* The slow requests are the ones users notice; an average hides
   them.
7. *What does one interview cost, and how do you know?* About $0.023, summed from `usage_logs` over three
   simulated interviews; each model call logs its tokens and the price per token.
8. *Did the cache help?* It removed every embedding call in the second run of the same interview. Latency barely
   changed, because the expensive part, the evaluator, is never cached.
9. *How do you keep fake numbers out of the README?* Runs with the fake provider write to an ignored folder, and
   every result file records the provider, models, date and commit.
10. *What would you measure next?* Agreement with human marks, and a larger retrieval set written by someone
    else than the author of the notes.

## Exercise

Run `uv run python ../eval/run_eval.py retrieval` with the fake provider and compare the table with the real one
in `eval/results/retrieval.md`. Then remove BM25 from the hybrid search for questions only (dense for questions,
hybrid for notes), run it with the real provider, and decide from the numbers whether to keep the change.

## Added after the evaluation: sign-up approval

The numbers above put a price on every interview, and anyone can sign up on the live site. So a new account
can now sign in and look around, but every route that calls a model needs an admin's approval first
(decision 57).

- **One dependency, many routes.** `require_ai_access` in `deps.py` runs before the route, like
  `require_admin`. Routes list it in `dependencies=AI`, so the rule is visible where the route is declared.
- **Checked on every request.** `current_user` loads the user from the database each time, so approving or
  removing access works at once, without a new login or a token change.
- **A property, not a role.** `User.can_use_ai` combines role, approval and demo status in one place, and the
  client gets it from `/users/me` to show the "waiting for approval" notice.
- **Migration with a backfill.** `0005` adds the column with `false` as the default and approves the accounts
  that existed before, so nobody loses access by surprise.

Files: `server/app/deps.py` (`require_ai_access`), `server/app/routes/admin.py` (`/admin/users`),
`server/alembic/versions/0005_user_approval.py`, `server/tests/test_approval.py`,
`client/src/features/admin/access.tsx`.

*Interview question: how do you stop strangers from running up your API bill?* Approval per account for the
routes that cost money, checked on the server for every request; rate limits per account; a spending limit at
the provider as the last line.
