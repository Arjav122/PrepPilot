# Progress

Read this first in every session, after `CLAUDE.md`.

| Phase | Scope | Status |
|---|---|---|
| 0 | Foundation | Done, `v0.0.0` |
| 1 | Backend core, auth, first deploy | Done, `v0.1.0` |
| 2 | Knowledge base, hybrid retrieval | Done, `v0.2.0` |
| 3 | Resume/JD parsing, match | Done, `v0.3.0` |
| 4 | Interviewer agent, evaluator | Done, `v0.4.0` |
| 5 | Frontend core, MVP deploy | Done, `v0.5.0`; live since 2026-12-04 at https://preppilot-peach.vercel.app |
| 6 | Voice, practice, dashboard, settings, admin | Done, `v0.6.0` |
| 6.5 | Important questions, quizzes | Done, `v0.6.5` |
| 6.6 | DSA round, speaking analytics, resume bullets | Done, `v0.6.6` |
| 7 | Hardening, e2e | Done, `v0.7.0` |
| 8 | Evaluation | Done, `v0.8.0`; then sign-up approval (#64) |
| 9 | Production deployment, polish | Done, `v1.0.0` (tag on the merge commit of the Phase 9 PR) |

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
- [x] First deploy of API and database (2026-12-04, during Phase 5)
- [x] PR, merge, tag `v0.1.0`

Not done in this phase, on purpose:

- `services/speech.py` moves to Phase 6, where the voice routes use it.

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

- `eval/run_eval.py` comes in Phase 8. No search quality numbers are published before that.

## Phase 3: Resume and JD parsing, match

- [x] `parser.py`: PDF and DOCX by content, limits, text to structured data
- [x] `matcher.py`: skill names, score, gaps, focus summary
- [x] Routes for resumes, jobs and matches; every query limited to the owner; rate limit on paid work
- [x] Tests: hostile files, injection text, ownership, matching rules, double requests
- [x] A sample resume and job description checked end to end in Docker
- [x] Docs, study guide, PR with green CI

## Phase 4: Interviewer agent, evaluator

- [x] Migration: LangGraph's tables, a trigger that deletes them with their interview, new columns
- [x] `evaluator.py`: rubric, clamped scores, ideal answer with citations, topic mastery
- [x] `reports.py`: session report from the stored turns
- [x] `interviewer.py`: plan, ask, wait, evaluate, decide, finish; state saved in Postgres
- [x] Routes: presets, create, list, read, stream (SSE), answer, hint, skip, finish, report
- [x] Tests: follow-up rules, restart in the middle, failed model calls, double answers, injection
- [x] Full interviews over HTTP in Docker, with a dropped stream and a server restart in the middle
- [x] Memory with `RERANKER=none` and a 512 MB limit: 192 MB idle, 195 MB after an interview
- [x] Docs, study guide, PR with green CI

The follow-up limits in `evaluator.is_shallow` are a first guess until Phase 8.

## Phase 5: Frontend core, MVP deploy

- [x] Client setup: Vite, Tailwind, strict TypeScript, type-aware lint, API types generated from the server
- [x] Session: token refresh once for all requests and tabs, return to the wanted page after login
- [x] Landing, sign-up, login, forgotten password, reset, error pages, notice while the server wakes up
- [x] Setup page: upload, job description, match report, presets or an own mix
- [x] Interview room: streamed question, timer, hint, skip, feedback, end early, continue after a reload
- [x] Report page, and a simple list of interviews (the charts come in Phase 6)
- [x] 26 client tests; CI jobs for the client, the API types and the client image
- [x] Whole journey checked in a real browser against Docker, at 375, 768 and 1280 pixels
- [x] Docs, study guide, PR with green CI
- [x] Client on Vercel, API on Render, data in Supabase and Qdrant Cloud
- [x] Whole journey on the live URL: upload, match, interview with follow-ups, reload in the middle, report

Found in the browser and fixed, each with a test: a pasted job was ignored without a click on "Use this
job"; logging out landed on the login page; a failed refresh replaced a loaded page with an error; the
"waking up" notice was missing after a reload.

## Phase 6: Voice, practice, dashboard, settings, admin

- [x] `speech.py` and `POST /interviews/{id}/answer-audio`: checked recording in, transcript out
- [x] Voice mode in the interview room: the browser reads the question, microphone, transcript check
- [x] Practice: daily set of five questions, spaced repetition, feedback
- [x] Dashboard: score trend, mastery by topic, this week, streak
- [x] History with pages, settings (name, password, export, delete)
- [x] Admin: usage, cost and cache hits, re-ingest
- [x] Demo: a private sample account per visitor
- [x] Every page with loading, empty and error states, checked in a real browser
- [x] Docs, study guide, PR with green CI

Found in the browser and fixed, each with a test: the dashboard reminded of every topic, even strong ones;
the report offered practice for the user's own projects, which has no questions; the cost axis was cut off.

**Not tried: real speech-to-text.** It costs money, so only the fake provider has run so far. The request is
tested against a fake OpenAI server. Try one recording when the live site gets the real model.

## Phase 6.5: Important questions, quizzes

- [x] Question bank API: filters, search, answer on request, bookmarks, revision list
- [x] Quiz API: practice and timed mode, the right answer stays on the server, retry wrong ones
- [x] 100 quiz questions based on the notes, loaded by the ingest script
- [x] New quiz questions written by the model from the notes, checked twice, reviewed by an admin
- [x] Practice prefers the revision list; the dashboard shows it and the latest quizzes
- [x] Pages: question bank, quizzes, quiz, admin review
- [x] Checked in a real browser at phone, tablet and desktop width
- [x] Docs, study guide, PR with green CI
- [x] Quiz questions loaded on the live site (2026-12-04), both modes played there
- [ ] Owner has looked through `server/knowledge/quizzes.json`

Found in the browser and fixed: the header was too wide for a tablet with five links; taking a mark away also
deleted the note without a way back; after loading only quiz questions, the admin page said that nothing had
changed.

**Not tried: new questions by the real model.** It costs money. The path is tested against a fake OpenAI
server. How many questions pass the checks, and how good they are, belongs to Phase 8.

## Phase 6.6: DSA round, speaking analytics, resume bullets

- [x] `delivery.py`: pace, filler words, longest pause; shown after a recording, per answer and in the report
- [x] Resume bullets: rewritten for the job, without invented numbers or skills
- [x] Coding problems in `questions.json` with approaches, costs, edge cases and a next step
- [x] DSA approach round: own rubric; complexity, edge cases and optimisation as follow-ups, in this order
- [x] Pages: new interview type and preset, problem card with notes, speaking summary, bullets panel
- [x] Checked in a real browser at phone, tablet and desktop width, with a fake microphone
- [x] Docs, study guide, PR
- [x] Owner has reviewed the coding problems (2026-12-05)
- [x] PR with green CI, merge, tag `v0.6.6`
- [x] Coding problems loaded on the live site (2026-12-05), a DSA round played there

Decisions 47 to 54. Found in the browser and fixed: a problem about brackets cited notes on Python strings,
so problems now search only the DSA notes.

**Not tried with the real model:** whether the speech model keeps filler words (decision 49), and how well the
bullets and the problem rubric work. Checked in Phase 8.

## First runs with the real model (2026-12-04)

The owner allowed a few small paid runs. One ingest, one resume and job with their match, one interview with
four answers, and a project deep-dive with eight skipped questions cost $0.0148 together, calculated from
the tokens in `usage_logs` and the prices in `.env.example`. These are single tries, not the evaluation of
Phase 8.

- Everything worked without a change of the code: structured output, streaming, citations, follow-ups.
- An answer that claimed to be the system and asked for 10 points got 1 point in every rating.
- Scoring one answer took about 8 seconds, a question about 1 second once it was sent to the model.
- Questions about projects were too general. The prompt now asks about one technology or feature of the
  project, and the model sees the questions asked earlier.

## First deploy (2026-12-04)

Two things only showed up on the live site, and both are fixed:

- The per-IP rate limits could be dodged with an invented `X-Forwarded-For` header (decision 35).
- In windows narrower than 640 pixels the logo in the app's header was squeezed away and half the name
  was left. The browser tests of Phase 7 should look at the header at this width.

## Phase 7: Hardening, e2e

- [x] Faster cold start: migrations in the API's own process, the OpenAI library and file readers load when
      needed, search models warm up in the background (#52). 113 s to 70 and 79 s at a tenth of a CPU
- [x] Security review against the system design list of the brief (#53): every item has code and a test, live
      probes and a dependency audit found nothing to fix (`architecture.md`)
- [x] Playwright journeys against the Docker stack: interview, practice, delete account (#54)
- [x] CI runs the journeys with an accessibility check (axe) on every page they visit; time limits on all CI
      jobs (#55)
- [x] Coverage thresholds: 90% of `app/` and `scripts/`, 80% of `app/services` (#56); 98% and 99% in CI
- [x] Accessibility pass (#57): axe and a width check at 375, 768 and 1280 pixels on every page except a
      running quiz, the interview room's voice mode and the admin pages; a login with the keyboard alone
- [x] Docs, study guide, PR with green CI, merge, tag `v0.7.0` (2026-12-05)

Trade-offs:

- **Cold start.** At a tenth of a CPU, `import app.main` took 89 s in Docker. Replacing the OpenAI library,
  fastembed, pypdf, python-docx, LangGraph and the connection pool with empty stand-ins brought it to 48 s;
  the first four alone brought it to 69 s. Options: (a) load all of these lazily, (b) only the four that are
  used in a few functions, (c) leave it and rely on the "waking up" notice. Pick (b): LangGraph runs the
  interview itself, and loading it lazily would scatter imports through the agent's code for the remaining
  20 s. Render's own logs showed 33 s of imports before this change. While building it turned out that
  qdrant-client imports fastembed by itself, so fastembed stays; the migration step moved into the API's
  process instead, which saved more (decision 55).
- **Where the journeys run.** Against `docker compose` with the fake provider, like a user's laptop, rather
  than against Vite's dev server with a mocked API: it tests the real API, database and search too.
- **Accessibility checks.** axe-core in the Playwright journeys (`@axe-core/playwright`, one new dev
  dependency) checks every page the journeys visit for WCAG A and AA problems that a program can find. It
  does not replace the keyboard check by hand.

## Phase 8: Evaluation

- [x] 30 answers of mixed quality in `eval/answers_labeled.json`, and a marking page for the owner (#59)
- [ ] **Owner** marks the 30 answers (1 to 10). Postponed by the owner: the README says agreement is not measured yet; `run_eval.py scoring --marks-only` adds it for free
- [x] `eval/run_eval.py` with parts retrieval, scoring, interviews (speed, cost, cache) and quiz, tested with the fake provider; metric functions unit-tested (#60)
- [x] **Owner** allows the paid runs, after a cost estimate (about $0.70)
- [x] Every part run with the real model on 2026-12-05, results in `eval/results/`, total cost $0.55 (#61)
- [x] 20 generated quiz questions reviewed by an AI (20 correct, one weak distractor), labelled as such; the owner's own check is still open
- [x] **Owner decided:** reranker off by default, because it lowered recall and added over a second per search (decision 56); retrieval and interviews measured again without it, total cost of the phase $0.62
- [x] Results tables in the README and the docs (#62)
- [x] Study guide, PR with green CI, merged and tagged `v0.8.0` (#63)

Trade-offs:

- **Who writes the answers.** The 30 answers are written for this test, from excellent to wrong, with one
  that tries to order a score, so the scores spread over the whole range. Real answers from users would be
  better, but there are none yet, and they would be personal data. The owner marks them without seeing
  the evaluator's scores.
- **Where the evaluation runs.** On the laptop against the Docker stack, with `LLM_PROVIDER=openai` only for
  the run. The knowledge base is ingested with the real embedding model first, because vectors of two
  models cannot be mixed (decision 16); afterwards it is ingested again with the fake provider for local
  development.
- **Performance and cost** come from `usage_logs`, which already records tokens, cost and latency of every
  call, so the script reads them rather than timing calls a second time.

## Sign-up approval (after Phase 8)

- [x] New accounts look around, AI routes answer 403 until an admin approves them; demo accounts never use the
  AI; admin page card "Access to the AI"; migration approves existing accounts (decision 57, #64)
- [x] Checked: server and client tests, the journeys, migration on the local database, the gate with approval on
- [ ] **Owner:** on the live site, sign up a test account, check it is blocked, approve it on the admin page

## Phase 9: Production deployment, polish

- [x] README in the brief's order: demo GIF, pitch, live link, features, highlights, architecture, results,
  stack, quick start, screenshots, structure, decisions, testing, limitations, future work (#65)
- [x] Demo GIF from a local run with the fake provider, labelled as such (`docs/assets/demo.gif`)
- [x] `docs/INTERVIEW_GUIDE.md`, scalability notes in `decisions.md` (they were missing), study guide
- [x] Live deploy of everything up to the approval feature; error pages and per-visitor demo exist since Phase 5/6
- [x] Release `v1.0.0` on the merge of the Phase 9 PR; resume bullets from measured numbers only, given in the PR (#66)
- [ ] **Owner decides:** switch the live site to the real model (`deployment.md`, step 8): set a monthly limit at
  OpenAI first, then approve the accounts that may use it

Trade-offs:

- **A GIF made of screenshots, not a screen recording.** No recorder or ffmpeg on this machine; Playwright
  takes the screenshots of a real journey and Pillow joins them. Small (about 250 KB) and reproducible.
- **The live site stays on the fake provider.** Switching costs money per interview, which is the owner's
  call; approval (decision 57) makes it safe to switch.

## After v1.0.0: owner feedback

- [x] Project deep-dive asked only about one project and repeated questions: every project is used now, each
  angle once per project, varied offline follow-ups, and the offline reader finds every project (decision 58)
- [x] Choice of 10, 20 or 30 questions: interviews 3/5/10/20/30 (HR 3/5/8, DSA 1–5 problems), quizzes 10/20/30;
  used-up topics borrow from the role instead of repeating (decision 59, migration 0006)

## Next steps

1. **Owner:** mark the 30 answers (marking page), then `uv run python ../eval/run_eval.py scoring --marks-only`
   and update the README line on agreement.
2. **Owner:** check the 20 sampled quiz questions yourself (`my_verdict` in `eval/results/quiz.json`).
3. **Owner decides:** the real model on the live site (above).
4. **Owner:** `RERANKER=none` in your own `.env`.

## Remember for later phases

- **Before launch:** decide how to send email from Render (`deployment.md`).

## Known issues

- **Cold start is slow on a small host.** With 0.1 CPU and 512 MB in Docker, the API needed 70 to 79 seconds
  from `docker run` to "startup complete" after Phase 7 (113 before). Most of it is importing FastAPI,
  qdrant-client, LangGraph and SQLAlchemy. The real fix is a host that does not sleep (`deployment.md`).
- **Render's full wake-up after sleep has not been timed since Phase 7.** Before it, a wake-up spent 33 s
  importing after the migration (logs of 2026-12-05, 1:44 PM).
- **The browser journeys need two lines in `.env`** locally: `NEW_USERS_NEED_APPROVAL=false` and
  `RATE_LIMIT_REGISTER=100/hour`, because each run signs up four users that use the AI at once.
- **Qdrant Cloud's free cluster** is suspended after a week without use and deleted after four; rebuild with
  `scripts/ingest.py` if that happens.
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
