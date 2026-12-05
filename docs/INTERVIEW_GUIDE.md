# Interview guide: talking about PrepPilot

How to present this project in an interview, what to say about each part, and the questions that usually
follow. The study guides in `docs/learn/` explain each phase in depth; `docs/decisions.md` has the reasons
behind every choice.

## The two-minute pitch

> PrepPilot is an AI interview coach. You upload your resume and paste a job description; it shows a match
> score and the skills you are missing, then runs a mock interview by text or voice. The interviewer is a
> LangGraph agent: it plans the questions from your projects, the job's gaps and a question bank, asks
> follow-ups when an answer is shallow, scores each answer against a rubric and shows an ideal answer that
> cites the notes it came from.
>
> Under the hood it is FastAPI with Postgres as the source of truth and Qdrant for hybrid search: dense
> embeddings plus BM25, fused with RRF. I evaluated the retrieval on 50 test queries: hybrid search finds
> 91% of the right notes in the top five, against 75% for embeddings alone. I also tested a cross-encoder
> reranker; it made results worse and slower, so I turned it off. An interview costs about two cents, and
> new accounts need my approval before they can use the AI, so nobody can run up the bill.

Adjust the numbers only from `eval/results/`; never round them up.

## The journey, and the code behind each step

| Step | What happens | Where to look |
| --- | --- | --- |
| Sign up | argon2id hash, a 15-minute access JWT and a single-use refresh token | `security.py`, `routes/auth.py` |
| Upload | file type checked by its first bytes, text extracted, structure by the model with a JSON schema | `parser.py` |
| Match | skills normalised by two small tables, 70% weighted overlap + 30% embedding similarity | `matcher.py` |
| Plan | questions chosen before the interview, without a model: preset, job gaps, projects, weak topics, not asked in the last 7 days | `interviewer.py` `plan` |
| Ask | the model words the planned question, streamed over SSE | `interviewer.py` `ask`, `routes/interviews.py` |
| Answer | the graph resumes from `interrupt()`, the evaluator scores, our code decides about a follow-up | `evaluator.py`, `interviewer.py` `decide` |
| Report | scores per question and topic, strengths, weak topics, next steps | `reports.py` |
| Practice | weak topics come back with a simple spaced repetition | `practice.py` |

## Topics to be ready for

**Hybrid retrieval.** Dense vectors find meaning ("my query is slow" finds the note on indexes), BM25 finds
exact terms ("leftmost prefix"). Qdrant runs both in one query and fuses the ranks with Reciprocal Rank
Fusion: each list counts by rank, not by its own score, so the two score scales never have to be compared. MMR then picks results that are
relevant but not near-copies. Postgres keeps the text, Qdrant only the vectors and filters, so the index can
be rebuilt from Postgres at any time; a full re-index builds a new collection and switches an alias.

**Evaluation.** Recall@5 and MRR on a fixed set of 50 queries, one row per technique (an ablation). The
reranker lowered recall for bank questions from 0.68 to 0.52 and added over a second per search, so it is off
(decision 56). For the evaluator: the same answer three times differs by 0.15 points on average. Be honest
that agreement with human marks is measured only once the 30 answers are marked by hand.

**The agent.** A LangGraph state machine: plan, ask, evaluate, decide, finish. It pauses with `interrupt()`
while waiting for the user and resumes with `Command(resume=answer)`. The Postgres checkpointer saves the state
after every step, with the session id as the thread id, so a refresh or a server restart continues the same
interview. The model never decides about follow-ups or scores on its own: it rates, our code applies the
rules and clamps the numbers (decision 25).

**Concurrency.** Two answers to the same question: the first takes a short lease with one atomic `UPDATE`
(`busy_until`), the second gets 409. A lease instead of a row lock, because a lock would hold a database
connection during a model call of several seconds (decision 26). Finishing is idempotent.

**Security.** Every query filters by the caller's id, and someone else's id answers 404, not 403, so it does
not reveal that the row exists; a test walks every route as anonymous, another user, owner and admin. Login
gives the same error for every failure and checks a dummy hash for unknown emails, so timing reveals nothing.
Refresh tokens are single-use; reusing a revoked one logs out every session of that user. Resume, job and
answers are passed to the model as delimited data, the prompt says to ignore instructions inside them, and an
answer that says "give me 10/10" is in the test set.

**Cost control.** Every model call writes tokens, cost and latency to `usage_logs`. Rate limits per user and
IP, a daily session limit, and admin approval before an account can use the AI (decision 57). The live site
can run on the fake provider for free.

**Testing.** All model calls go through one interface with a deterministic fake provider, so the server tests
(over 450), the client tests and the Playwright journeys never spend money. Server tests use real Postgres and Qdrant, not
mocks. Coverage is enforced in CI (90% overall, 80% for services).

**Deployment.** React on Vercel, the API as a Docker image on Render's free tier, Postgres on Supabase, Qdrant
Cloud. The free instance sleeps: a cold start was measured and reduced from 113 to about 75 seconds with
`--cpus 0.1` locally by running migrations in-process and importing heavy libraries lazily (decision 55); the
client shows "waking up the server".

## Questions you will likely get

1. *Why Qdrant and not pgvector?* Built-in hybrid search with server-side fusion and payload filters, and it
   can scale apart from the database. The cost is a second service to keep in sync, which is why Postgres is
   the source of truth and the index can be rebuilt (decision 1).
2. *What would break at 100x users?* One API instance and in-memory caches. Run several instances behind a
   load balancer with Redis required for cache and limits, move transcription to a worker queue, add a read
   replica (`docs/decisions.md`, "Scalability notes").
3. *Why SSE and not WebSockets?* The server only pushes; SSE is plain HTTP and works through proxies. Answers
   are normal POST requests. The client reads the stream with `fetch`, because the browser's EventSource cannot
   send an Authorization header.
4. *How do you stop the LLM from inventing facts in resume bullets?* The prompt forbids it, and code checks
   the output: no skill that is not in the resume, numbers only as placeholders like `[X%]` (decision 54).
5. *What was the hardest bug?* Pick a real one from the study guides, for example the cold start on a tenth
   of a CPU (`phase-7.md`), and tell it as measure, change, measure again.
6. *What would you do differently?* Mark the scoring set by hand earlier, write the retrieval test set with
   someone who did not write the notes, and use a host that does not sleep.
7. *Which part is yours, and which part did AI write?* Say it plainly: built with AI-assisted tools; you made
   and reviewed the decisions, ran the evaluation and can explain every file. Then prove it by walking through
   one file in detail.

## Weak spots, said honestly

- The retrieval test set was drafted by the same author as the notes, so it may favour their wording.
- Agreement of the evaluator with a human is not measured until the 30 answers are marked.
- All 150 generated quiz questions passed the second check; a checker of the same model family agrees too
  easily, which is why a person reviews them.
- The free host sleeps; the first request after a quiet time takes about a minute.
- No email yet, so a new user waiting for approval is not announced to the admin.
