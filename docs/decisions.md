# Decisions

One section per decision: context, decision, alternatives, consequences.

## 1. Qdrant for search, Postgres as the source of truth

- **Context:** retrieval needs dense and BM25 search, fused, with filters on topic, difficulty
  and role.
- **Decision:** store all text in Postgres and index it in Qdrant under the same UUIDs. Write to
  Postgres first. A rebuild script can recreate Qdrant from Postgres at any time.
- **Alternatives:** pgvector keeps everything in one database with no sync to manage, but BM25
  with IDF weighting and server-side rank fusion would have to be written by hand in SQL.
- **Consequences:** one more service to run and deploy, and a sync step that can fail. Because
  Qdrant holds nothing unique, the recovery is always "rebuild it".

## 2. PostgreSQL 17

- **Context:** newer majors exist (19 is current), but production runs on Supabase.
- **Decision:** use 17 locally and in CI. Confirm the major version when the Supabase project is
  created in Phase 1, and change the image if it differs.
- **Alternatives:** the newest major, at the risk of using a feature production lacks.
- **Consequences:** local, CI and production should behave the same.

## 3. One provider interface with a fake provider

- **Context:** tests, CI and local demos must not cost money or depend on the network.
- **Decision:** every chat, embedding and speech call goes through one interface, selected by
  `LLM_PROVIDER=openai|fake`. The fake returns deterministic output. `.env.example` defaults to it.
- **Alternatives:** mocking the OpenAI client in each test, which ties tests to the SDK's shape
  and does not help the running app.
- **Consequences:** the fake proves the plumbing, not answer quality. Quality is measured
  separately with the real provider in Phase 8.

## 4. A minimal API already in Phase 0

- **Context:** the brief lists only infrastructure for Phase 0, but lint, types, tests and the
  Docker build need some code to check.
- **Decision:** add the app factory with `/health`, two tests and the server image now. The
  client and its CI job arrive in Phase 5.
- **Alternatives:** empty CI jobs, which would be green without proving anything.
- **Consequences:** Phase 1 starts with working checks.

## 5. `/health` and `/ready` live at the root, not under `/api/v1`

- **Context:** the brief lists both in the `/api/v1` table and refers to the deployed `/health`.
- **Decision:** serve them at the root.
- **Alternatives:** under `/api/v1`, which would tie the host's health check to an API version.
- **Consequences:** the path never changes when the API version does.

## 6. OpenAI models (checked 2026-12-04)

- **Context:** model names change often. The docs list shutdown dates for many older models,
  including the dated `gpt-4o-mini` and `gpt-4.1-mini` snapshots (14 January 2027).
- **Decision:** defaults are `gpt-6-luna` for parsing and questions ($0.10 in / $0.50 out per
  million tokens), `gpt-6.1-terra` for scoring ($1 / $5), `text-embedding-3-small` ($0.02) and
  `gpt-transcribe` for speech-to-text ($0.0045 per minute). All are set through env variables.
- **Alternatives:** one model for everything. Scoring needs more care than parsing, so it gets
  the stronger one. Phase 8 measures whether that is worth the price.
- **Consequences:** the docs pages read do not list structured-output support per model, so it
  must be confirmed with a real call before the OpenAI provider is called done.
- **Source:** https://developers.openai.com/api/docs/models, `/pricing` and `/deprecations`.

## 7. Voice output: OpenAI's text-to-speech endpoint is going away

- **Context:** the brief has the server stream an mp3 of each question from a text-to-speech
  model. On 2026-12-04 the docs list `tts-1`, `tts-1-hd` and `gpt-4o-mini-tts` for shutdown on
  **6 January 2027**. The named replacement, `gpt-realtime-2.1-mini`, works only through the
  Realtime API, not `/v1/audio/speech`. `whisper-1`, the only model documented with word
  timestamps, shuts down on 26 February 2027.
- **Decision:** make the browser's `speechSynthesis` the default voice (free, no server work; the
  brief already has it as the fallback). The audio route for questions, its settings and
  `synthesize()` are left out: code that nothing calls would only have to be maintained.
- **Alternatives:** (a) the Realtime API: better voice, but a more complex integration at a
  higher cost; (b) another vendor's text-to-speech: simple, but one more account and key.
- **Consequences:** voice quality depends on the user's browser. Speaking analytics skip the
  long-pause metric when the transcript has no timestamps, as the brief already allows. A hosted
  voice would need a new route and a cache for the sound.
- **Status:** decided by the owner on 2026-12-04: the browser's voice.

## 8. Rate limits with `limits`, not `slowapi`

- **Context:** the brief names slowapi. Login must also be limited per email, which is in the
  request body, and slowapi's decorators choose the key before the body is read. Its Redis storage
  is also synchronous, so each check would block the event loop.
- **Decision:** use `limits`, the library slowapi is built on, through its async API. One function,
  `enforce_limit(rate, scope, key)`, serves all limits. If Redis fails, it counts in memory.
- **Alternatives:** slowapi for IP limits and custom code for email limits: two mechanisms for one
  job.
- **Consequences:** one dependency fewer and the same algorithm and storage. Fixed windows allow a
  short burst of up to twice the limit around a window boundary, which is fine here.

