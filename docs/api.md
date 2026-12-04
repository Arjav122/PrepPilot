# API

Interactive documentation: `/docs` on a running server. Routes live under `/api/v1`, except
`/health` and `/ready`.

## Conventions

- Authentication: `Authorization: Bearer <access token>`.
- Unknown fields in a request body are rejected with 422.
- Errors look like `{"detail": "..."}`. For 422 validation errors, `detail` is a list of
  `{type, loc, msg}`. The input is never echoed back.
- Every response has `X-Request-ID`. Send your own (8 to 64 letters, digits, `.`, `_`, `-`) to
  follow one request through the logs.
- Lists take `limit` (1 to 100, default 20) and `offset`, and return `{items, total, limit, offset}`,
  newest first.
- A 429 has a `Retry-After` header in seconds.

| Status | Meaning |
|---|---|
| 400 | wrong current password, or a reset link that is invalid or used |
| 401 | not logged in, or the token is invalid; refresh, then log in again |
| 403 | logged in, but not an admin |
| 404 | does not exist, or belongs to someone else |
| 409 | conflicts with what exists, for example a registered email |
| 413 / 422 | body or file too large / not valid, or a document we cannot use |
| 429 | rate limit |
| 503 | a service we depend on is down |

## Routes so far

| Route | Who | Notes |
|---|---|---|
| `POST /auth/register` | public | creates the account and logs in; 5 per hour per IP |
| `POST /auth/login` | public | 10 per minute per IP and 5 per minute per email |
| `POST /auth/refresh` | public | each refresh token works once; using an old one ends all sessions |
| `POST /auth/logout` | public | always 204 |
| `POST /auth/forgot-password` | public | always 202; 3 per hour per email |
| `POST /auth/reset-password` | public | the link works once, for 30 minutes; ends all sessions |
| `GET`, `PATCH /users/me` | user | profile |
| `POST /users/me/password` | user | ends other sessions and returns new tokens |
| `GET /users/me/export` | user | all stored data as JSON |
| `DELETE /users/me` | user | deletes the account and its data |
| `POST /resumes` | user | multipart field `file`, PDF or DOCX, at most 5 MB; only the text is kept; 20 per hour |
| `GET /resumes`, `GET`, `DELETE /resumes/{id}` | owner | deleting also deletes its matches |
| `POST /jobs` | user | `{raw_text, title?, company?}`, 50 to 15,000 characters; 20 per hour |
| `GET /jobs`, `GET`, `DELETE /jobs/{id}` | owner | deleting also deletes its matches |
| `POST /matches` | owner of both | `{resume_id, jd_id}`; 201 when calculated, 200 when it existed; 20 new ones per hour |
| `GET /matches/{id}` | owner | score, matched and missing skills, three lines on what to focus on |
| `GET /health` | public | the process runs |
| `GET /ready` | public | Postgres, Qdrant and, if configured, Redis answer |
