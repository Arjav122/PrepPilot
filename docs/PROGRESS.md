# Progress

Read this first in every session, after `CLAUDE.md`.

| Phase | Scope | Status |
|---|---|---|
| 0 | Foundation | Done, `v0.0.0` |
| 1 | Backend core, auth, first deploy | Done, `v0.1.0`; first deploy waits for accounts (issue 9) |
| 2 | Knowledge base, hybrid retrieval | Done, `v0.2.0` |
| 3 | Resume/JD parsing, match | Done, `v0.3.0` |
| 4 | Interviewer agent, evaluator | In progress |
| 5 | Frontend core, MVP deploy | Not started |
| 6 | Voice, practice, dashboard, settings, admin | Not started |
| 6.5 | Important questions, quizzes | Not started |
| 6.6 | DSA round, speaking analytics, resume bullets | Not started |
| 7 | Hardening, e2e | Not started |
| 8 | Evaluation | Not started |
| 9 | Production deployment, polish | Not started |

## Phase 0: Foundation

- [x] Licence, `.gitignore`, `.gitattributes`, `.editorconfig`, documented `.env.example`
- [x] `docker-compose.yml`: postgres, qdrant, mailpit, server, redis behind a profile
- [x] Minimal API with `/health`, tests, and a multi-stage non-root image
- [x] CI: server checks, full Docker stack, gitleaks over the whole history
- [x] PR template, README skeleton, first decisions, study guide
- [x] CI green on the branch (server checks, full Docker stack, secret scan)
- [x] `docker compose --profile redis up --build --wait` checked on the laptop: all five services healthy
- [x] GitHub hygiene: description, topics, milestones, issues
- [x] PR opened, merged and tagged `v0.0.0`

## Phase 1: Backend core, auth, system basics

- [x] Settings from env, refusing a weak JWT secret in production
- [x] All tables, constraints and indexes; first migration; test that models and migrations match
- [x] Passwords (argon2id), access tokens, single-use refresh tokens, reset links
- [x] Request id, JSON logs, security headers, body size limit, plain 500s
- [x] Rate limits for login, register, forgotten password and password change
- [x] `/health`, `/ready`, auth routes, users routes (profile, password, export, delete)
- [x] Provider interface for chat, streaming and embeddings (fake and OpenAI), usage and cost logging
- [x] Cache with Redis and memory backends
- [x] Access matrix: a route that is not listed in `test_access.py` fails the tests
- [x] Docs, study guide, deployment steps
- [x] Checked in Docker: register, profile, reset email in Mailpit, delete
- [x] CI green on the branch (87 tests, 97% coverage of `app/` in the local run)
- [ ] First deploy of API and database (needs accounts, see `deployment.md`)
- [x] PR, merge, tag `v0.1.0`

Not done in this phase, on purpose:

- `services/speech.py` moves to Phase 6, where the voice routes use it (decision 7 is still open).
- The OpenAI code was tested against a fake HTTP server, not the real API. It needs one real call
  once a key is in `.env`.

## Phase 2: Knowledge base, hybrid retrieval

- [x] Ten topic notes, 80 questions, five interview presets
- [x] Qdrant collections: dense and BM25 vectors, payload indexes, aliases
- [x] `scripts/ingest.py`: only changed text is embedded, alias switch, `--rebuild`
- [x] Retriever: RRF fusion, filters, exclusions, cross-encoder, MMR, cache
- [x] `eval/retrieval_set.json` draft with 50 queries
- [x] Model files in the Docker image, memory measured with the reranker loaded
- [x] Tests, docs, study guide
- [x] PR with green CI, merge, tag `v0.2.0`
- [x] Owner approved the notes and questions (2026-12-04)

Not done in this phase, on purpose:

- The index holds vectors of the fake provider. Real embeddings need one ingest with
  `LLM_PROVIDER=openai`, after the owner agrees to the cost (well under one cent).
- `eval/run_eval.py` comes in Phase 8. No search quality numbers are published before that.

## Phase 3: Resume and JD parsing, match

- [x] `parser.py`: PDF and DOCX by content, limits, text to structured data
- [x] `matcher.py`: skill names, score, gaps, focus summary
- [x] Routes for resumes, jobs and matches; every query limited to the owner; rate limit on paid work
- [x] Tests: hostile files, injection text, ownership, matching rules, double requests
- [x] A sample resume and job description checked end to end in Docker
- [x] Docs, study guide, PR with green CI

Not verified in this phase: the prompts have never run on the real model. The tests use the fake
provider. One real resume and job description should be parsed before Phase 4 relies on them.

## Phase 4: Interviewer agent, evaluator

- [ ] Migration: LangGraph's tables, a trigger that deletes them with their interview, new columns
- [ ] `evaluator.py`: rubric, clamped scores, ideal answer with citations, topic mastery
- [ ] `reports.py`: session report from the stored turns
- [ ] `interviewer.py`: plan, ask, wait, evaluate, decide, finish; state saved in Postgres
- [ ] Routes: presets, create, list, read, stream (SSE), answer, hint, skip, finish, report
- [ ] Tests: follow-up rules, restart in the middle, failed model calls, double answers, injection
- [ ] A full interview over HTTP in Docker, including a server restart
- [ ] Docs, study guide, PR with green CI

## Next steps

1. Start `phase-4-interviewer-agent` from `main`.
2. **Owner:** allow small real OpenAI runs (well under one cent each): one ingest with real embeddings,
   and one resume and job description through the real parser.
3. **Owner:** create the Supabase, Qdrant Cloud and Render accounts (`deployment.md`, issue 9). Nothing
   in Phase 4 depends on it.

## Remember for later phases

- **Phase 4:** LangGraph keeps its checkpoints in its own tables without a `user_id`. Deleting an
  account must also delete the checkpoints of its sessions, and the export should cover them.
- **Phase 4:** pass `recent_source_ids` to `search_questions` as `exclude`, so questions do not repeat.
- **Phase 4:** use `llm.as_data` and `llm.DATA_RULE` for answers too, and end the transaction before
  every model call.
- **Phase 5:** only one browser tab may refresh tokens at a time (decision 10). Decide how to send
  email from Render (`deployment.md`).
- **Phase 6:** everyone shares the demo user, so it must not be able to change its password, be
  deleted, or be reset by email.

## Known issues

- **Voice output needs a decision before Phase 6.** See decision 7 in `decisions.md`.
- **Cold start is slow on a small host.** With 0.1 CPU and 512 MB, like Render's free tier, the API took
  47 seconds to start in Docker. Phase 7 should look at what is imported.
- **The API does not run directly on Windows**, because psycopg's async mode does not support the
  event loop uvicorn uses there. Run it in Docker. The tests do run on Windows.

## Run locally (PowerShell)

```powershell
Copy-Item .env.example .env
docker compose up --build
```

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

The search tests create many Qdrant collections, which is slow on a Docker volume under Windows (over
two minutes). A second Qdrant that keeps its data in memory makes the whole suite take about half a
minute:

```powershell
docker run -d --rm --name preppilot-test-qdrant --tmpfs /qdrant/storage -p 127.0.0.1:6335:6333 qdrant/qdrant:v1.20.3
```

```powershell
$env:TEST_QDRANT_URL = "http://127.0.0.1:6335"
```