## 9. argon2id with 19 MB per hash

- **Context:** the library default uses 64 MB per hash. The free host has 512 MB in total.
- **Decision:** OWASP's minimum for argon2id: 19 MB, two passes, one thread.
- **Alternatives:** the default, where a handful of simultaneous logins could exhaust the memory.
- **Consequences:** still a recommended setting, and every hash stores its own parameters, so they
  can be raised later without breaking existing passwords.

## 10. Tokens: short JWTs plus single-use refresh tokens

- **Context:** a stolen token should be useful for as short as possible.
- **Decision:** access tokens last 15 minutes and are not stored. Refresh tokens last 7 days, are
  stored by id and work once. If an old one is used again, someone has a copy, so all sessions of
  that user end.
- **Alternatives:** server-side sessions (simple to revoke, but a cookie across two domains is
  awkward with Vercel and Render), or long-lived JWTs (cannot be revoked).
- **Consequences:** after a password change, an access token that was already issued works for up to
  15 minutes. Deactivating a user works at once, because the user is loaded on every request. Two
  browser tabs refreshing with the same token would look like theft, so the client must let only one
  tab refresh at a time (Phase 5).

## 11. Registration says when an email is taken

- **Context:** login and forgotten-password answers never reveal whether an account exists.
- **Decision:** registration does, with a 409, because a user who forgot they have an account needs
  to know. It is limited to 5 per hour per IP.
- **Alternatives:** always answer "check your email", which needs email verification for everyone.
- **Consequences:** someone can slowly test single addresses.

## 12. Tests commit for real and empty the tables

- **Context:** tests need isolation, but some check two requests at the same time.
- **Decision:** every test starts by truncating all tables of a separate `_test` database, built by
  the real migrations.
- **Alternatives:** wrapping each test in a transaction that is rolled back. Faster, but everything
  then shares one connection, so row locks and races cannot be tested.
- **Consequences:** a few milliseconds more per test. The setup refuses to run on a database whose
  name does not end in `_test`.

## 13. httpx2 in tests

- **Context:** the brief names httpx. The current OpenAI SDK and Starlette use its successor, httpx2.
- **Decision:** use httpx2 in the tests, for calling our API and for faking OpenAI's HTTP answers.
- **Alternatives:** both libraries side by side.
- **Consequences:** the same API, one client library to know.

## 14. The alias is the knowledge-base version

- **Context:** the brief asks for a `kb_version` filter on every search and an index on it.
- **Decision:** an alias always points at exactly one collection, and all its points have the same
  version, so there is nothing to filter. The version stays in the payload for inspection and is part
  of the cache key. Payload indexes exist only for fields we filter by.
- **Alternatives:** one collection with mixed versions and a filter. Searches could then see a
  half-finished ingest, and word rarity (IDF) would be counted over old text too.
- **Consequences:** during an ingest both versions exist, so Qdrant briefly needs twice the space.

## 15. Ingest is one Postgres transaction around the Qdrant build

- **Context:** two databases cannot share a transaction, and either can fail halfway.
- **Decision:** write Postgres without committing, build new collections, move the aliases, commit,
  then delete the old collections. A run that fails before the aliases move leaves both stores as
  they were. Every run compares Postgres with the live index, so a normal run also repairs a lost
  index.
- **Alternatives:** committing Postgres first. A failed build would then leave new text without an
  index until someone notices.
- **Consequences:** if the commit fails after the aliases moved, Qdrant is ahead until the next run.
  Ids without a row in Postgres are skipped, so searches still work. Deleting a question or changing
  its key also deletes users' bookmarks of it, so keys are permanent.

## 16. Stored vectors carry the name of their model

- **Context:** switching `LLM_PROVIDER` from `fake` to `openai` without a new ingest would compare
  vectors of two models. Nothing would crash, and the results would just be bad.
- **Decision:** each point stores its embedding model. A search that meets another model fails with a
  clear message, and the next ingest embeds everything again.
- **Alternatives:** remembering to re-ingest.
- **Consequences:** an ingest is required after changing the provider or the model.

## 17. Reranker: on locally, off on the free host

- **Context:** the cross-encoder reads the query together with each of 30 candidates. Measured on
  2026-12-04 in our Docker image, median of four searches:

| Setting | Search in the notes | Memory of the API |
|---|---|---|
| 4 CPUs, no reranker | 0.02 s | 205 MB |
| 4 CPUs, reranker, library defaults | 9.5 s | 753 MB |
| 4 CPUs, reranker, one pair at a time, 4 threads | 1.6 s | 376 MB |
| 0.1 CPU and 512 MB (like Render free), no reranker | 0.2 s | 205 MB |
| 0.1 CPU and 512 MB, reranker, library defaults | the process died during the searches, most likely out of memory | |
| 0.1 CPU and 512 MB, reranker, one pair at a time, 4 threads | no result after 10 minutes, stopped by hand | about 300 MB |
| 0.1 CPU and 512 MB, reranker, batches of 4, 1 thread (model alone) | 38.6 s | 420 MB |

- **Decision:** one pair at a time with 4 threads, and `RERANKER=none` on Render's free tier. A batch
  pads every text to the longest one, which costs time and memory on a CPU.
