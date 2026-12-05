# Architecture

```mermaid
flowchart LR
    web["React client"] -->|JSON and SSE| api
    subgraph api["FastAPI"]
        mw[middleware] --> routes --> services
        routes --> deps[deps: user, limits, db session]
    end
    services --> pg[(PostgreSQL<br/>source of truth)]
    services --> qd[(Qdrant<br/>search index)]
    services --> redis[(Redis, optional<br/>cache and limits)]
    services --> llm[OpenAI or fake]
    services --> smtp[SMTP]
```

## Path of a request

1. `RequestContextMiddleware` sets the request id, adds security headers and writes one log line.
2. `CORSMiddleware` lets only our client read responses.
3. `UnexpectedErrorMiddleware` turns a crash into a plain 500 and logs the reason.
4. `BodySizeLimitMiddleware` stops large bodies, also when the size is not announced.
5. Dependencies open a database session, load the user and check rate limits.
6. Pydantic validates the body, the route calls the logic, and a response schema shapes the output.

## Path of a search

```mermaid
flowchart LR
    q[query] --> e[embedding]
    q --> b[BM25 words]
    subgraph qdrant["Qdrant, one request"]
        d[30 nearest by meaning] --> rrf[RRF fusion]
        s[30 best by words] --> rrf
    end
    e --> d
    b --> s
    rrf -->|30 ids| pg[(text from Postgres)]
    pg --> r["cross-encoder: top 10"]
    r --> m["MMR: 5 relevant and different"]
```

Filters (topic, difficulty, role) and the questions to leave out apply inside both searches, so they
never shrink the result afterwards. The final ids are cached for an hour. The cache key contains the
version of the knowledge base, so an ingest makes old entries irrelevant.

## Path of an ingest

1. Read `knowledge/`: one chunk per `##` section, one row per question and quiz question.
2. Write the changes to Postgres, not committed yet.
3. Compare with the live index, which does not hold the quiz questions. If nothing differs, commit and stop.
4. Embed only new or changed text and fill new collections, `kb_chunks_v{n}` and `kb_questions_v{n}`.
5. Point both aliases at them in one step, commit Postgres, delete the old collections.

## Path of an interview

```mermaid
flowchart LR
    start([create]) --> plan --> ready
    ready -->|stream opened| ask --> wait
    wait -->|hint| hint --> wait
    wait -->|answer or skip| evaluate --> decide
    decide -->|follow-up| ready
    decide -->|next question| ready
    decide -->|last one done| finish --> stop([report])
```

This is the LangGraph graph in `interviewer.py`. It pauses in `ready` and `wait` with `interrupt()`, and
its state is saved in Postgres after every step, under the id of the interview. A restart of the server or
a reload of the page continues where it was.

A coding problem goes through the same graph. Its first question is the problem text itself, and `decide`
asks up to three follow-ups in a fixed order, skipping each one the ratings already cover:

```mermaid
flowchart LR
    problem[problem, word for word] --> cost{complexity 7+?}
    cost -->|no| askcost[ask about the cost] --> edges
    cost -->|yes| edges{edge cases 7+?}
    edges -->|no| askedges[ask about edge cases] --> best
    edges -->|yes| best{approach 8+?}
    best -->|no| askbest[ask for a better way] --> next([next problem])
    best -->|yes| next
```

A first answer with an approach below 3 goes straight to the next problem.

```mermaid
sequenceDiagram
    participant B as Browser
    participant A as API
    participant G as Graph
    participant P as Postgres
    B->>A: GET /stream
    A->>P: claim the interview (busy_until)
    A->>G: resume "ready"
    G-->>B: token, token, token
    G->>P: save turn and state, then pause
    A-->>B: question
    B->>A: POST /answer
    A->>P: claim (a second click gets 409)
    A->>G: resume "wait" with the answer
    G->>P: save scores, mastery and state
    A-->>B: scores, feedback, ideal answer, sources
```

`interview_sessions` and `turns` hold what the app shows. The saved states of LangGraph hold only what the
agent needs to go on, and all but the last one are deleted when the interview ends.

## Path of a spoken answer

