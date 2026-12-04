# Phase 1: Backend core and authentication

## What we built and why

Everything each later feature stands on: settings, database, accounts, limits, logs, and one door to
the language model. Getting ownership, tokens and errors right now is cheap. Changing them after ten
features depend on them is not.

## Key concepts

- **Hashing passwords:** argon2id is slow and uses memory on purpose. One login does not notice, but
  guessing billions of passwords becomes expensive. Each hash has its own random salt.
- **JWT:** signed, not encrypted. Anyone can read it, nobody can change it without the secret. We pin
  the algorithm, because an attacker could otherwise send a token that says "algorithm: none".
- **Access and refresh tokens:** the access token is checked without looking up the token, so it must
  be short-lived. The refresh token is stored, so it can be revoked.
- **Rotation with reuse detection:** a refresh token works once. If it arrives twice, either the user
  or a thief has an old copy. We cannot tell which, so every session ends.
- **Row lock (`FOR UPDATE`):** two requests with the same token could both read "not used yet". The
  lock makes the second wait and then see "used".
- **Timing leak:** if an unknown email answered faster than a wrong password, an attacker could list
  our users with a stopwatch. So an unknown email also verifies a (dummy) hash.
- **Fixed-window rate limit:** count requests per key and minute, reject above the limit.
- **Dependency injection:** a route declares `user: CurrentUser`, and FastAPI runs the check first.
  Forgetting the check means not having the user at all.
- **Middleware:** code around every request. The order matters: the request id must be outermost, so
  that even a rejected request has one.
- **Migration:** a versioned script that changes the database. Every environment runs the same ones.
- **Failing open:** when the cache is down, the app continues without it. Rate limits fall back to
  memory instead, because dropping them would remove a protection.

## Files to read, in order

1. `server/app/config.py`
2. `server/app/db.py`, then `server/app/models.py` next to `docs/database.md`
3. `server/app/security.py` (the most important file of this phase)
4. `server/app/deps.py`
5. `server/app/routes/auth.py`, then `server/app/routes/users.py`
6. `server/app/middleware.py`, then `server/app/main.py`
7. `server/app/services/cache.py`, then `server/app/services/llm.py`
8. `server/tests/conftest.py`, `test_auth.py`, `test_access.py`

## Rejected alternatives

- **slowapi:** decision 8.
- **Server-side sessions or long-lived tokens:** decision 10.
- **Rolling back a transaction after each test:** decision 12.
- **A repository layer between services and SQLAlchemy:** it would only forward calls.
- **Our own retry loop for OpenAI:** the SDK already retries with exponential backoff and jitter. Our
  tests prove it does.

## Interview questions

1. **Why two tokens?** The access token is sent often and is short-lived. The refresh token is sent
   rarely and can be revoked. One token could not be both cheap to check and easy to revoke.
2. **What happens if a refresh token is stolen?** Whoever uses it second triggers reuse detection, and
   all sessions end. The user logs in again and the thief is out.
3. **Why hash reset tokens but use SHA-256, not argon2?** A leaked database must not contain working
   links. Slow hashing protects guessable secrets; a random signed token cannot be guessed.
4. **How do you prevent user enumeration?** Same message and same work for every login failure. For
   forgotten passwords the lookup runs after the response is sent. Registration does reveal it, which
   is a decision we wrote down.
5. **401 or 403?** 401: we do not know who you are. 403: we know, and you may not. For another user's
   data we answer 404, so you do not learn that it exists.
6. **Why does `/ready` check the database but `/health` not?** The host restarts the process when
   `/health` fails, and a restart does not repair a database.
7. **Why put the reset token after `#` in the link?** Browsers do not send that part to the server, so
   it cannot end up in access logs.
8. **Why is usage logged in its own transaction?** The money is spent even if the request then fails
   and rolls back.
9. **How do you test OpenAI code without calling OpenAI?** Two levels: a fake provider for the app, and
   for the provider itself the real SDK against a fake HTTP transport, which can also return 429s.
10. **Why must you read generated migrations?** The first one silently left out a foreign key between
    two tables that point at each other.

## Exercise

Remove `.with_for_update()` in `rotate_refresh_token` and run
`uv run pytest -k two_refreshes`. Then change the test to a single round and run it several times.
Explain why it sometimes passes although the code is wrong, then put both back.