- **Alternatives:** fewer candidates (still seconds on 0.1 CPU), a hosted reranking API (another
  service and cost), or a larger host, where the switch can simply be turned on.
- **Consequences:** the live site uses fusion and MMR only. The evaluation in Phase 8 measures what
  that costs in quality. A result is cached for an hour, so the wait happens once per query.

## 18. MMR in our code

- **Context:** Qdrant can also apply MMR itself.
- **Decision:** a small function of ours, because MMR must come after the reranker, which runs in the
  API. Relevance is scaled to 0..1 first, since reranker and fusion scores have different ranges.
- **Alternatives:** Qdrant's MMR, which would choose for variety before the precise ranking is known.
- **Consequences:** the search also returns the 30 dense vectors, which makes the response larger.

## 19. Skills are matched by name with two small tables, not by the model

- **Context:** "React.js 18", "ReactJS" and "react" are one skill, and someone who knows PostgreSQL knows
  SQL.
- **Decision:** the model only extracts skills. Our code normalises them with a synonym table, adds
  what they imply from a second table, and calculates the score.
- **Alternatives:** asking the model for the score (differs from run to run and cannot be explained), or
  comparing embeddings of single skills (Java and JavaScript would be close).
- **Consequences:** the same input always gives the same score, and each point can be explained. A
  synonym missing from the table counts as a gap until someone adds it.

## 20. The match score uses the raw text similarity

- **Context:** the brief wants 70% skill overlap and 30% embedding similarity.
- **Decision:** the cosine similarity is used as it is, limited to 0..1. Required skills weigh twice as
  much as nice-to-have skills.
- **Alternatives:** stretching the usual range of the model to 0..1. That needs real values, and none
  have been measured yet.
- **Consequences:** even a perfect fit will probably stay below 100, because two different texts rarely
  reach a similarity of 1. To be looked at again with real embeddings.

## 21. A match is stored in Postgres instead of the cache

- **Context:** the brief lists a cache entry per resume and job that lives until one is deleted.
- **Decision:** the `matches` row is that entry. It is unique per pair and disappears with its resume
  or job. If two requests calculate it at the same time, the first result wins.
- **Alternatives:** a second copy in Redis, which would need its own deletion.
- **Consequences:** one database read instead of a cache read. Changed matching rules apply only to new
  pairs.

## 22. A limit on everything that costs money per upload

- **Context:** the brief has no limit for resumes, job descriptions and matches, but each calls the AI.
- **Decision:** `RATE_LIMIT_ANALYSIS`, 20 an hour per user, counted separately for each of the three.
- **Alternatives:** only a spending limit at OpenAI, where one person could use it up for everyone.
- **Consequences:** reading an existing match is not counted.

## 23. The fake provider can read resumes a little

- **Context:** sample values such as "Sample skills 1" fit the schema but make every match zero.
- **Decision:** a caller can pass `offline`, a function that builds a plausible answer without a model.
  For resumes and jobs it looks for skills from our own tables.
- **Alternatives:** recorded answers, which work only for the recorded input.
- **Consequences:** tests, end-to-end tests and a demo without a key show a sensible match. It is no
  replacement for the model: it knows only listed words and finds at most one project.

## 24. The questions are planned before the interview, without a model

- **Context:** an interview should cover its topics, not repeat questions, and start a little easier.
- **Decision:** the preset or type gives topic and difficulty of each question. A search in the question
  bank, with the skills missing for the job as the query, picks the question. The model only says it in
  its own words. If nothing fits, the difficulty gives way first, then the role, then "not asked in the
  last seven days".
- **Alternatives:** letting the model invent the plan (cost, waiting time, questions without a reviewed
  answer), or choosing each question only when it is needed.
- **Consequences:** starting costs one small embedding call per topic. The brief's plan cache (24 hours)
  is left out: it would hand the same questions to someone who starts again, which the plan is meant to
  avoid.

## 25. Our code decides about follow-ups and scores

- **Context:** the model could return "ask a follow-up" and an overall score itself.
- **Decision:** it returns four ratings, feedback and the most important missing point. A fixed rule
  decides about the follow-up, and fixed weights give the overall score.
- **Alternatives:** the model decides, which differs between runs and is harder to test.
- **Consequences:** the rule is one line and has a table of test cases. Its limits (3 and 5) are a first
  guess. Phase 8 shows whether the ratings of the real model fit them.

## 26. A lease instead of a lock while the model works

- **Context:** the brief suggests `FOR UPDATE` on the session. The lock lives as long as its transaction,
  and a model call takes seconds. Each would occupy one of few database connections.
- **Decision:** one atomic `UPDATE` sets `busy_until` five minutes ahead. Other requests get a 409. The
  holder clears it at the end, and after a crash it runs out.
- **Alternatives:** the row lock (simple, but the pool would be empty with a few users), or a lock in Redis
  (optional in our setup).
- **Consequences:** after a crash an interview can be blocked for up to five minutes.

## 27. LangGraph's tables are created by our migration and cleaned by a trigger

