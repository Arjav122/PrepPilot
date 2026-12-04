# Progress

Read this first in every session, after `CLAUDE.md`.

| Phase | Scope | Status |
|---|---|---|
| 0 | Foundation | Done, `v0.0.0` |
| 1 | Backend core, auth, first deploy | Done, `v0.1.0`; first deploy waits for accounts (issue 9) |
| 2 | Knowledge base, hybrid retrieval | In progress |
| 3 | Resume/JD parsing, match | Not started |
| 4 | Interviewer agent, evaluator | Not started |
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
- [ ] Qdrant collections: dense and BM25 vectors, payload indexes, aliases
- [ ] `scripts/ingest.py`: only changed text is embedded, alias switch, `--rebuild`
- [ ] Retriever: RRF fusion, filters, exclusions, cross-encoder, MMR, cache
- [ ] `eval/retrieval_set.json` draft with 50 queries
- [ ] Model files in the Docker image, memory measured with the reranker loaded
- [ ] Tests, docs, study guide
- [ ] PR with green CI
- [ ] **Owner reviews the notes and questions**

## Next steps

1. Create the Supabase, Qdrant Cloud and Render accounts and deploy `main` (owner, `deployment.md`,
   issue 9). Nothing in Phase 2 to 4 depends on it.
2. Start `phase-2-knowledge-base` from `main`.

## Remember for later phases

- **Phase 4:** LangGraph keeps its checkpoints in its own tables without a `user_id`. Deleting an
  account must also delete the checkpoints of its sessions, and the export should cover them.
- **Phase 5:** only one browser tab may refresh tokens at a time (decision 10). Decide how to send
  email from Render (`deployment.md`).
- **Phase 6:** everyone shares the demo user, so it must not be able to change its password, be
  deleted, or be reset by email.

## Known issues

- **Voice output needs a decision before Phase 6.** See decision 7 in `decisions.md`.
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
