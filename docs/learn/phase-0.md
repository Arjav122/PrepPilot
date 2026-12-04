# Phase 0: Foundation

## What we built and why

A repo where every later change is checked automatically, and where one command starts
everything the app depends on. There is almost no product code yet. The point is that Phase 1
starts with linting, types, tests, a Docker image and secret scanning already working.

## Key concepts

- **Docker Compose** starts several containers together. Inside its network, containers reach
  each other by service name (`postgres:5432`); from the laptop you use `127.0.0.1:5432`. That is
  why compose overrides `DATABASE_URL` for the server.
- **Health checks** say when a service is ready, not just started. The server waits for Postgres
  and Qdrant to be *healthy* (`depends_on: condition: service_healthy`).
- **Named volumes** keep database files when a container is replaced. `docker compose down`
  keeps them; `docker compose down -v` deletes them.
- **Multi-stage build:** the first stage has the tools to install packages, the second gets only
  the result. The final image is smaller and has fewer things to attack.
- **Non-root user:** if someone breaks into the app, they are not root inside the container.
- **Lock file** (`uv.lock`) records the exact version of every package, so the laptop, CI and
  production install the same thing. `--locked` fails if it is out of date.
- **App factory:** `create_app()` builds a new app each time, so a test can have its own.

## Files to read, in order

1. `docker-compose.yml`
2. `server/app/main.py`
3. `server/tests/conftest.py`, then `server/tests/test_system.py`
4. `server/Dockerfile`
5. `.github/workflows/ci.yml`
6. `.env.example`
7. `docs/decisions.md`

## Rejected alternatives

- **pgvector instead of Qdrant:** decision 1.
- **The newest Postgres:** decision 2.
- **pip and requirements.txt:** no lock file covering indirect dependencies by default.
- **Starlette's `TestClient`:** with httpx it is deprecated in the installed version. Calling the
  app through httpx's `ASGITransport` is async, like the app.

## Interview questions

1. **What is the difference between liveness and readiness?** Liveness: the process runs.
   Readiness: it can serve traffic because its dependencies work. If liveness checked the
   database, a database outage would make the host restart healthy API processes.
2. **Why bind ports to 127.0.0.1?** `5432:5432` listens on all interfaces, so others on the same
   Wi-Fi could reach a database with a default password.
3. **Why does the Dockerfile copy `pyproject.toml` and `uv.lock` before the code?** Docker caches
   layers. Code changes often, dependencies rarely, so the install layer is reused.
4. **Why `exec` in the start command?** It replaces the shell with uvicorn, so uvicorn receives
   the stop signal and shuts down cleanly.
5. **Why scan the whole git history for secrets?** A secret deleted in a later commit is still
   in the history and still leaked. It must be rotated, not just removed.
6. **What does CI check that your laptop does not?** A clean machine: no leftover files, no
   packages installed by hand, Linux instead of Windows.
7. **Why a `.gitattributes` with `eol=lf`?** Windows may check files out with CRLF line endings,
   which breaks shell scripts inside Linux containers.
8. **What does mypy strict mode add in a dynamic language?** Every function must state its types,
   so calling it wrongly fails in CI rather than in production.

## Exercise

Stop Qdrant (`docker compose stop qdrant`) and open `/health`. It still says `ok`. Explain why
that is correct, then write down what `/ready` should return in the same situation. Phase 1
builds it.
