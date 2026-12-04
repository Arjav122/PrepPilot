# Phase 6.5: important questions and quizzes

## What we built

```text
/app/questions     80 common questions: filter, search, reveal, mark, note, practise
/app/quizzes       start a quiz, all quizzes so far
/app/quizzes/:id   one question per screen, then the results
/admin             review of quiz questions written by the AI
```

The daily practice now takes up to two questions from the revision list, and the dashboard shows the list and
the last quizzes.

## Key concepts

**Never send what the user must not know.** The browser gets the question and four options. Which one is right
stays on the server until the answer is stored, in timed mode until the last answer. Hiding it in the page
would not help: everyone can open the developer tools and read the response.

**One answer per request.** Each answer is saved at once. A reload, another device or a crash of the browser
continues where it was, and the server alone decides when the quiz is finished and what the score is.

**Two clicks at once.** The request locks the row of the quiz with `SELECT ... FOR UPDATE`. The second one
waits, then sees that the question is answered and gets a 409. Without the lock, both would read "open" and the
later one would overwrite the first.

**A shuffle without storing it.** The options need another order in each quiz, but the same order after a
reload. A random generator with a fixed start value gives the same result each time, and the start value is
the id of the quiz plus the id of the question. So the order is calculated again whenever it is needed.

**Writing questions with a model, and not trusting it.** Generated questions have three typical faults: two
right answers, a fact that is not in the source, and options like "all of the above". So there are three
barriers:

1. `problem()` in `quizzes.py`: plain rules, such as four different options and sources that exist.
2. A second, cheaper model call solves each question with the notes, **without knowing the marked answer**. If
   it finds another answer, or two, the question is thrown away.
3. A person. Until an admin approves it, a question is used only in practice mode, with the label
   "AI-generated".

**A model that checks must not see the answer.** "Is B correct?" is easily answered with yes. "Which of these
are correct?" forces it to work.

**Nothing is deleted.** Old quizzes point to their questions. So a question that is removed from the file or
refused by the admin is only marked `rejected`. It is not asked again, and old results stay readable.

**Filters belong in the address.** The question bank stores topic, search and page in the URL and not in React
state. Reload, back button, bookmarks and the link from the dashboard work without extra code.

## Files to read, in order

1. `server/knowledge/quizzes.json`: a few entries. The first option is the right one.
2. `server/app/services/quizzes.py`: `create`, `answer`, `_finish`, `describe`, then `write_items` and `problem`
3. `server/app/services/questions.py`: `browse` and `search`
4. `server/scripts/ingest.py`: `_sync_quizzes`, and what happens when a note changes
5. `client/src/features/quizzes/quiz-page.tsx`: start with `Player`
6. `client/src/features/questions/questions-page.tsx`, then `queries.ts`
7. `server/tests/test_quizzes.py`

## Rejected alternatives

- **Sending all answers at the end** (the `/submit` route of the brief): decision 41.
- **Generating every quiz:** costs money and seconds per quiz, and the offline provider cannot do it. 100
  questions written from the notes are there from the start (decision 42).
- **Storing the shuffled options:** one more column that must fit the questions.
- **A timer on the server:** it would have to trust the network, and the score is for the user alone. The
  browser counts, and a reload does not restart the clock.

## Interview questions

1. **How do you stop people from cheating in the quiz?** The right option is not in the response before the
   answer is stored. The clock is different: it runs in the browser, so someone could stop it. I accept that,
   because nobody else sees the score.
2. **How do you make sure that a generated question is correct?** I cannot make sure, only make errors rare:
   fixed rules, a second call that solves it blind, and a person before it counts in a timed quiz.
3. **What does it cost?** At most 20 generations a day for all users together, two calls each. They happen only
   if a practice quiz has too few questions, and the questions are kept and used again by everyone.
4. **What happens when a note changes?** Generated questions that cite it go back to the review, because they
   were checked against the old text.
5. **How do you shuffle the options?** With a random generator whose start value is made of the two ids.
   Always the same order in one quiz, another one in the next.
6. **What if two tabs answer the same question?** The row is locked, the first one wins, the second gets a 409
   and loads the stored state.
7. **How does a quiz influence the practice?** The share of right answers goes into the score of the topic. At
   half or less, the topic is due at once. A good quiz does not push it away, because recognising an answer is
   easier than explaining it.
8. **Why does the search skip the reranker here?** The user sees ten results and chooses. The reranker makes
   the order a little better but takes far longer, and MMR would hide similar questions, which may be just
   what the user wants.
9. **How is the bank sorted?** By importance, then by the user's weakest topics. This is one SQL query with a
   left join on the mastery table, so paging works in the database.
10. **What does "very common" mean?** Our own judgement while writing the bank. We have no data about what a
    company asks, so we do not claim any.

## Exercise

Add a quiz over all weak topics instead of one topic. Which column of `quiz_attempts` is in the way, and what
should happen to `topic_mastery` at the end?