```mermaid
sequenceDiagram
    participant U as User
    participant B as Browser
    participant A as API
    participant S as Speech model
    B->>U: reads the question aloud
    U->>B: speaks
    B->>B: recording to WAV, 16 kHz mono
    B->>A: POST /answer-audio
    A->>A: check format and length, in memory
    A->>S: transcribe
    A->>A: measure duration and pauses from the sound
    A->>A: count words and filler words in the text
    A-->>B: text, speaking numbers and tips
    U->>B: corrects the text
    B->>A: POST /answer, mode voice
```

From there on it is a typed answer. Only the numbers are stored, with the open question.

## Practice and progress

Interviews, practice and quizzes write to `topic_mastery`: a score per topic, and when it is due again. The
daily set takes up to two questions from the revision list, and the rest from the three topics that need it
most (`practice.pick`). The dashboard and
the admin page are calculated with SQL when they are opened. Nothing is counted in advance, so nothing can
get out of step.

## Path of a quiz

```mermaid
flowchart TB
    new[POST /quizzes] --> have{"enough questions of<br/>this topic and difficulty?"}
    have -->|yes| quiz[quiz]
    have -->|"no, practice mode"| write[model writes from 3 notes]
    write --> rules{fixed rules} --> solve{"second call finds<br/>the same answer?"}
    solve -->|yes| pending["stored as pending"] --> quiz
    pending -.-> admin["admin approves: also for timed quizzes"]
    quiz --> answer["POST /answer, one per question"]
    answer -->|last one| score[score and topic mastery]
```

The right option leaves the server only after the answer, in timed mode after the last one (decision 41).

## The web client

```mermaid
flowchart LR
    page["page in features/"] --> query["TanStack Query"]
    page --> sse["sse.ts"]
    query --> api["api.ts"]
    sse --> api
    api --> auth["auth.ts: tokens"]
    api -->|JSON or events| server[API]
    openapi["server/scripts/export_openapi.py"] -.->|openapi.json, schema.d.ts| api
```

- **Types come from the server.** `export_openapi.py` writes `client/openapi.json`, and
  `npm run api` turns it into TypeScript. CI does the same and fails if the result differs.
- **Every request goes through `authFetch`.** It adds the access token, gets a new one if it expired, and
  repeats the request once. Only one tab refreshes at a time (decision 31).
- **Streams use `fetch`**, because the browser's `EventSource` cannot send an `Authorization` header.
- **Each page is its own file** that is loaded when needed. Layouts decide who may see a page. That is only
  for convenience: the API checks every request itself.

| Folder | Job |
|---|---|
| `src/app/` | routes, layouts with the login guard, error pages |
| `src/features/` | one folder per screen, with its queries |
| `src/components/ui/` | buttons, fields, cards, scores, charts, loading and error states |
| `src/lib/` | API client, tokens, event streams, recordings, formatting |

## Who does what on the server

| File | Job |
|---|---|
| `config.py` | reads settings, refuses unsafe ones in production |
| `db.py`, `models.py` | connection pool, tables |
| `security.py` | passwords, tokens, reset links |
| `deps.py` | database session, current user, admin check, rate limits, pagination |
| `middleware.py` | request id, logs, headers, size limit, crashes |
| `schemas.py` | request and response shapes |
| `services/llm.py` | every language-model call, usage and cost logging, the fake provider |
| `services/cache.py` | Redis or memory, never breaks a request |
| `services/vectorstore.py` | everything about Qdrant: collections, aliases, hybrid search |
| `services/retriever.py` | the search pipeline: fusion, reranking, variety, cache |
| `scripts/ingest.py` | files to Postgres to Qdrant |
| `services/parser.py` | uploaded file to text, text to structured resume or job |
| `services/matcher.py` | skill names, match score, gaps, what to focus on, honest resume bullets |
| `services/interviewer.py` | the interview graph, its saved state, one request at a time |
| `services/evaluator.py` | rubric, scores, ideal answer with sources, topic mastery |
| `services/reports.py` | the report, turns as the API shows them, dashboard, usage figures |
| `services/speech.py` | checks a recording and turns it into text |
| `services/delivery.py` | pace, filler words and pauses, by counting |
| `services/practice.py` | the daily set and when a topic comes back |
| `services/questions.py` | the question bank: list, search, answer, marks |
| `services/quizzes.py` | quizzes: choosing, checking answers, writing new questions |
| `services/demo.py` | accounts with sample data for visitors |
| `services/mail.py` | password-reset email |

