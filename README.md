# PrepPilot

**Your AI co-pilot for interview prep.**

[![CI](https://github.com/Arjav122/PrepPilot/actions/workflows/ci.yml/badge.svg)](https://github.com/Arjav122/PrepPilot/actions/workflows/ci.yml)

PrepPilot runs mock interviews grounded in your own resume, the job description you are
targeting, and a curated knowledge base. An interviewer agent asks questions, follows up on
shallow answers, scores each answer against a rubric and shows an ideal answer with citations.

**Live: https://preppilot-peach.vercel.app** (free hosting: after a quiet time the first request takes
about a minute)

> **Status: under construction.** The journey from sign-up to the interview report works, online and on
> your own computer. The live site still runs with the offline stand-in for the language model, so its
> questions and scores are simple. The rest is built phase by phase, see
> [docs/PROGRESS.md](docs/PROGRESS.md).

## Features

Working today:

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
- A demo without an account: every visitor gets private sample data
- Export or delete everything you stored; usage and cost figures for the admin

| Setup | Feedback |
|---|---|
| ![Resume, match score and interview presets](docs/assets/setup.png) | ![Scores, feedback and a strong answer](docs/assets/feedback.png) |

| Dashboard | Voice interview |
|---|---|
| ![Streak, score trend and topics](docs/assets/dashboard.png) | ![A question with the microphone button](docs/assets/voice.png) |

| Quiz | Question bank |
|---|---|
| ![An answered question with explanation and note](docs/assets/quiz.png) | ![A revealed answer with key points and notes](docs/assets/questions.png) |

The pictures show sample data and the offline AI provider, which gives simple canned feedback.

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

Load the knowledge base (notes, questions and quizzes) once the stack is running, and again after editing
anything in `server/knowledge/`:

```powershell
docker compose exec server python -m scripts.ingest
```

After editing the files, run `docker compose up --build` first, because they are part of the image.

### Run the checks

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
desktop widths on every page they visit. Each run signs up four users, and the API allows five sign-ups
an hour from one address, so restart the server between runs (`docker compose restart server`).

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

## Results

TBD (measured in Phase 8). No number appears here until it comes from a real run.

## Documentation

- [Progress](docs/PROGRESS.md)
- [Architecture](docs/architecture.md), [database](docs/database.md), [API](docs/api.md)
- [Deployment](docs/deployment.md)
- [Decisions](docs/decisions.md)
- [Study guides](docs/learn/)

## Acknowledgements

Built with AI-assisted development tools (Claude Code); design decisions, reviews and testing by me.

## License

[MIT](LICENSE)
