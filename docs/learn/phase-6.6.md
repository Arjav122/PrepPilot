# Phase 6.6: DSA round, speaking analytics, resume bullets

## What we built

```text
New interview   "DSA approach round" preset and type: coding problems explained in words
Interview room  problem card, a five-minute clock, private notes, follow-ups in a fixed order
Voice answers   pace, filler words, longest pause and tips after each recording and in the report
Setup           "Improve my resume bullets": the resume line next to a stronger one, copy, write new ones
```

Twenty coding problems are in `server/knowledge/questions.json` under the topic `dsa_problems`. Each has
approaches from simple to best, with time and space, edge cases, a hint and a question that asks for the
better way.

## Key concepts

**A rubric per kind of question.** Questions are rated on correctness, depth, clarity and structure. A coding
problem is rated on approach, complexity, edge cases and communication, with its own weights. That is why
`scores` in the API changed from four fixed names to `{overall, ratings}`: the page shows whatever ratings come
back, with a label for each.

**Follow-ups as a small state machine.** After the first answer to a problem, the interviewer goes through three
steps in this order: cost, edge cases, a better way. `evaluator.next_step` skips a step that is already covered
(complexity 7 or more, edge cases 7 or more, approach 8 or more means the best approach) and never goes back. A
candidate whose approach does not work (below 3) gets the next problem instead of three more questions. The
state of the graph remembers the last step, so a restart continues at the right one.

**The last answer is the score of a problem.** The evaluator sees the whole conversation about the problem and
rates everything said so far. So the last rating already includes the first answer, and averaging the turns
would count the first one twice. `reports.counted` picks the last answered turn. A hint anywhere in the problem
costs its point in every later rating too, and a skipped follow-up changes nothing.

**Measuring speech without a model.** The speech-to-text model returns words but no times. Pauses come from the
recording itself: the loudness is measured ten times a second, and anything far quieter than the loud parts
(a tenth of the 95th percentile, not of the loudest moment, which can be a click) counts as silence. Duration is
from the first to the last sound. Pace is words divided by that duration. All of this is counting, it costs
nothing, and only the numbers are stored with the open turn, never the sound.

**Honest bullets are checked by code.** The prompt says "never invent numbers or skills", but a model can still
do it. `matcher.honest` checks every bullet afterwards: a number that is not in the resume becomes `[X]` or
`[X%]`, a bullet that names a skill the resume lacks is dropped, and an "original" line that is not in the resume
is emptied. If nothing is left, the user gets an error rather than made-up claims.

**Notes that fit.** A coding problem tells a story ("a string of brackets"), and a search over all notes finds
notes about strings in Python. Problems therefore search only the DSA notes.

## Files to read, in order

1. `server/app/services/delivery.py`: speaking numbers, pure functions with fixed tests in
   `server/tests/test_delivery.py`
2. `server/app/routes/interviews.py`, `transcribe_answer`: measuring, storing with the open turn, `more`
3. `server/app/services/evaluator.py`: `ProblemAssessment`, `PROBLEM_PROMPT`, `STEPS`, `next_step`
4. `server/app/services/interviewer.py`: `_bank_item`, `_words_of`, `hint`, `decide`
5. `server/app/services/reports.py`: `counted`, ratings by name, `speaking`
6. `server/app/services/matcher.py`: `improve_bullets`, `honest`, `NUMBER`
7. `server/scripts/ingest.py`: `ProblemMeta`, which refuses a problem without its details
8. `client/src/features/interview/speaking.tsx`, `features/setup/bullets.tsx`, `interview-page.tsx` (`Scratchpad`)

## Rejected alternatives

- **Timestamps from the speech model.** The current model returns none, and an older one only for this would
  cost more and transcribe worse. The sound itself has the pauses.
- **A live pace indicator while speaking.** Nothing counts words until the recording is transcribed. A guess
  from loudness would be shown with more confidence than it deserves. The numbers come right after each
  recording instead.
- **Averaging all turns of a problem.** It would punish a candidate for explaining in steps.
- **Letting the model rewrite the problem text.** It could change the problem; the follow-ups are written by the
  model, the problem is shown word for word.
- **Trusting the prompt for honest bullets.** Cheap to check in code, expensive to get wrong on a resume.

## Interview questions

1. *Why does a coding problem have its own rubric?* Its value lies in the approach, its cost and its edge cases;
   "depth" or "structure" would not tell the candidate what to improve.
2. *How does the interviewer decide the next follow-up?* A fixed order of steps, each with the rating that shows
   it is covered. It asks the first uncovered step after the last one asked, or moves on.
3. *Why is the last answer the score of a problem?* Each rating covers everything said so far, so the last one
   already contains the earlier answers.
4. *How do you measure pauses without timestamps?* Loudness per 100 ms frame; frames far below the typical loud
   level are silence; the longest run of silence between sounds is the longest pause.
5. *Why the 95th percentile and not the maximum?* One click or bump would set the scale, and normal speech would
   then count as silence.
6. *Why is there no pace with the fake provider?* Nobody heard the words. Showing a pace computed from sample
   text would be a made-up number.
7. *How do you stop the model from inventing numbers in resume bullets?* Every number in the output is compared
   with the numbers in the resume; unknown ones become placeholders.
8. *What happens if the user records twice for one answer?* The client sends `more=true`, and the server adds
   the new numbers to those stored with the open turn. A new first recording replaces them.
9. *Why did `scores` change shape, and what did that cost?* Different kinds of questions have different
   ratings. Every client place that read the four names had to read `ratings` instead; the generated types made
   the compiler find each one.
10. *Where do the notes of a coding problem come from?* A search with the problem text, limited to the DSA
    notes, so the story of the problem does not pull in unrelated topics.

## Exercise

Add a fourth step, "testing", asked after edge cases when `communication` is below 6: "How would you check
your solution by hand on a small example?" Write the test in `tests/test_evaluator.py` first, then change
`STEPS`, `STEP_QUESTIONS` and `STEP_HINTS`.