## Starting on a small host

`uvicorn` imports `app.main`, then the lifespan migrates the database, builds the Qdrant client and the
dummy password hash, and starts a background thread that loads the search models and the libraries used
only by uploads and real model calls. Requests are served after the migration, not after the background
thread. Why, and the measured times: `decisions.md`, 55.

## Security review (Phase 7, 2026-12-05)

Every item of the system design list in the brief, where it lives, and the test that holds it. Checked on
the live API too: a preflight from another site gets no CORS header, an unknown field gets a 422, a 13 MB
body gets a 413, and the security headers are present. `pip-audit` and `npm audit` found no known
vulnerabilities in the locked dependencies.

| Item | Where | Held by |
|---|---|---|
| argon2id, dummy hash for unknown emails, one message for every login failure | `security.py` | `test_auth.py`: `test_password_is_stored_as_argon2id`, `test_unknown_email_still_checks_a_password`, `test_every_login_failure_looks_the_same` |
| Access JWT: pinned algorithm, required claims, types not interchangeable | `security.py` | `test_bad_tokens_are_rejected` (none, HS512, other key, expired, missing claims), `test_token_types_are_not_interchangeable` |
| Single-use refresh tokens, reuse ends every session, logout revokes | `security.py` | `test_reusing_a_refresh_token_ends_every_session`, `test_two_refreshes_at_once_cannot_both_win`, `test_logout_revokes_the_refresh_token` |
| Reset links: hashed, single use, 30 minutes, no account enumeration | `security.py`, `routes/auth.py` | `test_reset_password_flow`, `test_reset_token_is_stored_hashed`, `test_forgot_password_does_not_reveal_accounts` |
| User loaded from the database on every request; admin routes; ownership | `deps.py` | `test_deactivation_works_at_once`; `test_access.py` walks every route as anonymous, another user, owner and admin, and fails for a route it does not list |
| Rate limits with 429 and `Retry-After`, keyed by the address the proxy wrote | `deps.py` | `test_limits.py`, plus one test per limited route; `test_an_invented_address_does_not_reset_the_limit` |
| Unknown fields rejected; resume by content, 5 MB; job 15,000 characters; recording 2 minutes | `schemas.py`, `parser.py`, `speech.py` | `test_unusable_files_get_a_clear_message`, `test_unusable_recordings`, `test_register_rejects_bad_input` |
| Pagination: `limit` 1 to 100, `offset`, `{items, total, limit, offset}` | `deps.Page` | the list tests of each route |
| Two answers to one question: the second gets a 409; finishing twice is harmless | `interviewer.exclusive` | `test_double_answer`, `test_finish_while_an_answer_is_scored`, `test_evaluating_twice_after_a_crash_counts_once` |
| Model calls: timeout, retries with backoff, a clear 503 | `services/llm.py` | `test_llm.py` (a fake OpenAI server that answers 429 first) |
| Headers, CSP, HSTS in production, body size limit, plain 500s, request id | `middleware.py` | `test_middleware.py` |
| Production refuses the default or a short JWT secret | `config.py` | `test_production_refuses_a_weak_jwt_secret` |
| Prompt injection: user text in tags, never followed; output by schema; scores clamped | `llm.as_data`, `evaluator.py` | `test_evaluator.py`, `test_parser.py` (answers and resumes that ask for 10/10), `test_ratings_are_clamped` |
| No personal text in logs; recordings only in memory; export; delete everything | `middleware.py`, `speech.py`, `routes/users.py` | `test_access_log_has_no_personal_data`, `test_export_holds_my_data_and_no_secrets`, `test_every_user_owned_table_is_exported`, `test_deleting_the_account_deletes_everything` |

Not in place, on purpose: the text-to-speech rate limit, because the browser speaks the questions
(`decisions.md`, 7).
