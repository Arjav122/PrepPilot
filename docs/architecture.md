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
| `services/vectorstore.py` | Qdrant |
| `services/mail.py` | password-reset email |
