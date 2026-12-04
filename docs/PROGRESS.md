# Progress

Read this first in every session, after `CLAUDE.md`.

| Phase | Scope | Status |
|---|---|---|
| 0 | Foundation | In review (not merged) |
| 1 | Backend core, auth, first deploy | Not started |
| 2 | Knowledge base, hybrid retrieval | Not started |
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
- [ ] `docker compose up` checked on the laptop (blocked, see below)
- [ ] GitHub hygiene: description, topics, milestones, issues (needs `gh`)
- [ ] PR opened, merged and tagged `v0.0.0` (needs `gh`)

## Next steps

1. Install GitHub CLI and run `gh auth login` (owner).
2. Get Docker Desktop starting again (owner).
3. Run `docker compose up --build --wait` on the laptop and check `/health`.
4. Set the repo description and topics; create milestones and issues; open the Phase 0 PR.
5. When CI is green, squash-merge, tag `v0.0.0`, and start `phase-1-backend-core` from `main`.

## Known issues

- **Docker Desktop does not start on the laptop.** It stops on a stale socket file,
  `%LOCALAPPDATA%\Docker\run\dockerInference`. The stack has been checked only in CI.
- **Voice output needs a decision before Phase 6.** See decision 7 in `decisions.md`.

## Run locally (PowerShell)

```powershell
Copy-Item .env.example .env
docker compose up --build
```

```powershell
cd server
uv sync
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest
```