- **Context:** LangGraph creates its tables with `setup()`. They have no link to a user.
- **Decision:** migration 0002 calls `setup()`. A trigger deletes the saved state with its interview, so
  deleting an account removes it too. After an interview only the last state is kept. The export does
  not contain these tables, because everything personal in them is also in the turns and resumes.
- **Alternatives:** `setup()` at each start (the app would need the right to create tables), or deleting
  in code (easy to forget in one place).
- **Consequences:** a test compares the migrations in the library with those in the database. If an update
  adds one, the test fails and asks for a new migration of ours.

## 28. Streaming with SSE, and questions finish in the background

- **Context:** questions appear while they are written. Browsers reload and lose connections.
- **Decision:** `GET /stream` sends events. The graph runs in its own task and writes to a queue that the
  response reads. If the browser leaves, the task still finishes and saves the question.
- **Alternatives:** WebSockets (two directions, which we do not need, and harder to run behind proxies), or
  stopping the work with the connection, which was the first version. In Docker it left the interview
  blocked for a moment after a reload and paid for the same question twice.
- **Consequences:** a stream opened during the work waits up to 30 seconds for it. Feedback comes as the
  normal response of `POST /answer`, not as an event, so a failed request can simply be sent again.

## 29. Mastery is a moving average

- **Context:** each answer should change how well a topic is known, recent ones more.
- **Decision:** new mastery = old + 0.3 × (score − old), from 0 to 100, in one SQL statement.
- **Alternatives:** the mean of all answers (early mistakes would stay for ever), or a statistical model of
  knowledge (hard to explain).
- **Consequences:** after about five answers the first one hardly counts. Practice mode (Phase 6) adds when
  a topic is due again.

## 30. TypeScript 5.9 and ESLint 9 instead of the newest majors

- **Context:** rule 10 of the brief asks for current versions. TypeScript 7 and ESLint 10 exist.
- **Decision:** stay one major behind for both. typescript-eslint, openapi-typescript and the accessibility
  rules did not support the new ones when the client was set up.
- **Alternatives:** upgrade and give up type-aware linting and generated API types.
- **Consequences:** upgrade when these three packages allow it. Nothing in our code depends on the old
  versions.

## 31. One token refresh at a time, across all tabs

- **Context:** a refresh token works once, and using it twice ends all sessions (decision 10). A page sends
  several requests at once, and people open several tabs.
- **Decision:** the refresh runs inside `navigator.locks`, a lock the browser shares between all tabs of
  a site. The token is read from localStorage after getting the lock, so a waiting tab finds the new one.
- **Alternatives:** a shared promise (works within one tab only), a grace period on the server in which the
  old token still works (weakens the theft detection), or an httpOnly cookie. The cookie is safer against
  scripts, but Vercel and Render are different sites, so browsers would treat it as a third-party cookie.
  With one own domain for both, it would be the better choice.
- **Consequences:** a script injected into our page could read the refresh token. The defences are the
  content security policy, React's escaping, no raw HTML, and short sessions.

## 32. The content security policy is a meta tag

- **Context:** the policy must name the API address, which differs between laptop and production and is
  known when the client is built.
- **Decision:** the Vite build writes the policy into `index.html`. The other security headers come from
  `vercel.json` and `nginx.conf`.
- **Alternatives:** a header in `vercel.json`, where the address would have to be written by hand.
- **Consequences:** `frame-ancestors` does not work in a meta tag, so `X-Frame-Options: DENY` covers that.
  Inline styles are allowed, because dialogs and toasts position themselves with them.

## 33. Feedback first, then the next question

- **Context:** the server could stream the next question right after the score.
- **Decision:** the user reads the feedback and presses "Next question". Only the first one comes by itself.
- **Alternatives:** continue at once, like a real interviewer. The feedback would scroll away while the
  timer of the next question already runs.
- **Consequences:** an interview feels a little less like a call. Voice mode (Phase 6) may choose
  differently.

## 34. Server data lives in TanStack Query, and there is no global store

- **Context:** the pages share data such as the interview and the list of resumes.
- **Decision:** one query per resource. Answers of the API are written into that cache, so the interview
  room draws what the server returned and never guesses. A failed background refresh keeps the old data on
  the screen. Form drafts and timers are in component state or sessionStorage.
- **Alternatives:** Redux or Zustand, which would be a second copy of the server's data to keep in step.
- **Consequences:** the cache is cleared when the user signs out, so the next user of the computer sees
  nothing of it.

## 35. Rate limits use the address that the proxy wrote

- **Context:** The per-IP limits used the address that uvicorn takes from `X-Forwarded-For`. On the
  first deploy, 13 logins with 13 invented `X-Forwarded-For` headers all got through, where the limit
  is 10. Without the header, the 11th was refused. Render passes on what the visitor sent and only
  appends to it, and the first entry wins.
- **Decision:** The setting `CLIENT_IP_HEADER` names a header to read instead. On Render it is
  `CF-Connecting-IP`, which Cloudflare, in front of our service, writes for each request. It
  is empty by default, because without such a proxy anyone could send the header.
- **Alternatives:** Trusting only the known proxies in `X-Forwarded-For`: needs Cloudflare's list of
  address ranges in our settings, and the limits would break silently when it changes. Only per-email
  limits: registering and guessing one password for many accounts would be unlimited.
