# Deployment

Status: **live since 2026-12-04**, with the offline stand-in for the language model.

| | |
|---|---|
| Website | https://preppilot-peach.vercel.app |
| API | https://preppilot-api-opgf.onrender.com |
| Regions | API and Postgres in Singapore, vectors in Seoul (the closest free region) |

Every merge into `main` deploys both. The steps below were corrected during the first deploy.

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
2. Let it generate the database password and save it in your password manager.
3. Turn off the Data API: project, **Integrations**, **Data API**, **Enable Data API** off. The app
   uses only the database. Left on, Supabase would offer our tables through a second public API.
4. Check the Postgres version under project settings. If the major version is not 17, tell Claude,
   because local and CI use 17.
5. Click **Connect** and copy the **Session pooler** string (port 5432). Not the direct one, which
   is IPv6 only on the free tier, and not the transaction pooler (port 6543).
6. Remove `:[YOUR-PASSWORD]` from it and add `?sslmode=require` at the end. This is `DATABASE_URL`. The
   password goes into a variable of its own, `PGPASSWORD`, which the Postgres driver reads by itself. So it
   is pasted into an empty box, and special characters need no encoding.

## 2. Qdrant Cloud

1. Sign up at https://cloud.qdrant.io and create a **free** cluster in a nearby region.
2. The key appears right after creating the cluster, and only once. This is `QDRANT_API_KEY`. Note the
   expiry date in your calendar. A new one is made on the cluster page under **API Keys**.
3. Copy the cluster URL and add `:6333`. This is `QDRANT_URL`.

## 3. Render

1. Sign up at https://render.com with GitHub and allow access to the PrepPilot repository only.
2. **New**, **Web Service**, choose the repository. If the list is empty, the tab **Public Git Repository**
   works too, including automatic deploys. Branch `main`, language **Docker**, root directory `server`.
   Instance type **Free**: a paid one is preselected.
3. Under advanced settings, health check path: `/health`. Not `/ready`: a database outage should not
   make Render restart the API. Set auto-deploy to run only after CI checks pass, if offered.
4. Add the environment variables:

| Variable | Value |
|---|---|
| `APP_ENV` | `production` |
| `DATABASE_URL`, `PGPASSWORD` | from step 1 |
| `QDRANT_URL`, `QDRANT_API_KEY` | from step 2 |
| `JWT_SECRET` | click **Generate** next to the empty box |
| `LLM_PROVIDER` | `fake` for now |
| `RERANKER` | `none`, the default: it lowered recall in the evaluation (decision 56) and needs far more CPU than the free tier has (decision 17) |
| `CORS_ORIGINS`, `PUBLIC_APP_URL` | `http://127.0.0.1:5173` until step 6 |
| `FORWARDED_ALLOW_IPS` | `*`, so the API knows that the visitor came over HTTPS |
| `CLIENT_IP_HEADER` | `CF-Connecting-IP`, the visitor's address for the rate limits (decision 35) |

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

Do this once, after changing anything in `server/knowledge/`, and after changing `LLM_PROVIDER`, because
vectors of two models cannot be mixed (decision 16). The API loads it itself while starting, so no
password leaves Render:

1. Render, **Settings**, **Docker Command**, and save this. Render splits the text itself, so it must have
   no quotes:

```text
/bin/sh -c alembic upgrade head && python -m scripts.ingest && exec uvicorn app.main:app --host 0.0.0.0 --port $PORT --proxy-headers --no-access-log
```

2. Wait until the log says `Knowledge base version …` and the deploy is live.
3. Empty the field again and save. Otherwise every start takes longer.

If the Qdrant cluster is gone, create a new one and write `scripts.ingest --rebuild`.

After the first time there is an easier way: merge the changed notes, wait for the deploy, and press
**Update the knowledge base** on the admin page (step 9). Its message names how many notes, questions and quiz
questions there are now.

## 6. Vercel

1. Sign up at https://vercel.com with GitHub and the **Hobby** plan. Allow access to the PrepPilot
   repository only.
2. **Add New**, **Project**, import the repository. Root directory: `client`. The framework (Vite) and the
   build command are detected.
3. Add the environment variable `VITE_API_URL` with the Render address, for example
   `https://YOUR-SERVICE.onrender.com`, without a slash at the end. It is public: it ends up in the page.
4. **Deploy**, and copy the address of the site.
5. Back in Render, set `CORS_ORIGINS` and `PUBLIC_APP_URL` to that address, without a slash at the end, and
   save with **Save, rebuild, and deploy**. Without this step the browser blocks every request. Check it
   with the command below; it must print the website's address. In the first deploy the API still used the
   old value after this, and **Manual Deploy**, **Deploy latest commit** helped.

```powershell
curl.exe -si "$api/health" -H "Origin: https://YOUR-SITE.vercel.app" | Select-String "allow-origin"
```


Vercel also builds a preview for every pull request. Previews have other addresses, which the API does
not accept, so only the main site works. That is intended.

## 7. Check the whole journey

1. Open the site in a private window. After a quiet time it says that the server is waking up.
2. Sign up, upload a resume, paste a job description, and wait for the match score.
3. Start an interview, answer two questions, press "End interview" and read the report.
4. Reload during a question. The same question must come back.
5. Open the site on a phone.
6. Press **Try the demo** in another private window. The dashboard must show three interviews.
7. Choose **Voice** in an interview, allow the microphone and record a sentence. While `LLM_PROVIDER` is
   `fake`, a sample text appears that says so.

## 8. Switch to the real model

Costs money per interview. Do it when the owner decides to.

1. At https://platform.openai.com, set a monthly spending limit for the project of the key.
2. In Render, add `OPENAI_API_KEY` and change `LLM_PROVIDER` to `openai`.
3. Load the knowledge base again (step 5).

The speech model is paid by the minute: `PRICE_PER_MINUTE_STT` in `.env.example` has the price we calculate
with. The limits that keep the costs down are in the same file, under `RATE_LIMIT_` and `MAX_`.

## 9. Make yourself an admin

There is no page for this on purpose: nobody can become an admin through the app. Sign up on the site first.
Then open the Supabase project, **SQL Editor**, and run this with your address in lower case:

```sql
UPDATE users SET role = 'admin' WHERE email = 'you@example.com';
```

Reload the site. The menu at the top right now has **Admin**. On your own computer:

```powershell
docker compose exec postgres psql -U preppilot -d preppilot -c "UPDATE users SET role = 'admin' WHERE email = 'you@example.com'"
```

**Letting people use the AI.** A new account can sign in and look around, but interviews, uploads, practice
answers and new quiz questions wait until you approve it (decision 57). Open **Admin**, card **Access to the
AI**: *Waiting* lists new accounts, **Approve** lets one in, and *Approved* has **Remove access**. It takes
effect with the account's next request. Admins need no approval, and demo accounts never get it. For local
tests without this step, put `NEW_USERS_NEED_APPROVAL=false` in your `.env`; never on Render.

## Email

Password-reset emails need an SMTP provider, and Render's free tier blocks the usual ports. Options,
to be decided before launch: a provider that also listens on another port such as 2525 (whether
Render allows it is not documented, so test it), or a provider's HTTPS API. Until then, forgotten
passwords cannot be reset on the live site; everything else works.
