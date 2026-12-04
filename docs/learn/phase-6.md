# Phase 6: voice, practice and progress

## What we built

```text
/app               dashboard: streak, score trend, topics, last interviews
/app/practice      five questions a day
/app/history       all interviews, page by page
/app/settings      name, password, export, delete
/admin             cost, calls, cache hits, update the knowledge base
/app/interview/:id now also with voice
"Try the demo"     a private sample account for every visitor
```

## Key concepts

**Two directions of voice.** Text to speech is done by the browser (`speechSynthesis`), which is free. Speech
to text needs a model, so the recording goes to our server and from there to OpenAI. The server keeps the
sound in memory only and never writes it to disk.

**Why the recording becomes a WAV file.** Browsers record compressed formats (WebM or MP4), and the server
could only learn the length of those by decoding them. A WAV with one channel, 16 bits and 16,000 samples per
second always needs 32,000 bytes per second. So the size of the file proves its length. That matters, because
OpenAI charges by the minute, and a tiny compressed file could hold an hour of silence.

**Check before sending.** The audio route only returns text. The user reads it, corrects it and sends it like
a typed answer. A wrongly understood word should not cost points.

**Spaced repetition (SM-2).** What you know comes back after a longer and longer time, what you do not know
comes back tomorrow. Each topic has an interval in days and an *ease*, the factor by which the interval grows.
With 10 of 10 points every time and the starting ease of 2.5, the intervals are 1, 3, 8, 22 and 60 days (60 is our limit).
A bad answer sets the interval back to 1.

**Cache keys that contain their reason to change.** The daily set is stored under
`practice:<user>:<date>:<finished interviews>`. A new day or a new interview gives another key, so nobody has
to delete the old entry.

**A day needs a time zone.** "Today" and the streak follow Indian time. The database stores UTC, and the
query converts before it groups by day. Without that, an answer at 2 in the morning would count for yesterday.

**Aggregates in SQL.** The admin page asks for sums per day. Postgres does the adding, and the API returns 14
rows instead of thousands. Days without any call are filled in afterwards, so the chart has no holes.

**One demo account per visitor.** A shared demo user with a known password is simple, but every visitor
would read what the others typed, and one could spoil it for all. Here the button creates a new account with
sample data, and accounts older than a day are deleted.

**Charts for everyone.** A chart is a picture for a screen reader. The same numbers are in a table below it.

## Files to read, in order

1. `server/app/services/speech.py`: the check of the recording, then the call
2. `client/src/lib/audio.ts`, `features/interview/use-recorder.ts`, `use-speaker.ts`, `answer-form.tsx`
3. `server/app/services/practice.py`: start with `next_review`, then `pick`, then `today`
4. `server/app/services/reports.py`, from `# --- Dashboard ---`
5. `server/app/services/demo.py` and `knowledge/demo.json`
6. `client/src/features/dashboard/`, `practice/`, `settings/`, `admin/`
7. `server/tests/test_practice.py` and `client/src/features/interview/voice.test.tsx`

## Rejected alternatives

- **A hosted voice for the questions:** the simple OpenAI route shuts down in January 2027 (decision 7).
- **Uploading the browser's own format:** decision 36.
- **SM-2 per question:** we have 80 questions and a few topics. A per-question schedule would need hundreds of
  answers before it says anything, and knowing one answer by heart is not the goal.
- **A chart drawn by hand with SVG:** recharts brings axes and tooltips. It is loaded only by the two pages
  with charts.

## Interview questions

1. **How does a spoken answer become a score?** The browser records, converts to WAV and uploads. The server
   checks format and length, the speech model returns text, the user corrects it, and then it takes the same
   path as a typed answer.
2. **How do you stop someone from running up the speech bill?** The accepted format makes the size prove the
   length, two minutes are the limit, ten uploads per minute are the rate limit, and it works only in an
   active interview of your own.
3. **What happens without a microphone?** The browser refuses, we explain it and offer typing. If there is no
   voice in the browser, the question is on the screen anyway.
4. **Explain SM-2.** Good answers multiply the waiting time by a factor, bad ones set it back to a day. The
   factor itself goes up or down a little with every answer.
5. **Why does practising early not extend the interval?** Otherwise five good answers on one evening would
   push a topic away for two months, although it was learned only once. A bad answer does count at once.
6. **How is the daily set stable during the day?** It is cached until midnight. If the cache is lost, today's
   answers are read from Postgres and kept, and the rest is chosen again by the same rules.
7. **How do you count a streak?** Collect the distinct days with a finished interview or practice, start
   today, and walk back until a day is missing. Today may still be empty.
8. **How did you protect the admin page?** The server checks the role on every request, and a test calls each
   route as every kind of user. The page itself only hides what would not work.
9. **What does your cache hit rate mean?** Of all searches and matches, the share that was answered without
   calling the embedding model. Calls that never use the cache, such as scoring, are not counted.
10. **What was a bug you found only by looking at the page?** The dashboard told the user to practise every
    topic, even with 87 points. The tests were green, because they checked exactly that rule. The rule was wrong.

## Exercise

Practice answers are typed. Add voice to them: which parts of `answer-form.tsx` can be shared, what does the
audio route need to know about an interview, and which check would be missing without one?
