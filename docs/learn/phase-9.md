# Phase 9: Production and polish

## What we built

```text
README             reordered for a reader with two minutes: GIF, pitch, live link, highlights, results
demo GIF           six screenshots of a real local journey, joined into one small GIF
INTERVIEW_GUIDE    the pitch, the code behind each step, likely questions, honest weak spots
Scalability notes  what breaks at 10x and 100x users and the fix, in decisions.md
Release            v1.0.0
```

The site itself was deployed in Phase 5 and updated by every merge since; sign-up approval (decision 57) went
live just before this phase.

## Key concepts

**Who reads a README.** A recruiter spends a minute, an engineer five. So the order is: what it is (GIF and
one paragraph), proof that it works (live link, demo), why it is interesting (highlights with numbers), and
only then how to run it. Every number links to the run that produced it, which is what makes the numbers
believable.

**Honest labels.** The GIF says it was recorded with the offline provider; the limitations list what is not
measured or not finished. An interviewer who finds an unlabelled weak spot trusts nothing else in the README;
one who reads it in your own words sees judgement.

**Scalability as a plan, not code.** The notes name the first thing that breaks at each size and the fix,
without building it: a paid instance and Redis at 10x; several stateless instances, a job queue and a read
replica at 100x. The design already allows it, because interview state and the lease on a session live in
Postgres, not in process memory.

**Resume bullets from measurements.** Each bullet should hold one number you can reproduce from
`eval/results/` and explain in an interview: what was measured, on what data, and what it does not show.

## Files to read, in order

1. `README.md`
2. `docs/INTERVIEW_GUIDE.md`
3. `docs/decisions.md`: "Scalability notes", 56 and 57
4. `docs/deployment.md`: step 9, letting people use the AI

## Rejected alternatives

- **A screen recording for the GIF.** Larger, harder to redo after a UI change, and it needs a recorder. The
  screenshots come from a Playwright run that can be repeated.
- **Switching the live site to the real model in this phase.** It costs money per interview and is the owner's
  decision; approval now makes it safe to do at any time.
- **Rounding numbers up for the README.** Every number is copied from `eval/results/` as measured.

## Interview questions

1. *Walk me through your project in two minutes.* Use the pitch in `INTERVIEW_GUIDE.md`.
2. *What happens when a request comes in?* Request id and logs (middleware), auth and ownership (deps), the
   route calls a service, the service uses Postgres, Qdrant and the provider, the response has the request id.
3. *What would you change to handle 100 times the users?* Several stateless API instances with Redis, a queue
   for transcription and quiz writing, a read replica, per-plan limits.
4. *How do you make sure your demo does not cost you money?* Demo accounts and unapproved accounts cannot call
   the AI; every call is logged with its cost; a spending limit at the provider.
5. *Which number in your README are you least sure about, and why?* Retrieval recall, because the same author
   wrote the notes and the test queries; agreement with human marks is not measured yet.
6. *What did the evaluation change in your design?* The reranker was turned off: it lowered recall and added
   over a second per search.
7. *How is your app deployed?* Vercel for the static client, Render for the Docker image (migrations at
   start), Supabase Postgres, Qdrant Cloud; every merge to `main` deploys.
8. *What is not finished?* Email from the live site, human marks for the evaluator, a host that does not
   sleep.

## Exercise

Mark the 30 answers on the marking page, run `uv run python ../eval/run_eval.py scoring --marks-only`, and
write one sentence for the README about how well the evaluator agrees with you, including what the number
does not show.
