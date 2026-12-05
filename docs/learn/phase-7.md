# Phase 7: Hardening, end-to-end tests

## What we built

```text
Faster start     migrations inside the API's startup, slow libraries loaded later or in the background
Browser tests    Playwright journeys against the Docker stack: sign-up to report, practice, delete account
Accessibility    axe on every page the journeys visit, at phone, tablet and desktop width; keyboard login
Security review  every item of the brief's system design list mapped to its code and test (architecture.md)
CI               the journeys run in CI, coverage thresholds, a time limit on every job
```

No feature changed for the user, apart from a shorter wait when the free host wakes up.

## Key concepts

**Where a cold start goes.** A sleeping Render instance has to start Python again, and with a tenth of a CPU
most of that time is spent importing libraries. `python -X importtime -c "import app.main"` lists every import
with its time. The old start command also ran `alembic upgrade head` as its own Python process, so SQLAlchemy,
psycopg and our models were imported twice. Now the lifespan runs the migration in the same process, before
the first request. Measured with `docker run --cpus 0.1 -m 512m`: 113 seconds before, 70 to 79 after.

**Lazy imports.** `import openai` at the top of `llm.py` costs seconds even when the fake provider is used. Put
inside `openai_client()`, it runs only when a real call is made; Python keeps the module in `sys.modules`, so
the cost is paid once. The `openai_errors()` context manager does the same for catching `OpenAIError`. A test
starts a fresh Python and checks that `import app.main` does not load `openai`, `pypdf` or `docx`, so a new
top-level import cannot creep back unnoticed.

**Warming up in the background.** After the migration, the lifespan starts `asyncio.to_thread(warm_up)` without
waiting for it: the API answers at once, and the BM25 model and the libraries load in a thread. A request
that needs one of them earlier just loads it itself. Not everything can be deferred: qdrant-client imports
fastembed by itself whenever it is installed, so making our own fastembed import lazy would have saved
nothing. Measuring first showed that.

**End-to-end tests.** Unit tests check one function, API tests check one route. A journey drives a real
browser through the real client, API, Postgres and Qdrant, the way a user would. Playwright finds elements by
their role and accessible name (`getByRole("button", { name: "Send answer" })`), which is also how a screen
reader finds them, so a test breaks when the page becomes harder to use, not when a CSS class changes. Each
journey signs up its own user, so the journeys can run in parallel and in any order.

**Automated accessibility checks.** axe-core checks the page in the browser against WCAG rules that a program
can decide: text contrast, labels on fields, valid ARIA, names for buttons and images. It cannot judge
whether the keyboard order makes sense, so one test logs in with Tab and Enter alone. To be sure the check
really fails when it should, a throwaway test added an image without alt text, and axe reported `image-alt`.

**Coverage thresholds.** `fail_under = 90` in `pyproject.toml` makes `pytest --cov` fail below 90% of
`app/` and `scripts/`. CI also checks `app/services` alone against the brief's 80%. In CI on 2026-12-05 they
were 98% and 99%. Coverage says which lines ran, not that they were checked well; the threshold only stops
untested code from slipping in.

## Files to read, in order

1. `server/app/main.py`: `migrate`, `warm_up`, `lifespan`
2. `server/app/services/llm.py`: `openai_client`, `openai_errors`
3. `server/tests/test_system.py`: the startup tests
4. `client/playwright.config.ts`, then `client/e2e/helpers.ts`
5. `client/e2e/interview.spec.ts`, `practice.spec.ts`, `account.spec.ts`, `pages.spec.ts`
6. `.github/workflows/ci.yml`: the `stack` job
7. `docs/architecture.md`: "Security review"
8. `docs/decisions.md`: 55

## Rejected alternatives

- **Loading LangGraph lazily too.** Another 20 seconds or so at a tenth of a CPU, but the imports would be
  spread through the agent, which is the heart of the app. A host that does not sleep is the real fix.
- **Journeys against Vite's dev server with a mocked API.** Faster, but then the API, the database and the
  search are not tested together, and the Vitest suite already covers the pages with a fake API.
- **Raising the sign-up limit inside the app for tests.** CI writes `RATE_LIMIT_REGISTER` into `.env`
  instead, so the code and the default stay as they are in production.
- **A dependency audit in CI.** `pip-audit` and `npm audit` were run by hand and found nothing. In CI, a new
  advisory for any dependency would block unrelated pull requests; this is worth adding once the project has
  regular dependency updates.

## Interview questions

1. *Your free host takes a minute to wake up. What did you do about it?* Measured where the time went
   (`python -X importtime`, Docker with `--cpus 0.1`), removed the second Python process for migrations, made
   the OpenAI library and file readers lazy, warmed up the rest in the background: 113 s to about 75 s
   locally. The client shows "Waking up the server" meanwhile.
2. *Why run migrations at startup, and what is the risk?* So the code never meets an old schema, without a
   paid pre-deploy step. With several instances, two could migrate at once; Alembic does not lock, so at that
   size migrations should run as a separate deploy step.
3. *What is a lazy import, and what does it cost?* An import inside the function that needs it. The first
   caller waits for it, and an import error shows up later instead of at start. A test guards that the app
   stays free of these imports at start.
4. *Why test through the browser at all?* To check that the parts work together: the client's request, CORS,
   the API, the database, the search, the streamed question. A unit test cannot catch a wrong URL or header.
5. *How do you keep end-to-end tests from being flaky?* Wait for what the user would see
   (`expect(...).toBeVisible()` retries), never for fixed times; a fresh user per test; the fake provider, so
   answers are deterministic; traces and screenshots on failure.
6. *What does axe find, and what not?* Rules a program can decide: contrast, labels, names, ARIA. Not
   whether the focus order or the wording makes sense. That needs a person and the keyboard.
7. *What does 98% coverage tell you?* That almost every line ran in some test. Not that the assertions are
   good; the security table points to the tests that matter.
8. *How did you check the security list?* Each item mapped to code and a test, plus probes on the live API:
   CORS from another origin, unknown fields, a 13 MB body, the headers.
9. *Why `getByRole` instead of CSS selectors?* It is how users and screen readers find things, so the test
   survives restyling and fails when a button loses its name.
10. *Why a time limit on CI jobs?* A hung job would otherwise use runner minutes for up to six hours and block
    the merge without a clear failure.

## Exercise

Add a fourth journey: start a quiz in practice mode, answer every question, and check the result page with
`expectAccessible`. Then break it on purpose (remove the label of one answer button) and see that axe or the
role query fails.