- **Consequences:** The setting belongs to the host. After moving to another one, repeat the check in
  `docs/deployment.md`, step 4.

## 36. Recordings are uploaded as WAV, and only turned into text

- **Context:** transcription is paid by the minute. Browsers record WebM or MP4, where a small file can be
  very long, and the server cannot see the length without decoding it. The brief has `answer-audio`
  transcribe and score in one step.
- **Decision:** the client converts the recording to WAV with 16 kHz, one channel and 16 bits. The server
  accepts only that, so the size proves the length. The route returns the text. The user checks it and sends
  it as an answer.
- **Alternatives:** (a) decoding on the server with ffmpeg: a large program in the image that reads hostile
  files; (b) trusting the length the client claims: anyone can claim one second; (c) scoring at once: a
  misheard word would cost points.
- **Consequences:** uploads are larger, up to 3.8 MB for two minutes. Pauses can later be measured from the
  samples, without timestamps from the model (Phase 6.6).

## 37. Practice repeats topics, not single questions

- **Context:** the brief asks for a simplified SM-2 and five questions a day from weak topics.
- **Decision:** each topic has an ease, an interval and a due date. The set mixes three topics. A good answer
  before the topic is due does not move the date; a bad one does. Practice answers have their own table,
  `practice_answers`, which the brief's data model does not have: without it there would be no feedback to
  look back at, no streak and no way to avoid repeated questions.
- **Alternatives:** a schedule per question, as in flashcard apps. With 80 questions and free answers it
  would train the memory for our texts.
- **Consequences:** one lucky answer can send a topic away for a while. It starts with one day, so the damage
  is small. The set is cached under the date and the number of finished interviews, so a new interview
  brings a new set that keeps what was answered today.

## 38. Every visitor gets a private demo account

- **Context:** the brief has one demo user with a password from the environment and a seed script.
- **Decision:** `POST /auth/demo` creates a new account with a sample resume, job, match and three finished
  interviews. It has no password and an address that cannot receive mail. New demo accounts delete those that
  are older than a day. Five per hour and address, three interviews a day each.
- **Alternatives:** the shared user. Each visitor would see what the others typed, the daily limit would be
  used up by the first ones, and password, name and deletion would need special rules.
- **Consequences:** no seeding, no secret (`DEMO_PASSWORD`, `scripts/seed_demo.py` and `ADMIN_EMAIL` are
  gone). Opening the demo writes about 20 rows. The scores in the sample are written by hand in
  `knowledge/demo.json`, and the notice on every page says that it is sample data.

## 39. The first admin is made with one SQL statement

- **Context:** someone has to be the first admin. The brief has `ADMIN_EMAIL` for a seed script.
- **Decision:** `UPDATE users SET role = 'admin'` in the database (`deployment.md`, step 9).
- **Alternatives:** giving the role to whoever registers with the configured address. We do not verify
  addresses, so a stranger could register with it first.
- **Consequences:** only people who can write to the database can make admins.

## 40. The cache hit rate counts only what can be cached

- **Context:** the usage table has a row per model call, and most features never look into the cache.
- **Decision:** the rate on the admin page is hits divided by lookups, for searches and matches only. A search
  answered from the cache writes a row too, with `cache_hit` and no cost.
- **Alternatives:** hits divided by all calls. It would fall when people answer more questions, although the
  cache works the same.
- **Consequences:** the number says how often an embedding was saved. It says nothing about the cost of
  scoring, which is the largest part.

## 41. Quiz answers are sent one by one

- **Context:** the brief has `POST /quizzes/{id}/submit` with all answers. Practice mode shows the explanation
  after each question, so the right option would have to be in the browser before the end.
- **Decision:** `POST /quizzes/{id}/answer` for one question, in both modes. The right option comes back in
  practice mode with the answer, in timed mode after the last one. The quiz finishes by itself.
- **Alternatives:** one submit for timed mode and single answers for practice mode, which is two ways to do
  the same. Or one submit for both, with the solutions in the browser.
- **Consequences:** one request per question. A reload goes on where it was. The seconds per question are
  counted in the browser, so the timed score is honest only if the user is.

The lists are `GET /questions` and `GET /quizzes`, like all others, and not `/questions/important` and
`/quizzes/history`. Looking at an answer is not logged, because nothing would use it.

## 42. 100 quiz questions are in the repository, the model adds more

- **Context:** quizzes must work offline, in tests and on the live site without a paid model.
- **Decision:** `knowledge/quizzes.json` has ten questions per topic, each with the note that proves it. The
  ingest script loads them as approved. The model writes new ones only if a practice quiz has too few of the
  chosen difficulty. If it cannot, other difficulties fill the gap, or the quiz is shorter.
- **Alternatives:** questions written by the model only, as a script run once. They would need the same
  review, and the first user of an empty topic would wait.
- **Consequences:** the fake provider writes no questions at all, since random text would look like a bug. A
  timed quiz uses only reviewed questions.

## 43. A generated question has to be solved by a second call

