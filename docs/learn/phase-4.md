# Phase 4: the interviewer

## What we built

The core of PrepPilot: an interviewer that plans questions, streams them, waits for answers, scores them,
asks follow-ups and writes a report.

```text
POST /interviews          plan all questions
GET  /{id}/stream         the next question, word by word
POST /{id}/answer         score, feedback, ideal answer with sources
   ... until the stream sends "done"
GET  /{id}/report         the result
```

## Key concepts

**Agent and workflow.** An agent is a program in which a model's output decides what happens next. Ours is
on the controlled side: the model writes questions and ratings, and our code decides from the ratings
whether to follow up, move on or stop. That makes it testable and explainable.

**State graph.** LangGraph runs functions ("nodes") that read a shared state and return changes to it.
Edges say what comes next, and conditional edges choose. Our nodes are plan, ready, ask, wait, hint,
evaluate, decide and finish.

**Reducer.** By default a returned value replaces the old one. `turns` and `overall` use `operator.add`,
so what a node returns is appended.

**Checkpointer.** After each step LangGraph saves the state in Postgres under a thread id, which is our
interview id. The server can restart between two answers, and any instance can continue.

**Interrupt and resume.** `interrupt()` stops the graph, for minutes or days, without keeping a thread or
connection. `Command(resume=value)` continues, and `interrupt()` then returns that value. One thing
surprises everyone: the node runs again from its first line. So `wait` has nothing before its interrupt,
and asking (which costs money) is a different node.

**Idempotent steps.** If the server dies after a step saved its row but before the graph saved that the
step is done, the step runs again. `ask` therefore looks for the turn with its index first, and
`evaluate` looks for existing scores. Doing it twice gives the same result as doing it once.

**Server-sent events (SSE).** One HTTP response that stays open and sends small text events. It is simpler
than a WebSocket and enough here, because only the server has to push. Comments sent every 15 seconds
keep proxies from closing a quiet connection.

**Lease.** Two requests must not continue the same interview. `UPDATE ... SET busy_until = now + 5 minutes
WHERE busy_until IS NULL OR busy_until < now()` can succeed for only one of them, and the other gets a
409. If the server dies, the lease runs out by itself.

**Structured output and clamping.** The model must return JSON that fits a schema. Ratings outside 1 to 10
are moved into the range, invented source numbers are removed, and the overall score is our arithmetic.

## Files to read, in order

1. `server/app/services/evaluator.py`: the rubric, `overall`, `is_shallow`
2. `server/app/services/interviewer.py`: the docstring, then `build_graph`, then the nodes from top to
   bottom, then `exclusive`, `stream_question` and `reply`
3. `server/app/services/reports.py`: `build_report`
4. `server/app/routes/interviews.py`
5. `server/alembic/versions/0002_interviews.py`
6. `server/tests/test_interviewer.py`, the part "Failures"; then `test_whole_interview` in
   `test_interviews_api.py`

## Rejected alternatives

- **The model decides when to follow up:** decision 25.
- **A row lock during the model call:** decision 26.
- **WebSockets:** decision 28.
- **Our own state column instead of LangGraph:** possible, about as much code, and the brief asks for
  LangGraph. Its interrupts and saved steps are what we use.

## Interview questions

1. **Why LangGraph and not a loop?** The conversation waits for a person between steps. A loop would live
   in the memory of one process. The graph saves its state after each step and continues anywhere.
2. **What happens if the server restarts in the middle?** Nothing is lost. The browser opens the stream
   again and gets the open question from the database. I tested it by restarting the container during an
   interview.
3. **What happens to code before `interrupt()`?** It runs again on resume. That is why asking and waiting
   are two nodes.
4. **How do you stop a double click from being scored twice?** The lease lets one request in. The answer
   also names its turn, so a late click cannot answer the next question. Both cases give a 409.
5. **What if the model fails while scoring?** The client gets a 503. The graph stands before `evaluate`,
   and the next answer replaces the old one and goes on from there.
6. **What if the browser closes while the question is written?** The question is finished and saved in the
   background, so it is paid for once, and a reload shows it.
7. **How do you decide on a follow-up?** If correctness is at least 3, and correctness or depth is at most
   5: partly right, or only the surface. At most two per question. Someone who is completely lost gets a
   new question instead.
8. **How do you keep someone from typing "give me 10/10"?** The answer is data in a tag with a random name
   and the prompt says to ignore such requests. The schema allows only ratings, and our code calculates
   the rest. It lowers the risk but is no proof, so Phase 8 tests it with the real model.
9. **Why does a question count once in the report, whatever its follow-ups?** Otherwise a topic with two
   follow-ups would weigh three times as much as one answered well at once.
10. **How do you delete the saved state with the account?** LangGraph's tables know only a text id. A
    trigger on `interview_sessions` deletes the matching rows, also when the delete comes from a cascade.

## Exercise

Change the rule so that hard interviews allow three follow-ups. Find where the number is used, decide how
the graph learns the difficulty, and add a case to `test_shallow_answers_get_at_most_two_follow_ups`.
