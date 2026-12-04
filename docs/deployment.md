# Deployment

Status: **not deployed yet.** These steps were written from the hosts' documentation on
2026-12-04. Labels in the dashboards may differ a little; this file is corrected during the first
real deploy.

| Part | Host | Free tier (2026-12-04) | Watch out |
|---|---|---|---|
| API | Render | 0.1 CPU, 512 MB RAM, 750 hours a month | sleeps after 15 minutes idle, about a minute to wake; blocks SMTP ports 25, 465 and 587 |
| Postgres | Supabase | 500 MB | paused after 1 week without activity |
| Vectors | Qdrant Cloud | 1 GB RAM, 4 GB disk, no card needed | suspended after 1 week unused, **deleted after 4 weeks**; keys expire after 90 days by default |
| Web client | Vercel (Hobby) | for personal projects | the API address is built in, so changing it needs a new build |
| Redis (optional) | Upstash | 250 MB, 500,000 commands a month | skip it until there is more than one API instance |

Losing the Qdrant cluster is not losing data. Create a new one and rebuild it from Postgres
(step 5).

Never put a password or key in the repo, an issue or a chat. Copy it from one dashboard into the
next one.

## 1. Supabase

1. Sign up at https://supabase.com and create a project. Pick the region closest to your users, and
   the same area for every other service.
2. Let it generate the database password and save it in your password manager. A password with only
   letters and digits avoids having to percent-encode it in the URL.
3. Turn off the Data API: project, **Integrations**, **Data API**, **Enable Data API** off. The app
   uses only the database. Left on, Supabase would offer our tables through a second public API.
4. Check the Postgres version under project settings. If the major version is not 17, tell Claude,
   because local and CI use 17.
5. Click **Connect** and copy the **Session pooler** string (port 5432). Not the direct one, which
   is IPv6 only on the free tier, and not the transaction pooler (port 6543).
6. Put the password into it and add `?sslmode=require` at the end. This is `DATABASE_URL`.

## 2. Qdrant Cloud

1. Sign up at https://cloud.qdrant.io and create a **free** cluster in a nearby region.
2. Copy the cluster URL and add `:6333`. This is `QDRANT_URL`.
3. On the cluster page, **API Keys**, **Create**. It is shown once. This is `QDRANT_API_KEY`. Note
   the expiry date in your calendar.

## 3. Render

1. Sign up at https://render.com with GitHub and allow access to the PrepPilot repository only.
2. **New**, **Web Service**, choose the repository. Branch `main`, language **Docker**, root
   directory `server`, instance type **Free**.
3. Under advanced settings, health check path: `/health`. Not `/ready`: a database outage should not
   make Render restart the API. Set auto-deploy to run only after CI checks pass, if offered.
4. Add the environment variables:

| Variable | Value |
|---|---|
| `APP_ENV` | `production` |
| `DATABASE_URL` | from step 1 |
| `QDRANT_URL`, `QDRANT_API_KEY` | from step 2 |
| `JWT_SECRET` | output of the command below |
| `LLM_PROVIDER` | `fake` for now |
| `RERANKER` | `none`: it needs far more CPU than the free tier has (decision 17) |
| `CORS_ORIGINS`, `PUBLIC_APP_URL` | `http://127.0.0.1:5173` until step 6 |
| `FORWARDED_ALLOW_IPS` | `*`, so the API knows that the visitor came over HTTPS |
| `CLIENT_IP_HEADER` | `CF-Connecting-IP`, the visitor's address for the rate limits (decision 35) |

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

5. Create the service. The container applies the migrations, then starts the API.

## 4. Check it

Replace the address with yours:

```powershell
$api = "https://YOUR-SERVICE.onrender.com"
Invoke-RestMethod "$api/health"
```

```powershell
Invoke-RestMethod "$api/ready"
```

Then register and log in at `/docs`.

**Check that rate limits cannot be dodged.** Render keeps an `X-Forwarded-For` header sent by the
visitor, so a visitor can invent a new address for every request. That is why `CLIENT_IP_HEADER` is
set. This sends 12 logins with invented addresses; the last ones must be 429:

```powershell
1..12 | ForEach-Object { curl.exe -s -o NUL -w "%{http_code} " -X POST "$api/api/v1/auth/login" -H "Content-Type: application/json" -H "X-Forwarded-For: 203.0.113.$_" -d "{`"email`":`"nobody$_@example.com`",`"password`":`"x`"}" }
```

If they are all 401, `CLIENT_IP_HEADER` is missing or wrong. The per-email login limit works either
way.

## 5. Load the knowledge base

Run this once from your laptop, and again after changing anything in `server/knowledge/`. It uses the
code on your laptop and writes to the production stores. Put the production values into this
terminal only, not into `.env`, and close the terminal afterwards:

```powershell
cd server
$env:DATABASE_URL = Read-Host "Supabase DATABASE_URL"
$env:QDRANT_URL = Read-Host "Qdrant Cloud URL"
$env:QDRANT_API_KEY = Read-Host "Qdrant Cloud key"
$env:LLM_PROVIDER = "fake"
uv run python -m scripts.ingest
```

`LLM_PROVIDER` must be the same as on Render. Run it again after changing it there, because vectors
of two models cannot be mixed (decision 16). If the Qdrant cluster is gone, create a new one and add
`--rebuild`.

## 6. Vercel

1. Sign up at https://vercel.com with GitHub and the **Hobby** plan. Allow access to the PrepPilot
   repository only.
2. **Add New**, **Project**, import the repository. Root directory: `client`. The framework (Vite) and the
   build command are detected.
3. Add the environment variable `VITE_API_URL` with the Render address, for example
   `https://YOUR-SERVICE.onrender.com`, without a slash at the end. It is public: it ends up in the page.
4. **Deploy**, and copy the address of the site.
5. Back in Render, set `CORS_ORIGINS` and `PUBLIC_APP_URL` to that address, without a slash at the end.
   Render restarts the API. Without this step the browser blocks every request.

Vercel also builds a preview for every pull request. Previews have other addresses, which the API does
not accept, so only the main site works. That is intended.

## 7. Check the whole journey

1. Open the site in a private window. After a quiet time it says that the server is waking up.
2. Sign up, upload a resume, paste a job description, and wait for the match score.
3. Start an interview, answer two questions, press "End interview" and read the report.
4. Reload during a question. The same question must come back.
5. Open the site on a phone.

## Email

Password-reset emails need an SMTP provider, and Render's free tier blocks the usual ports. Options,
to be decided before launch: a provider that also listens on another port such as 2525 (whether
Render allows it is not documented, so test it), or a provider's HTTPS API. Until then, forgotten
passwords cannot be reset on the live site; everything else works.