- **Context:** models write questions with two right answers, or with an answer that is not in the source.
- **Decision:** fixed rules first, then a cheaper model gets the notes and the question without the marked
  option and names all correct ones. Only exact agreement counts. What passes waits for an admin and is used in
  practice mode until then, with a label. 20 generations a day for all users together.
- **Alternatives:** asking "is this answer supported?", which models tend to confirm. Or only a person, so new
  questions would appear days later.
- **Consequences:** two calls per generation. Measured on 2026-12-05: all 150 questions written on 10 topics
  passed both checks, for $0.16. A checker of the same model family tends to agree with the writer, so the
  check catches little here; of 20 sampled questions an AI review found 20 correct, the owner's own check is
  still open (`eval/results/quiz.json`). The admin review stays the real safeguard.

## 44. Quiz questions are never deleted

- **Context:** a finished quiz shows its questions again. Notes and quiz questions change.
- **Decision:** what disappears from `quizzes.json` becomes `rejected`. Generated questions go back to
  `pending` when a note they cite changes or disappears. `kb_version` only records when a question was
  written.
- **Alternatives:** copying questions and options into each attempt, or using only questions of the newest
  `kb_version`, which would throw away all of them for one corrected typing error.
- **Consequences:** a corrected question also looks corrected in old quizzes, while their score stays.

## 45. The search in the question bank is simpler than the one for interviews

- **Context:** the retriever can rerank and diversify. A person who searches wants fast results.
- **Decision:** the same hybrid search, without the cross-encoder and without MMR, at most ten results. The
  filter for the user's own marks is applied afterwards, because the index holds no user data.
- **Alternatives:** all stages, as in interviews. Or a plain text search in Postgres, which misses other
  wordings.
- **Consequences:** with a filter on marks, a search can return less than there is. 30 searches or revealed
  answers a minute per user.

## 46. A weak quiz brings the topic back, a good one does not push it away

- **Context:** quizzes change the score of a topic, like interviews and practice. Only practice moves the date
  of the next review (decision 37).
- **Decision:** with half or less correct, the topic is due at once. Otherwise the date stays.
- **Alternatives:** treating a quiz like a practice answer. Choosing one of four is easier than explaining, so
  a good quiz would hide a topic for weeks too early.
- **Consequences:** the daily practice can contain a topic a few minutes after a bad quiz.

## 47. Pauses are measured in the recording itself

- **Context:** the brief wants pace, filler words and long pauses. The speech-to-text model returns text, but
  no times for words.
- **Decision:** the server measures the loudness of the WAV ten times a second. Quieter than a tenth of the
  95th percentile, and at least below a fixed noise level, counts as silence. Duration runs from the first to
  the last sound. `POST /answer-audio` stores only the numbers with the open turn; `more=true` adds a
  recording to the earlier ones of the same answer.
- **Alternatives:** an older speech model with word times, which costs more and transcribes worse. Measuring
  in the browser, which the server could not check.
- **Consequences:** a noisy room makes pauses shorter than they were. The numbers belong to the turn, so a
  typed answer after a recording removes them.

## 48. No pace without a real transcript

- **Context:** the fake provider returns sample text for every recording.
- **Decision:** with the fake provider the word count is empty, and so are pace and filler words per minute.
  Below five seconds of speech there is no pace either.
- **Alternatives:** counting the sample text, which would show an invented number.
- **Consequences:** the live site, on the fake provider, shows duration and pauses only. The demo data has
  times and real answer texts, so it shows a pace.

## 49. The speech-to-text model is asked to keep filler words

- **Context:** speech models tend to clean up "um" and "uh", and then nothing is left to count.
- **Decision:** the transcription request has a short prompt with filler words in it, which OpenAI documents
  as a way to keep them.
- **Alternatives:** none without word-level audio analysis.
- **Consequences:** not tried with the real model yet. If it still drops them, the filler count is too low,
  never too high. Checked in Phase 8.

## 50. No live pace indicator

- **Context:** the brief asks for a small live pace indicator in voice mode.
- **Decision:** none. Words are only known after the recording is transcribed, so the pace is shown right
  after each recording, then per answer and in the report.
- **Alternatives:** guessing words from loudness while the user speaks, which would look precise and is not.
- **Consequences:** a small deviation from the brief, recorded here.

## 51. A coding problem is rated as a whole

- **Context:** a problem gets up to three follow-ups. Each answer adds to the earlier ones.
- **Decision:** the evaluator rates everything said about the problem so far, with its own rubric (approach,
  complexity, edge cases, communication). The last answered turn is the score of the problem. A hint anywhere
  in the problem costs its point in all later ratings. A skipped follow-up changes neither the score nor the
  topic mastery.
- **Alternatives:** averaging the turns, which would count the first answer several times and punish a
  candidate who explains step by step.
- **Consequences:** the report lists every turn with its own score, but only the last answered one counts.

## 52. Coding problems: their own text, a fixed order of follow-ups, only DSA notes

- **Context:** a model asked to "ask this problem" may change it, and the brief wants complexity, then edge
  cases, then a better way.
- **Decision:** the problem is streamed word for word from `questions.json`. Follow-ups come in a fixed order,
  each skipped if its rating already shows it is covered, and a candidate with an approach that fails gets
  the next problem. Notes for a problem are searched only among the DSA notes, because the story of a problem
  ("a string of brackets") found notes on Python strings.
