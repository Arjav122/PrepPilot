# Database

PostgreSQL holds everything except vectors. Models are in `server/app/models.py`, migrations in
`server/alembic/versions`. A test fails when the two differ.

```mermaid
erDiagram
    users ||--o{ refresh_tokens : has
    users ||--o{ password_resets : has
    users ||--o{ resumes : owns
    users ||--o{ job_descriptions : owns
    users ||--o{ matches : owns
    users ||--o{ bookmarks : owns
    users ||--o{ quiz_attempts : owns
    users ||--o{ interview_sessions : owns
    users ||--o{ topic_mastery : has
    users ||--o{ practice_answers : gave
    users |o--o{ usage_logs : "may cause"
    resumes ||--o{ matches : "compared in"
    job_descriptions ||--o{ matches : "compared in"
    resumes |o--o{ interview_sessions : "used in"
    job_descriptions |o--o{ interview_sessions : "used in"
    interview_sessions ||--o{ turns : contains
    interview_sessions |o--o| turns : "current turn"
    questions ||--o{ bookmarks : "saved in"
    questions ||--o{ practice_answers : "answered in"
    knowledge_chunks {
        uuid id PK "same id in Qdrant"
        text content
        string content_hash
    }
    quiz_items {
        uuid id PK
        jsonb options "exactly 4"
        int correct_index "0 to 3"
        string review_status "pending, approved, rejected"
    }
    quiz_attempts {
        uuid id PK
        uuid_array item_ids
        jsonb answers "one per item, null is open"
    }
    users {
        uuid id PK
        string email UK "lower case"
        string role "user or admin"
    }
    turns {
        uuid id PK
        int index "unique per session"
        jsonb scores
    }
```

## Rules the database enforces

- Ids are UUIDs, so they cannot be guessed or counted. Times are `timestamptz`.
- Fixed sets of values (role, difficulty, status and so on), score ranges and "four options" are
  CHECK constraints. A bug in the code cannot store an invalid value.
- Uniqueness: email, one match per resume and JD, one turn per index in a session, one bookmark per
  user and question, one mastery row per user and topic.

## What the JSON columns of this phase hold

- `turns.delivery`: for spoken answers only, `{duration_s, longest_pause_s, words, fillers}`. `words` is null
  when nobody transcribed the recording (fake provider). Never the sound or the text.
- `turns.scores`: one level, `{overall, ...ratings}`; which ratings depends on the kind of question.
- `matches.bullet_suggestions`: `[{project, bullets: [{original, improved, why}]}]`, after the checks of
  decision 54.

## Tables we do not model

`checkpoints`, `checkpoint_blobs`, `checkpoint_writes` and `checkpoint_migrations` belong to LangGraph.
Migration 0002 creates them, and their `thread_id` is the id of an interview session (decision 27).

## What happens on delete

| Deleted | Effect |
|---|---|
| user | all owned rows are deleted (`CASCADE`); `usage_logs` rows stay with an empty `user_id`, so cost totals stay right |
| resume or job description | its matches are deleted; interview sessions stay, with an empty reference |
| interview session | its turns are deleted, and a trigger deletes the saved agent state |
| question (removed from `questions.json`) | its bookmarks and practice answers are deleted, so never rename the key of a question |
| quiz question (removed from `quizzes.json`) | it stays and becomes `rejected`, because finished quizzes show it |

## Commands

```powershell
cd server
uv run alembic upgrade head                              # apply migrations
uv run alembic revision --autogenerate -m "what changed" # then read and edit the file
uv run alembic downgrade -1                              # undo the last one
```

Always read a generated migration. The first one left out the `current_turn_id` foreign key
without any error, because two tables point at each other, so it was added by hand.
