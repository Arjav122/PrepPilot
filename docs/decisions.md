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

## 7. Voice output: OpenAI's text-to-speech endpoint is going away (open)

- **Context:** the brief has the server stream an mp3 of each question from a text-to-speech
  model. On 2026-12-04 the docs list `tts-1`, `tts-1-hd` and `gpt-4o-mini-tts` for shutdown on
  **6 January 2027**. The named replacement, `gpt-realtime-2.1-mini`, works only through the
  Realtime API, not `/v1/audio/speech`. `whisper-1`, the only model documented with word
  timestamps, shuts down on 26 February 2027.
- **Proposal:** make the browser's `speechSynthesis` the default voice (free, no server work; the
  brief already has it as the fallback) and keep `synthesize()` in the provider interface so a
  hosted voice can be added. `OPENAI_TTS_MODEL` is therefore empty by default.
- **Alternatives:** (a) the Realtime API: better voice, but a more complex integration at a
  higher cost; (b) another vendor's text-to-speech: simple, but one more account and key.
- **Consequences:** voice quality depends on the user's browser. Speaking analytics skip the
  long-pause metric when the transcript has no timestamps, as the brief already allows.
- **Status:** open. To be decided before Phase 6 starts; nothing earlier depends on it.