- **Alternatives:** letting the model choose the next follow-up freely, which is harder to test and to explain.
- **Consequences:** `ingest.py` refuses a problem without approaches, edge cases, hint and optimisation
  question. The owner reviews the twenty problems.

## 53. `scores` has `overall` and `ratings`

- **Context:** questions and coding problems are rated by different things.
- **Decision:** the API returns `{overall, ratings: {name: value}}`. The database keeps the flat JSON it had,
  and the schema converts it.
- **Alternatives:** a second field only for problems, so every reader would need to know both.
- **Consequences:** a breaking change of the API, made while the only client is our own and changed in the
  same pull request.

## 54. Resume bullets are checked by code

- **Context:** the brief forbids invented numbers and skills. A prompt alone does not guarantee that.
- **Decision:** after the model, `matcher.honest` replaces every number that is not in the resume with `[X]` or
  `[X%]`, drops a bullet that names a skill the resume does not have, and empties an "original" line that is
  not in the resume. The result is stored with the match and written again only on request.
- **Alternatives:** trusting the prompt, or asking a second model to check, which costs a call and can be
  wrong too.
- **Consequences:** a skill that our list does not know and the job does not ask for is not caught. Words like
  "go" or "react" count as skills only with a capital letter inside a sentence.

## 55. A faster start: one Python process, and slow libraries later

- **Context:** Render's free instance sleeps when idle, and the first visitor waits until the API has started
  again. With a tenth of a CPU, Python spends most of that time importing libraries: `import app.main` took
  about 90 seconds in Docker with `--cpus 0.1`. The start command also ran `alembic upgrade head` in a second
  Python process first, which imported SQLAlchemy, psycopg and our models once more.
- **Decision:** the API runs the migrations itself, at the start of its lifespan and before the first request
  (`app/main.py`), so the code still never meets an old schema. The OpenAI library and the PDF and DOCX
  readers are imported inside the functions that use them; the fake provider never needs OpenAI. The search
  models and these libraries load in a background thread right after the start. Measured with
  `--cpus 0.1 -m 512m` from `docker run` to "Application startup complete", two runs each on 2026-12-05:
  113 and 113 seconds before, 70 and 79 seconds after. These are Docker numbers on a laptop; Render's logs
  showed 33 seconds between the migration and the start of uvicorn before the change.
- **Alternatives:** loading LangGraph and qdrant-client lazily too. A test with empty stand-ins showed another
  20 seconds or so, but LangGraph is the interview itself and qdrant-client imports fastembed whenever it is
  installed, so the imports would spread through the agent and search code. A host that does not sleep is
  the real fix (`deployment.md`, upgrade path).
- **Consequences:** the first upload or real model call after a start can wait for an import if it comes
  before the background thread has finished. A test checks that importing the app does not load these
  libraries, so a new top-level import is caught.

## 56. The reranker is off by default, because the evaluation showed it does not help

- **Context:** the brief asks to keep each retrieval technique only if the evaluation shows it helps. The
  first real run (2026-12-05, `text-embedding-3-small`, 50 queries, `eval/results/retrieval.json`) measured:

| Pipeline | Notes recall@5 | Notes MRR | Questions recall@5 | Questions MRR | Median search |
| --- | --- | --- | --- | --- | --- |
| hybrid (RRF) | 0.92 | 0.79 | 0.68 | 0.46 | 323 ms |
| hybrid + MMR (now the default) | 0.91 | 0.78 | 0.68 | 0.46 | 333 ms |
| hybrid + reranker | 0.90 | 0.79 | 0.52 | 0.42 | 1234 ms |
| hybrid + reranker + MMR (the old default) | 0.88 | 0.78 | 0.53 | 0.42 | 1315 ms |

- **Decision:** `RERANKER=none` is the default everywhere, not only on Render. `local` stays as an option,
  and `run_eval.py` switches it on for its own rows, so the comparison can be repeated after any change.
  MMR stays: it costs 0.01 of notes recall, nothing for questions, and about 10 ms, and it gives the
  interviewer less repetitive material.
- **Alternatives:** keeping the reranker for notes only, where it raises MRR by about 0.01 and lowers recall,
  for over a second per search on a laptop CPU. A larger reranking model or a hosted one, which costs memory
  or money without evidence that it would do better on this content. `ms-marco-MiniLM` was trained on web
  search queries and passages, not on interview questions with key points.
- **Consequences:** a new question arrives in 0.99 s on average instead of 1.46 s (`performance.json`, three
  interviews each). The API no longer needs the model at run time, though the Docker image still contains it
  so the switch works without internet. Two runs on the same day gave notes MRR 0.77 and 0.79 for the same
  hybrid setup, so differences of about 0.02 are within run-to-run noise and do not decide anything.

## 57. An admin approves each account before it can use the AI

- **Context:** with the real model, every interview costs money (about $0.023, `eval/results/performance.json`).
  Anyone can sign up on the live site, and "Try demo" makes a new account per click, so a stranger could spend
  the owner's OpenAI budget. Rate limits slow this down per account, not across many accounts.
