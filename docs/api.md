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
| 403 | logged in, but not an admin; or an AI route for an account that is not approved yet, or a demo |
| 404 | does not exist, or belongs to someone else |
| 409 | conflicts with what exists: a registered email, a question that was answered, no quiz questions, an interview still at work |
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
| `POST /auth/demo` | public | a new private account with sample data, deleted after a day; 5 per hour per IP |
| `GET`, `PATCH /users/me` | user | profile |
| `POST /users/me/password` | user | ends other sessions and returns new tokens |
| `GET /users/me/export` | user | all stored data as JSON |
| `DELETE /users/me` | user | deletes the account and its data |
| `POST /resumes` | user | multipart field `file`, PDF or DOCX, at most 5 MB; only the text is kept; 20 per hour |
| `GET /resumes`, `GET`, `DELETE /resumes/{id}` | owner | deleting also deletes its matches |
| `POST /jobs` | user | `{raw_text, title?, company?}`, 50 to 15,000 characters; 20 per hour |
| `GET /jobs`, `GET`, `DELETE /jobs/{id}` | owner | deleting also deletes its matches |
| `POST /matches` | owner of both | `{resume_id, jd_id}`; 201 when calculated, 200 when it existed; 20 new ones per hour |
| `GET /matches/{id}` | owner | score, matched and missing skills, three lines on what to focus on, `bullet_suggestions` |
| `POST /matches/{id}/improve-bullets?again=` | owner | better bullets for the resume projects, stored with the match; again only with `again=true`; 422 without projects; 20 per hour |
| `GET /interviews/presets` | user | ready-made interviews |
| `POST /interviews` | user | `{preset}` or `{type, role, difficulty, num_questions}`, plus `resume_id?`, `jd_id?`; 5 per day (India time) |
| `GET /interviews`, `GET /interviews/{id}` | owner | one interview comes with its turns |
| `GET /interviews/{id}/stream` | owner | the next question as events, see below |
| `POST /interviews/{id}/answer` | owner | `{turn_id, text, mode?}`, mode is `text` or `voice`; scores, feedback, ideal answer, sources, `finished` |
| `POST /interviews/{id}/answer-audio` | owner | multipart fields `file` (WAV, see below) and `more`; returns `{text, delivery}`; 409 without an open question; 10 per minute |
| `POST /interviews/{id}/skip` | owner | `{turn_id}`; counts as zero and shows the ideal answer |
| `POST /interviews/{id}/hint` | owner | `{turn_id}`; one per question, one point less |
| `POST /interviews/{id}/finish` | owner | ends it now; again returns the same report |
| `GET /interviews/{id}/report` | owner | 409 while it is active |
| `GET /practice/today` | user | five questions, with the result of those answered today |
| `POST /practice/{question_id}/answer` | user | `{text}`; scores, feedback, ideal answer, sources; 30 per day |
| `GET /questions` | user | filters `topic`, `role`, `difficulty`, `importance`, `status` (own mark), search `q` (the best 10) |
| `GET /questions/{id}` | user | with key points, model answer and notes |
| `PUT`, `DELETE /questions/{id}/bookmark` | user | `{status, note?}`, status is `to_revise` or `done`; PUT replaces both |
| `POST /quizzes` | user | `{topic, difficulty?, count?, mode?}`; can return fewer questions than asked for; 20 per hour, with retries |
| `GET /quizzes`, `GET /quizzes/{id}` | owner | one quiz comes with its questions, see below |
| `POST /quizzes/{id}/answer` | owner | `{question_id, choice}`, choice is 0 to 3, or null when the time is over; final |
| `POST /quizzes/{id}/retry` | owner | a new quiz with the wrong ones, in practice mode |
| `GET /dashboard` | user | score trend, topics, this week, streak, revision list, last interviews and quizzes |
| `GET /admin/users?status=waiting` | admin | accounts waiting for access to the AI (`approved` for the others), newest first |
| `PATCH /admin/users/{id}` | admin | `{is_approved}`: allow or stop the AI features for one account |
| `GET /admin/usage?days=14` | admin | calls, cost and cache hits per day, and by feature; up to 90 days |
| `GET /admin/quiz-items?review_status=pending` | admin | quiz questions written by the AI, with answers |
| `PATCH /admin/quiz-items/{id}` | admin | `{review_status}`: `approved` or `rejected` |
| `POST /admin/reingest` | admin | reads `server/knowledge/` again, see `deployment.md` |
| `GET /health` | public | the process runs |
| `GET /ready` | public | Postgres, Qdrant and, if configured, Redis answer |

Stream, answer, skip and hint share a limit of 30 a minute. So do searches and revealed answers in the
question bank.

## Quizzes

`result` of a question holds the right option, the explanation and the notes. It is `null` until the user may
see it: in `practice` mode after the answer, in `timed` mode after the last answer. `choice` and
`correct_choice` are positions in `options`, which have another order in every quiz. `seconds` is for the
clock in the browser, the server does not check it.

## Spoken answers

`answer-audio` accepts one format: WAV with one channel, 16 bits and 16,000 samples per second, at most
120 seconds (decision 36). It only turns speech into text. The client shows the text, the user corrects
it, and it is sent to `/answer` with `"mode": "voice"`. The recording is never stored.

The server keeps only numbers about the way of speaking with the open question: duration, longest pause,
number of words and filler words (decision 47). `delivery` in the answer adds words and filler words per
minute and tips. Both per-minute values are `null` with the fake provider and below five seconds (decision
48). With `more=true` the recording counts together with the earlier ones of the same answer. A typed answer
removes the numbers. `report.speaking` sums up all spoken answers of an interview, or is `null`.

## Scores

`scores` is `{overall, ratings}`. `overall` is from 0 to 10. `ratings` are from 1 to 10 (0 when skipped) and
depend on the question: `correctness`, `depth`, `clarity`, `structure`, or for coding problems `approach`,
`complexity`, `edge_cases`, `communication` (decision 53). Show them by name, not in a fixed list.

## The interview stream

`GET /interviews/{id}/stream` answers with `text/event-stream`. Each `data` is JSON.

| Event | Data | What to do |
|---|---|---|
| `token` | a piece of text | append it |
| `question` | the finished turn | show it, then send answer, skip or hint with its `id` |
| `done` | `{}` | load the report |
| `error` | `{detail}` | show it; opening the stream again is safe |

After a reload an open question arrives at once as `question`, without tokens. Comments (`: ping`) keep
the connection alive. The browser's `EventSource` cannot send the `Authorization` header, so the client
reads the stream with `fetch`.
