# PrepPilot

**Your AI co-pilot for interview prep.**

[![CI](https://github.com/Arjav122/PrepPilot/actions/workflows/ci.yml/badge.svg)](https://github.com/Arjav122/PrepPilot/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

![Landing page, resume and job match, an interview question, feedback, the report and the dashboard](docs/assets/demo.gif)

*Recorded on a local run with the offline AI provider, so the feedback text is a simple stand-in.*

PrepPilot runs mock interviews grounded in your own resume, the job you are targeting and a curated knowledge
base. An interviewer agent plans the questions, asks follow-ups when an answer is shallow, scores each answer
against a rubric and shows a strong answer that cites the notes it came from, by text or by voice.

**Live: https://preppilot-peach.vercel.app**. Press **Try the demo** to look around with sample data, no
sign-up needed. The free host sleeps when idle, so the first request can take about a minute. The live site
runs the free offline AI provider for now; new accounts can use the AI once I approve them, so nobody can
spend the API budget. The measured numbers below come from the real models.

## Features

- Resume and job description match score with a skill-gap report
- Interviews by text or voice: technical, HR, mixed, project deep-dive and a DSA approach round, with streamed
  questions and follow-ups
- Coding problems explained in words: cost, edge cases and a better way as follow-ups, with its own rubric
- Speaking analytics for voice answers: pace, filler words, pauses and tips, measured without a model
- Better resume bullets for a job, without invented numbers or skills
- Rubric scores, feedback and ideal answers that cite their sources
- A report with scores per question and topic, and what to do next
- A bank of common interview questions with search, answers, notes and a revision list
- Multiple-choice quizzes, with or without a clock; the model can add questions, which are checked twice and
  reviewed
- Daily practice with spaced repetition, and a dashboard with score trend, weak topics and streak
- A demo without an account: every visitor gets private sample data to look around in
- Export or delete everything you stored; usage and cost figures for the admin

## Engineering highlights

- **Hybrid retrieval, measured.** Dense embeddings and BM25 in one Qdrant query, fused with RRF, then MMR for
  variety. On 50 test queries hybrid search finds 91% of the right notes in the top five, against 75% for
  embeddings alone. A cross-encoder reranker lowered recall and added over a second per search, so the
  evaluation turned it off.
- **A stateful agent.** A LangGraph graph (plan, ask, evaluate, decide, finish) that pauses with `interrupt()`
  for each answer and is checkpointed in Postgres, so a refresh or a server restart continues the interview.
- **Model output under control.** Structured output with JSON schemas, user text passed as delimited data,
  scores clamped and follow-up rules in code; resume bullets checked so they never invent skills or numbers.
- **Cost under control.** Every model call logs tokens, cost and latency (about $0.023 per interview), rate
  limits per user and address, and an admin approves each account before it can use the AI.
- **Security basics done properly.** argon2id, short JWTs with single-use rotating refresh tokens and reuse
  detection, ownership checks on every query (another user's row answers 404), a test that walks every route
  as anonymous, other user, owner and admin.
- **Tests that cost nothing.** One provider interface with a deterministic fake: over 450 server tests against
  real Postgres and Qdrant, client tests, and Playwright journeys with automated accessibility checks, all in CI.

## Architecture

```mermaid
flowchart LR
    B[React SPA<br/>Vercel] -- REST + SSE --> A[FastAPI<br/>Render]
    A --> P[(PostgreSQL<br/>Supabase<br/>source of truth)]
    A --> Q[(Qdrant Cloud<br/>dense + BM25)]
    A -.-> R[(Redis<br/>optional)]
    A --> O[OpenAI<br/>or fake provider]
    A --- G[LangGraph agent<br/>checkpoints in Postgres]
```

Routes are thin, services hold the logic, every external call goes through `services/llm.py` or
`services/speech.py`. Postgres keeps all data and the text of the knowledge base; Qdrant is a search index that
can be rebuilt from it. More in [docs/architecture.md](docs/architecture.md).

## Results

Measured on 2026-12-05 with the real OpenAI models (`text-embedding-3-small` and the chat and evaluation
models in `.env.example`) by [`eval/run_eval.py`](eval/run_eval.py). The raw numbers and settings of each run
are in [`eval/results/`](eval/results/), and the whole evaluation cost $0.62.

**Retrieval** on the 50 test queries of `eval/retrieval_set.json`. Each row adds one technique:

| Pipeline | Notes recall@5 | Notes MRR | Questions recall@5 | Questions MRR | Median search |
| --- | --- | --- | --- | --- | --- |
| dense only | 0.75 | 0.68 | 0.77 | 0.56 | 334 ms |
| BM25 only | 0.84 | 0.70 | 0.40 | 0.27 | 20 ms |
| hybrid (RRF) | 0.92 | 0.79 | 0.68 | 0.46 | 323 ms |
| **hybrid + MMR (used by the app)** | **0.91** | **0.78** | **0.68** | **0.46** | **333 ms** |
| hybrid + cross-encoder reranker | 0.90 | 0.79 | 0.52 | 0.42 | 1234 ms |
| hybrid + reranker + MMR | 0.88 | 0.78 | 0.53 | 0.42 | 1315 ms |

The reranker lowered recall and added over a second per search on a laptop CPU, so it is off by default
([decision 56](docs/decisions.md)). The already-asked filter cuts repeated questions across five interviews of
one user from 100% to 12%.

**Interviews**, three complete interviews of six questions each, start to report:

| Measure | Result |
| --- | --- |
| Next question (request, incl. search and model) | 0.99 s average, 1.62 s p95 |
| Feedback on an answer (evaluator) | 6.18 s average, 8.50 s p95 |
| Cost per interview | $0.023, of which $0.022 is the evaluator |
| Cache, same interview cold then warm | 11 embedding calls, then 0 (100% hits) |

**Evaluator consistency:** the same answer scored three times varies by 0.15 points on average (at most 0.4) on
a 1 to 10 scale, over 30 answers from excellent to wrong. Agreement with a human marker is not measured yet:
the 30 answers wait for my marks (`eval/answers_labeled.json`).

**Generated quiz questions:** 150 written on 10 topics and three difficulties; all 150 passed the rule checks
and the second model's check. That second check is done by the same family of models, so a sample of 20 was
reviewed by hand: so far by an AI assistant (20 correct, one with a weak distractor), not yet by me.

## Tech stack

| Layer | Choice |
|---|---|
| API | Python 3.12, FastAPI, SQLAlchemy, Alembic |
| Data | PostgreSQL (source of truth), Qdrant (hybrid search), Redis (optional) |
| AI | OpenAI behind one provider interface, LangGraph; a cross-encoder reranker that the evaluation turned off (decision 56) |
| Web | React, TypeScript, Vite, Tailwind CSS |
| Delivery | Docker Compose, GitHub Actions, Render, Vercel, Supabase |

## Quick start (PowerShell)

Needs Docker Desktop.

```powershell
git clone https://github.com/Arjav122/PrepPilot.git
cd PrepPilot
Copy-Item .env.example .env
docker compose up --build
```

| What | Where |
|---|---|
| **The app** | http://127.0.0.1:5173 |
| API docs | http://127.0.0.1:8000/docs |
| Are all services up? | http://127.0.0.1:8000/ready |
| Qdrant dashboard | http://127.0.0.1:6333/dashboard |
| Mailpit inbox | http://127.0.0.1:8025 |

Add Redis with `docker compose --profile redis up --build`.

To look around without signing up, press **Try the demo** on the first page.

New accounts can look around, but the AI features wait until an admin approves them (decision 57). Make
yourself an admin with one SQL statement (`docs/deployment.md`, step 9), then approve accounts on the admin
page; or put `NEW_USERS_NEED_APPROVAL=false` in `.env` for local use.

Load the knowledge base (notes, questions and quizzes) once the stack is running, and again after editing
anything in `server/knowledge/`:

```powershell
docker compose exec server python -m scripts.ingest
```

After editing the files, run `docker compose up --build` first, because they are part of the image.

## Screenshots

| Setup | Feedback |
|---|---|
| ![Resume, match score and interview presets](docs/assets/setup.png) | ![Scores, feedback and a strong answer](docs/assets/feedback.png) |

| Dashboard | Voice interview |
|---|---|
| ![Streak, score trend and topics](docs/assets/dashboard.png) | ![A question with the microphone button](docs/assets/voice.png) |

| Quiz | Question bank |
|---|---|
| ![An answered question with explanation and note](docs/assets/quiz.png) | ![A revealed answer with key points and notes](docs/assets/questions.png) |

| Interview report | DSA round report |
|---|---|
| ![Score ring, rubric bars, next steps and every question](docs/assets/report.png) | ![DSA rubric, speaking summary and follow-ups](docs/assets/dsa-report.png) |

The pictures show sample data and the offline AI provider, which gives simple canned feedback.

## Project structure

```text
server/   FastAPI app (routes, services, models), Alembic migrations, knowledge base, scripts, tests
client/   React app (features per page, shared UI, generated API client), Playwright journeys
eval/     test sets, run_eval.py and the measured results
docs/     progress, decisions, architecture, database, API, deployment, study guides, interview guide
```

## Decisions

Every choice with real trade-offs is written down in [docs/decisions.md](docs/decisions.md): context, decision,
alternatives and consequences, 57 of them, plus scalability notes. A few worth reading: Qdrant with Postgres as
the source of truth (1), the fake provider (3), a lease instead of a lock while the model works (26), the
reranker turned off by the evaluation (56), approval before the AI (57).

## Testing

Needs [uv](https://docs.astral.sh/uv/). The tests use real Postgres and Qdrant containers and the
fake AI provider, so they cost nothing.

```powershell
docker compose --profile redis up -d postgres qdrant redis
cd server
$env:TEST_REDIS_URL = "redis://127.0.0.1:6379/15"
uv sync
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest --cov
```

The web client needs Node.js 24:

```powershell
cd client
npm install
npm run lint
npm run format:check
npm run types
npm test
npm run build
```

The browser journeys (Playwright) run against the Docker stack with the fake provider: sign-up to
report, daily practice, deleting the account, and an accessibility check (axe) with phone, tablet and
desktop widths on every page they visit. Each run signs up four users that must use the AI at once, so put
`NEW_USERS_NEED_APPROVAL=false` and `RATE_LIMIT_REGISTER=100/hour` in your `.env` first (CI does the same).

```powershell
docker compose up --build -d --wait
docker compose exec server python -m scripts.ingest
cd client
npx playwright install chromium
npm run e2e
```

With Microsoft Edge installed, `$env:E2E_CHANNEL = "msedge"` uses it instead of downloading Chromium.

`npm run dev` starts it with live reload on http://127.0.0.1:5173, after
`docker compose stop client`. After changing a route or schema of the API, update the client's types:

```powershell
cd server; uv run python -m scripts.export_openapi; cd ../client; npm run api
```

If the clone is inside a OneDrive folder, keep the virtual environment outside it so OneDrive
does not sync thousands of files. Run this once, then open a new terminal:

```powershell
[Environment]::SetEnvironmentVariable("UV_PROJECT_ENVIRONMENT", "$HOME\.venvs\preppilot", "User")
```

That setting applies to every uv project of your Windows user; if you have others, set
`$env:UV_PROJECT_ENVIRONMENT` in the terminal instead.

## Known limitations

- The free host sleeps; the first request after a quiet time takes about a minute.
- The live site runs the offline AI provider until I switch it to the real model.
- Agreement of the evaluator with a human marker is not measured yet (the 30 answers wait for my marks).
- The retrieval test set was drafted by the same author as the notes, so it may favour their wording.
- No email from the live site yet, so password reset and "someone is waiting for approval" do not send mail.
- Qdrant Cloud's free cluster is suspended after a week without use and deleted after four; the index can be
  rebuilt from Postgres with `scripts/ingest.py`.

## Future work

Code execution for the DSA round, video interviews, Google sign-in, more languages, a job queue for
transcription and quiz writing, and a host that does not sleep.

## Documentation

- [Progress](docs/PROGRESS.md), [decisions](docs/decisions.md), [interview guide](docs/INTERVIEW_GUIDE.md)
- [Architecture](docs/architecture.md), [database](docs/database.md), [API](docs/api.md)
- [Deployment](docs/deployment.md)
- [Study guides](docs/learn/)

## Acknowledgements

Built with AI-assisted development tools (Claude Code); design decisions, reviews and testing by me.

## License

[MIT](LICENSE)