- **Decision:** `users.is_approved`, false for new accounts. Routes that call a model (resume and job upload,
  matching, bullet suggestions, starting and answering interviews, practice answers) depend on
  `require_ai_access` and answer 403 with a clear message; new quiz questions are not written for such accounts,
  quizzes from existing questions still work. Admins pass always. Demo accounts can look around but never use
  the AI, so the demo's daily interview limit is gone. Admins approve and remove access on the admin page.
  Existing accounts were approved by the migration. `NEW_USERS_NEED_APPROVAL=false` turns the step off for
  local tests and the browser journeys in CI.
- **Alternatives:** a global daily budget for all users (one stranger could still use it up for everyone), an
  invite code (shared codes leak, no way to stop one person), or only closing sign-up (no way for a recruiter
  to ask for access).
- **Consequences:** new users wait for a person, and nothing tells the admin yet that someone is waiting:
  email from Render is not set up (`deployment.md`). The demo shows sample reports but cannot start an
  interview; to show the real thing, the owner approves the visitor's own account.

## 58. A project deep-dive asks about every project, and never the same angle twice

- **Context:** the brief planned a deep-dive around one or two projects. Trying it on the live site, the owner
  got only one project and questions that came back: the offline resume reader kept only the first project,
  the plan used one project for up to three questions and two at most, a project with more than five
  questions went through the five angles again, and the offline follow-up was always the same sentence.
- **Decision:** at the owner's request, the interview uses every project on the resume, one after the other,
  with the questions shared out evenly. Each project has at most one question per angle (five); further
  question slots get the topics of the role, as when the resume has no projects. Projects start at different
  angles, so mixed interviews with one question per project do not all ask about design choices. The offline
  reader finds every project under "Projects" (a name line, then bullets or one line of summary), and the
  offline follow-up asks about the angle's hint, then for an example or a measurement.
- **Alternatives:** keep two projects and only stop the repeats (not what the owner asked for), or let the model
  invent more angles (costs a call and cannot be tested with the fake provider).
- **Consequences:** with many projects and few questions, each project gets one or two questions and less
  depth. The offline reader is still a rough heuristic; the real model reads projects from any layout.

## 59. Longer interviews and quizzes: 10, 20 or 30 questions

- **Context:** the owner wanted to choose 10, 20 or 30 questions. Interviews allowed at most 15 (20 in the
  database) and quizzes 5 to 15, as the brief said. The bank has eight questions per topic, so a long interview
  on one topic would run out and repeat questions.
- **Decision:** custom interviews offer 3, 5, 10, 20 or 30 questions (the API and the database allow 1 to 30,
  migration 0006); quizzes offer 10, 20 or 30 (the API allows 5 to 30). A DSA round stays at 1 to 5 problems,
  and an HR round at 3, 5 or 8 questions, because the bank has eight HR questions. When the plan has used every
  question of a topic, it borrows an unused question from another topic of the role before it would repeat one.
- **Alternatives:** write more questions for the bank first (better, but needs the owner's review of new
  content), or allow repeats in long interviews (what the owner complained about).
- **Consequences:** with the real model, cost grows with the number of questions, so a 30-question interview
  costs roughly five times a 6-question one, follow-ups on top. A timed quiz gives 30 to 45 seconds per
  question, so 30 questions take up to about 23 minutes. More bank questions would keep long interviews closer
  to their topics.

## Scalability notes: what breaks at 10x and 100x users

Documented, not built: today one free instance is enough. Numbers in brackets are today's settings.

| Load | What breaks first | The fix |
| --- | --- | --- |
| 10x (a few hundred users a day) | The free Render instance: 0.1 CPU, sleeps when idle, one process. Rate limits and the cache live in its memory without `REDIS_URL`. | A paid instance that does not sleep, or the small VM of `deployment.md`. Set `REDIS_URL` (Upstash) so limits and cache survive restarts. |
| 10x | Database connections: 5 per process for SQLAlchemy plus up to 4 for LangGraph's checkpointer, against Supabase's pooler limit. | Use the session pooler as now, keep pools small per instance, add instances rather than connections. |
| 100x (thousands a day, many at once) | One instance cannot hold enough open SSE streams and model calls. | Several API instances behind a load balancer. Nothing important is kept in process memory: interview state is in LangGraph's Postgres tables, the lease on a session is a database row, so any instance can serve any request. Redis then becomes required, or every instance has its own limits and cache. |
| 100x | Transcription and evaluation run inside the request (6 s average for an evaluation). | A job queue with workers for transcription and quiz generation; the API returns at once and the client waits on the stream it already has. |
| 100x | OpenAI rate limits and cost per organisation. | Per-plan limits per user, the approval of decision 57, a monthly spending limit at OpenAI, a cheaper model for the evaluator where the evaluation shows it is good enough. |
| 100x | Reads for dashboards and reports compete with interview writes. | A read replica for dashboards and the admin's usage page; the report is already stored as JSON when an interview ends. |
| Larger knowledge base | Qdrant Cloud's free cluster (1 GB). | A paid cluster or self-hosted Qdrant; the index is rebuilt from Postgres with `ingest.py --rebuild` and switched by alias without downtime. |
