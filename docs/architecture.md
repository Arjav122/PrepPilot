# Architecture

```mermaid
flowchart LR
    web["React client (Phase 5)"] -->|JSON and SSE| api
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

1. Read `knowledge/`: one chunk per `##` section, one row per question.
2. Write the changes to Postgres, not committed yet.
3. Compare with the live index. If nothing differs, stop.
4. Embed only new or changed text and fill new collections, `kb_chunks_v{n}` and `kb_questions_v{n}`.
5. Point both aliases at them in one step, commit Postgres, delete the old collections.

## Who does what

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
| `services/matcher.py` | skill names, match score, gaps, what to focus on |
| `services/mail.py` | password-reset email |
