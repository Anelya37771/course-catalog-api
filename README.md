# course-catalog-api

Backend of the course catalog: FastAPI, SQLAlchemy 2.1, PostgreSQL, Alembic and
GraphQL on Strawberry as a second entrance (Labs 4–8, "Advanced Web Technologies").

- **Full name:** Anelya Dossan
- **Group:** IT3-2301
- **Lab number:** 04, 05, 07, 08 (the database schema of Lab 06 is in the `course-catalog-db` repository)

## How to run

You need Python 3.11 or newer and PostgreSQL 16 or newer.

Once, as the `postgres` superuser, create the role and the database:

```sql
CREATE ROLE catalog_app LOGIN PASSWORD 'change-me';
CREATE DATABASE course_catalog OWNER catalog_app;
```

Then, from the project folder:

```bash
python3 -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements.txt      # includes strawberry-graphql[fastapi]
cp .env.example .env                 # DATABASE_URL and GRAPHQL_INTROSPECTION
alembic upgrade head                 # migrations 0001 and 0002
psql -h localhost -U catalog_app -d course_catalog -v ON_ERROR_STOP=1 -f seed.sql
alembic check                        # No new upgrade operations detected.
fastapi dev main.py
```

REST docs: http://localhost:8000/docs. GraphiQL: http://localhost:8000/graphql.
The password `change-me` is for training; real projects don't commit passwords.

Checks (with the server running, on the data from `seed.sql`):

```bash
python try_errors.py      # 5 of 5 as expected
python try_graphql.py     # 8 of 8 as expected
python try_n_plus_1.py    # SQL queries: 3 and 3
python measure.py         # REST 5 requests / 2 rounds, GraphQL 1 / 1
python print_schema.py    # the schema as SDL
python try_protection.py  # five short errors + introspection
python flood_likes.py     # 12 aliases found. Allowed: 10, SQL queries: 0
```

These commands were checked in a row on a new empty database (`alembic upgrade head` →
`seed.sql` → `alembic check` → all four check scripts gave the numbers below).
`python reset_seed.py` runs `seed.sql` again without psql.

## What changed in the API

- **REST errors are Problem Details (RFC 9457).** Rule errors arrive with the content type
  `application/problem+json` and the fields `type`, `title`, `status`, `detail`, `instance`;
  `type` names the kind of error (`…/email-taken`, `…/already-enrolled`, `…/course-not-found`,
  `…/student-not-found`). The rules live in `services.py`: a broken rule raises
  `ServiceError` with a code, and `problem.py` translates the code into a status and a body.
  Starlette's own errors (unknown address 404, wrong method 405 with `Allow`) use the same format
  with `type: about:blank`.
- **`/graphql` is a second entrance to the same database and services.** One schema
  (`Course`, `Student`, `Enrollment`; queries `courses`, `course`, `students`, `student`,
  `enrollments`), one session per request through the context. A browser GET opens GraphiQL —
  an editor with hints and schema docs; an ordinary client sends `POST` with JSON
  `{"query", "variables"}` and gets JSON of exactly the requested shape.
- **Mutations `enroll(input)` and `likeCourse(id)` return a payload with `userErrors`.**
  An expected rule error (`ALREADY_ENROLLED`, `COURSE_NOT_FOUND`, `STUDENT_NOT_FOUND`) is part of
  `data` (status 200, the result field is `null`). An error in the query text or an unexpected
  failure goes into `errors`. Mutations with GET are refused with 400.
- **The `X-SQL-Queries` header** on every response holds the number of SQL queries the request
  ran (`counter.py`, SQLAlchemy `before_cursor_execute` event + middleware). It made N+1 visible:
  7 and 27 queries for one GraphQL POST before DataLoaders, 3 after.
- **Protection.** Depth ≤ 5 (`QueryDepthLimiter`), ≤ 10 aliases (`MaxAliasesLimiter`),
  `limit` must be 1..100 and `id` must be a number (clear `GraphQLError`s), unexpected exceptions
  are masked as `Unexpected error.` (`MaskErrors`), and `GRAPHQL_INTROSPECTION=false` turns
  introspection off (`DisableIntrospection`).
- **New REST routes** `GET /students/{id}` (404 Problem Details if missing) and
  `GET /students/{id}/enrollments` — for the REST version of the "My courses" screen.

## Example queries

The "My courses" query (in the GraphiQL Variables panel: `{"id": "2"}`):

```graphql
query MyCourses($id: ID!) {
  student(id: $id) {
    name
    enrollments {
      id
      course { title credits level }
    }
  }
}
```

```json
{"data": {"student": {"name": "Daniyar Bekov", "enrollments": [
  {"id": "3", "course": {"title": "Modern Frontend: React & Next.js", "credits": 5, "level": "intermediate"}},
  {"id": "4", "course": {"title": "Backend Foundations: FastAPI", "credits": 5, "level": "intermediate"}},
  {"id": "5", "course": {"title": "AI/LLM Integration", "credits": 5, "level": "beginner"}}]}}}
```

The `enroll` mutation (Variables: `{"input": {"courseId": "web-security", "studentId": "3"}}`):

```graphql
mutation Enroll($input: EnrollInput!) {
  enroll(input: $input) {
    enrollment { id enrolledAt course { title } }
    userErrors { code message }
  }
}
```

The first time — success:

```json
{"data": {"enroll": {"enrollment": {"id": "13", "enrolledAt": "2026-11-11T22:35:49.951136+05:00",
  "course": {"title": "Web Security Essentials"}}, "userErrors": []}}}
```

The same mutation again — a rule error in `userErrors`, status 200, no `errors`:

```json
{"data": {"enroll": {"enrollment": null, "userErrors": [
  {"code": "ALREADY_ENROLLED", "message": "Student is already enrolled in this course"}]}}}
```

## REST vs GraphQL comparison

The "My courses" screen of student 2; numbers from `measure.py`, starting data.

| Criterion | REST | GraphQL | Source |
|-----------|------|---------|--------|
| Requests and rounds per screen | 5 requests, 2 rounds (student + enrollments, then 3 courses) | 1 request, 1 round | `measure.py`, step 8 |
| Bytes in the responses | 1145 (full courses: description, likes, isElective; enrollments with names and time) | 339 (only title, credits, level) | `measure.py`, step 8 |
| SQL queries per screen | 5 (student, enrollments, 1 per course) | 3 (student, enrollments, all courses in one `IN`) | `measure.py`, `X-SQL-Queries` |
| SQL growth with more students | a route has a fixed query (`GET /enrollments` = 1 JOIN query); the screen grows with the student's number of courses | without loaders 7 → 27 / 7 → 24 (3 → 20 students); with DataLoaders 3 and 3 regardless of data | `try_n_plus_1.py`, experiments 4–5 |
| Error in the query text | real status: 404 unknown address, 422 invalid parameters, Problem Details body | always 200, `data: null`, `errors[]` with `locations` and a `Did you mean …` hint; the client must check `errors` | experiments 1 and 8 |
| Expected rule error (repeated enrollment) | 409, `application/problem+json`, `type …/already-enrolled` | 200, `userErrors[0].code = ALREADY_ENROLLED` in `data` | steps 1 and 4 |
| HTTP cache | GET by URL is cached by browsers, CDNs and proxies (`Cache-Control`, `ETag`) | one URL and POST: HTTP caches don't help; needs a client cache (by type+id) or persisted queries over GET | lecture section 14 |
| Protection from "expensive" queries | the route fixes the query and its limit; a rate limiter counts requests | the client builds the query: needs depth/alias limits, argument checks, error masking; 12 likes fit into one POST until aliases are limited | experiments 6 and 7 |

**Conclusion.** I would build composite screens like "My courses" on GraphQL: one round instead
of two, 339 bytes instead of 1145, and 3 SQL queries that don't grow with the number of courses
thanks to DataLoaders. Simple public resources that benefit from HTTP caching (the course list,
one course page) and writes with clear status codes I would leave on REST: they cost 1 SQL
query each, are cached by URL, and need no extra protection. GraphQL is worth it only together
with its "tax": the query counter, loaders and limits from steps 5–7 — without them one
innocent POST cost 27 queries and 12 writes.

## Experiment log

| # | Experiment | What I saw | Cause | How I fixed it |
|---|------------|------------|-------|----------------|
| 1 | a typo in a field name, an argument name in `snake_case` | status **200 OK**, `data: null`, `errors[0].message`: `Cannot query field 'titel' on type 'Course'. Did you mean 'title', 'level', or 'likes'?` (line 1, column 30); for `is_elective`: `Unknown argument 'is_elective' on field 'Query.courses'. Did you mean 'isElective'?`. REST `/courses/no-such` gave a real 404 | the engine validates the query against the schema before execution; GraphQL reports it in the body, not in the status; Strawberry turns `snake_case` into `camelCase` in the schema | fixed to `title` and `isElective`; conclusion — the client must check `errors`, status 200 guarantees nothing |
| 2 | `\| None` removed from the `course` query, a nonexistent course | schema became `course(id: ID!): Course!`; answer `data: null`, `Cannot return null for non-nullable field Query.course.`, `path: ["course"]`; with aliases `a` (exists) + `b` (nope) **both** vanished: `data: null`, `path: ["b"]`; server log: `TypeError: Cannot return null …` | null propagation: a null in a non-null field bubbles up to the nearest nullable parent — here the whole `data` | put `\| None` back: `{"a": {"title": "API Design: REST vs GraphQL"}, "b": null}`; `!` only where a value is always present |
| 3 | a mutation with the GET method | query via GET → 200 with data (likes 12); mutation via GET → **400 Bad Request**, plain text `mutations are not allowed when using GET`; likes stayed 12 | GET must be safe: links can be prefetched, cached, repeated; a mutation in a link would change data by just following it | nothing to fix — mutations are sent only with POST |
| 4 | `more_students.sql`: 3 and 20 students, the SQL counter | 3 students: 7 and 7 queries; 20 students: **27** and **24**; the SQL log shows the same `WHERE … = enrollments.student_id` query repeated with params 1, 2, 3 | lazy loading in resolvers: 1 + N + distinct courses (1+3+3, 1+20+6) and 1 + courses + students (1+6+17); the identity map saves repeated courses. GraphiQL still answers fast and the JSON looks the same, so only the counter shows it | DataLoaders (step 6): 3 and 3 |
| 5 | a DataLoader batch function that doesn't sort rows by key | students query: `Received wrong number of results in dataloader, expected: 3, received: 6` (`WrongNumberOfResultsReturned`); enrollments query: **no error**, but enrollments 2, 4, 5, 6 showed someone else's course (e.g. #2 "Backend Foundations" instead of "AI/LLM Integration") | rows from `IN (…) ORDER BY id DESC` came in a different order than the keys; the loader hands out results by position. With 3 keys and 3 rows the length matched, so Strawberry didn't object — the silent error is worse than the loud one | `git restore graphql_api.py`: the `groups` dict matches rows to keys **by value** |
| 6 | six dangerous queries without protection and with it | see the table below | the client controls depth, aliases and arguments; unhandled exceptions leaked into `errors` with SQL text | extensions + `check_limit` / `parse_id` + `MaskErrors` |
| 7 | introspection off, a typo in a field name | `__schema` → `GraphQL introspection has been disabled, but the requested query contained the field '__schema'.` (and `'queryType'`); ordinary queries and `try_graphql.py` (8 of 8) still work; `{ cours { title } }` → `Did you mean 'course' or 'courses'?` | `DisableIntrospection` blocks only the `__schema`/`__type` fields; validation hints still name real fields | turned it back on (`GRAPHQL_INTROSPECTION=true`); hiding the schema is not authorization — access needs permissions (Lecture 9) |
| 8 | client failures: a typo, no `errors` check, the API stopped | see the table below; page status 500 in all three cases | only the `errors` check turns a 200 with `data: null` into a meaningful exception | restored the files with `git restore .`, restarted the API |

**Experiment 6 — dangerous queries:**

| Query | Without protection | With protection |
|-------|--------------------|-----------------|
| a depth-6 cycle | executed, data arrived | `'Cycle' exceeds maximum operation depth of 5` |
| 12 aliases | executed; `flood_likes.py`: likes 12 → 23 in one POST, 24 SQL queries | `12 aliases found. Allowed: 10`, SQL queries: 0, likes unchanged |
| `limit: -1` | `(psycopg.errors.InvalidRowCountInLimitClause) LIMIT must not be negative` + full SQL text + parameters (REST `?page_size=-1` gave a bare 500) | `limit must be between 1 and 100` |
| `id: "abc"` | `invalid literal for int() with base 10: 'abc'` | `Invalid ID: 'abc'` (`data.student = null`, the rest of `data` survives) |
| `id` of 20 digits | `(psycopg.errors.NumericValueOutOfRange) bigint out of range` + SQL | `Unexpected error.` (the real `DataError` stays in the server log) |
| introspection | the schema arrived | the schema arrived (on by default; off in experiment 7) |

Answers: (1) without protection the client learned the table and column names
(`courses.id, courses.title, …`), the full SQL text with `ORDER BY` and `LIMIT`, parameter values,
the database driver (psycopg) and that ids are `bigint`, plus Python internals (`int()`).
(2) `check_limit` and `parse_id` give the client a message it can act on (`Invalid ID: 'abc'`
says what to fix), while `MaskErrors` alone would answer `Unexpected error.` to everything.
(3) With `max_depth = 2` the legitimate "My courses" query (`student → enrollments → course`,
depth 3) would be rejected, as would `try_n_plus_1.py`'s queries.

**Experiment 8 — client failures:**

| Failure | What is visible in the terminal | What it tells you |
|---------|--------------------------------|-------------------|
| a typo in the query (`titel`) | `⨯ Error [GraphQLRequestError]: Cannot query field 'titel' on type 'Course'. Did you mean 'title', 'level', or 'likes'?` at `gql (lib/graphql.ts:32)` | the cause is named, the `errors` check works |
| the `errors` check removed | `⨯ TypeError: Cannot destructure property 'student' of '(intermediate value)' as it is null.` | the cause is hidden: only the consequence is visible; status was 200, so `res.ok` didn't help |
| the API is stopped | `⨯ TypeError: fetch failed` at `gql (lib/graphql.ts:22)` | no answer at all: the network, not GraphQL |

## Decisions

- **The rules and their errors live in `services.py`.** If every layer checked the rules
  itself, the constraint dictionary and `try/except` would be copied into REST and GraphQL and
  drift apart. Now the service raises one code (`ALREADY_ENROLLED`), and each layer only
  translates it: REST into 409 + Problem Details, GraphQL into `userErrors` — the same event
  looked consistent in steps 1 and 4.
- **Loaders are created in `Context`, and the batch function matches rows by value.** A loader
  caches by key; one global loader would hand one request's (user's) data to another and never
  see database changes — the per-request context is created anyway and dies with the session.
  Matching by value is required because the database returns rows in any order: in experiment 5
  matching by position silently showed four wrong courses out of six.
- **Two-layer protection.** The foreseen cases (`limit`, `id`) get specific `GraphQLError`s that
  help the client fix the query; everything unforeseen (a 20-digit id overflowing `bigint`, a bug)
  is replaced by `Unexpected error.` so SQL and table names don't leak, while the full traceback
  stays in the server log. The query-shape limits (depth, aliases) run before execution, so a
  rejected query costs 0 SQL queries.

## Bonus (Lab 8)

Done on clean data (`python reset_seed.py`). Helper script: `try_post.py NAME EMAIL`.

1. **Validation errors as Problem Details too.** Before: `python try_post.py N bad` →
   `422 application/json` with FastAPI's `{"detail": [...]}`. A third handler in `problem.py`
   catches `RequestValidationError` and answers `422 application/problem+json`,
   `type …/validation-error`, `detail: "2 invalid value(s) in the request"` and an `errors` list
   `[{"in": "body", "field": "name", "detail": "String should have at least 2 characters"},
   {"in": "body", "field": "email", …}]`. Now `try_errors.py` shows `validation-error` in the
   fifth row and all five errors share one format. The list comes from `exc.errors()`: Pydantic
   collects **every** invalid value (with `loc` — where, `msg` — what), so the client fixes all
   fields in one go. `errors` is an *extension member*: RFC 9457 defines only the five standard
   fields and allows a problem type to add its own; a generic client that ignores `errors` still
   understands `type/title/status/detail`. Query parameters work too: `/courses?page=abc` →
   `{"in": "query", "field": "page", …}`.

2. **The `createStudent` mutation: one rule for REST and GraphQL.** Before: `python try_post.py "  " sp@example.com`
   → `201`, a student with a name of two spaces was created (Pydantic's `min_length=2` counts
   spaces). The rule "at least 2 characters after `strip()`" was put into
   `services.create_student` (`ServiceError("INVALID_NAME", …)`), `PROBLEMS` got
   `INVALID_NAME → 422, …/invalid-name`, and GraphQL got `CreateStudentInput`,
   `CreateStudentPayload` and `createStudent(input)`. Results: GraphQL `name: "N"` →
   `userErrors: INVALID_NAME`; an existing email → `EMAIL_TAKEN`; a valid student → `{"id": "5",
   "name": "Nurlan Abenov"}`; REST `"  "` → `422 application/problem+json`, `type …/invalid-name`.
   `try_graphql.py` still 8 of 8, the schema shows
   `createStudent(input: CreateStudentInput!): CreateStudentPayload!`.
   Deliberate break: with the `INVALID_NAME` line commented out in `PROBLEMS`, GraphQL still
   answered `INVALID_NAME` (it doesn't use the table), but REST gave `500 Internal Server Error`
   (text/plain) with `KeyError: 'INVALID_NAME'` in the server log — the code had no REST
   translation. Why the rule is written once: both entrances call the same service, so one
   check covers both and they can't drift apart (before the fix REST let the name through and
   GraphQL had no check at all). When adding a new error code: add it to `PROBLEMS` in the same
   commit (status, `type` slug, title); GraphQL needs nothing, because `userErrors` carry the code
   as is.

3. **A blocking resolver: four requests at once** (`blocking_app.py` on port 8001 +
   `blocking_client.py`, not committed). Each request runs `SELECT pg_sleep(0.5)`:

   | Entrance | 4 requests at once |
   |----------|--------------------|
   | REST, `def` route | 0.53 s |
   | GraphQL, sync resolver | 2.04 s |
   | GraphQL, `async` + `run_in_threadpool` | 0.52 s |

   A REST `def` route is run by FastAPI in a thread pool, so the four waits for the database go
   in parallel in different threads. Strawberry's async GraphQL router calls a synchronous
   resolver directly on the event-loop thread: while it waits for PostgreSQL, the loop can't
   accept any other request, so the four waits line up (4 × 0.5 s). The difference between
   variants 2 and 3 is one line: `return pause(info.context.db)` vs
   `return await run_in_threadpool(pause, info.context.db)` — the second moves the blocking
   call into a thread and frees the loop. In our project it isn't scary yet: the queries take
   milliseconds, so the loop is blocked for milliseconds (our loaders are `async def` with a sync
   session — the same pattern). It becomes scary with slow queries (reports, big tables without
   indexes, a busy database) or calls to external services: one slow request then freezes every
   other client of the server. Caveat: a single SQLAlchemy session can't be shared between fields
   running in parallel threads, so `run_in_threadpool` with a shared session is not always safe —
   the real fix is an async driver/session or a session per thread.

## Files of Lab 8

| File | What it is |
|------|------------|
| `services.py` | application rules, `ServiceError` with a code, `commit()` translating constraint violations |
| `problem.py` | REST error handlers → Problem Details |
| `graphql_api.py` | Strawberry schema, context with loaders, mutations, protection |
| `counter.py` | `X-SQL-Queries` header |
| `try_errors.py`, `try_graphql.py`, `try_n_plus_1.py`, `try_protection.py`, `flood_likes.py`, `measure.py` | check and measurement scripts |
| `more_students.sql` | 17 extra students for experiment 4 (run once; `seed.sql` resets) |
| `print_schema.py` | prints the schema as SDL |

The frontend part (pages `/my-courses` over GraphQL and `/my-courses-rest` over REST,
helpers `lib/api.ts` and `lib/graphql.ts`) is in the `course-catalog` repository.

## Lab 7 (archive)

### What changed in the API (Lab 7)

- The data is stored in PostgreSQL, not in Python lists: likes, students, and enrollments
  survive a server restart.
- `POST /enrollments` now takes `studentId` (a number) instead of `studentName`: a student is
  created first with `POST /students`, then enrolled.
- New routes: `POST /students` and `GET /stats/courses` (enrollments per course, courses with
  no enrollments show 0). `GET /enrollments` now also returns `courseTitle` and `studentName`
  (a JOIN of three tables).
- Every course has a required `level` field (`beginner`, `intermediate`, or `advanced`), and
  `GET /courses?level=beginner` filters by it.
- Database constraint violations become client errors: email taken or already enrolled → 409,
  unknown course or student → 404, name shorter than 2 characters → 422 (Pydantic). An unknown
  violation is a bug and gives 500.

### Migrations

| Command | What it does |
|---------|--------------|
| `alembic upgrade head` | applies all the missing migrations |
| `alembic downgrade -1` | rolls back the last migration |
| `alembic current` | shows the version of the database |
| `alembic history` | shows the chain of migrations |
| `alembic revision --autogenerate -m "text"` | writes a draft from models vs. database |
| `alembic check` | reports whether the models and the database have diverged |
| `alembic upgrade 0001:0002 --sql` | prints the SQL of a migration without running it |
| `alembic stamp head` | marks the database as up to date without running migrations |

### Experiment log (Lab 7)

| # | Experiment | What I saw | Cause | How I fixed it |
|---|------------|------------|-------|----------------|
| 1 | the `uq` template in `naming_convention` changed | `check_models.py`: names only in models `['enrollments_course_id_unique', 'students_email_unique']`, only in database `['enrollments_course_id_student_id_key', 'students_email_key']` | the template builds the constraint names; with another template the models name the UNIQUE constraints differently from what PostgreSQL chose in Lab 6 | restored `%(table_name)s_%(column_0_N_name)s_key`; the check printed `none` twice |
| 2 | `min_length` removed from `StudentIn`, name `N` | `500 Internal Server Error`; in the server log `IntegrityError: (psycopg.errors.CheckViolation) ... violates check constraint "students_name_check"` | Pydantic no longer stopped the request, so it reached the database; the CHECK protected the data, but `students_name_check` is not in `CONSTRAINT_ERRORS`, so it was treated as a bug (500) | restored `Field(min_length=2)`; `try_errors.py` prints 5 of 5 again |
| 3 | a typo in a constraint name in the dictionary | duplicate email → `500`; log: `UniqueViolation ... unique constraint "students_email_key"` | the response is found by the exact constraint name; the key `students_email_uniq` never matches the real name | restored the key `students_email_key` |
| 4 | `title` without `NOT NULL` in the database, `alembic check` | `Detected NOT NULL on column 'courses.title'`, `FAILED: New upgrade operations detected: [[('modify_nullable', ...`; with `varchar(100)`: `modify_type` | `alembic check` compares the models with the real database, so it notices manual changes too | `SET NOT NULL` and `TYPE text`. The first time the type was not restored, and autogenerate for 0002 also proposed `alter_column('title', type_=sa.Text())` — another sign that the database and the models differed; after `TYPE text` the check was clean |
| 5 | automatic migration `0002` on existing data | `IntegrityError: (psycopg.errors.NotNullViolation) column "level" of relation "courses" contains null values`; `alembic current` stayed `0001` | autogenerate compares schemas, not data: a NOT NULL column without a default cannot be added to a table with rows | rewrote 0002 in three steps: add a nullable column → `UPDATE` → `SET NOT NULL` |
| 6 | `import models` commented out in `env.py` | autogenerate created `0003_oops.py` with `drop_table` for `courses`, `students`, `enrollments` and `drop_index` | without the import the models are not registered, `Base.metadata` is empty, and Alembic thinks all tables are extra | deleted `0003_oops.py` without running it, restored `import models` |
| 7 | a `phone` field in the model without a migration | `Detected added column 'students.phone'`, `FAILED: New upgrade operations detected: [('add_column', None, 'students', ...` | the model got ahead of the database; another developer's or the server's database would not have the column | removed the line; in real work I would add a migration in the same commit |
| 8 | two migrations from one revision | `alembic heads` → `0003 (head)` and `0004 (head)`; `upgrade head` → `FAILED: Multiple head revisions are present` | two branches of history start from 0002, and Alembic does not know which head to apply | `alembic merge heads` created 0005 (mergepoint, one head); then deleted the experimental files 0003–0005, one head `0002` is left |

### Decisions (Lab 7)

- **The response is chosen by the constraint name, and the error is caught after `commit`.**
  SQLSTATE `23505` means "unique violated" for any UNIQUE (we have two: email and course+student),
  and the message text depends on the version and language, so only the constraint name tells
  which rule was broken. The error is caught after `commit` because a `SELECT` check done in
  advance can become stale: between the check and the `INSERT`, another request can take the
  same email. The database checks and inserts in one step, so we try and handle the refusal.
- **A like is `UPDATE courses SET likes = likes + 1`.** If the program reads the number, adds 1,
  and writes it back, two simultaneous requests read the same value and one like is lost. In
  one `UPDATE` the database adds 1 itself and locks the row, so the second request waits and
  adds 1 to the new value.
- **Migration `0002` has three steps.** The table already has six courses. A `NOT NULL` column
  without a default cannot be added (experiment 5), so first the column allows NULL, then the
  existing rows are filled by a rule (elective → `beginner`, otherwise `intermediate`), and only
  then NULL is forbidden. All three steps run in one transaction.

### Migration 0002 self-check

| What to check | Result |
|---------------|--------|
| Goal and steps | yes — one change (a required `level` column) in three clear steps |
| Data | yes — the six existing rows are filled by a rule before `SET NOT NULL` |
| Renames and drops | yes — no renames; only `downgrade` drops `level` |
| Rollback | yes — `downgrade` works, but it erases the `level` values; acceptable here because the same rule restores them |
| Verification | yes — read the `--sql` output, passed `downgrade -1` → `upgrade head`, `alembic check` is clean |
| History | yes — one head (`alembic heads` → `0002`); the migration is committed together with the model, schema, filter, and seed changes |
| Application | yes — `level` is added to `CourseOut`, a `?level=` filter, and `seed.sql`; clients get a new field in course responses |

### Bonus (Lab 7)

All five bonus tasks were done on clean data (`python reset_seed.py` runs `seed.sql` again);
after each one the models and migrations were rolled back. Scripts: `try_n_plus_1.py` (the Lab 7 version; in Lab 8 the file was replaced, the old one is in the git history),
`try_lost_update.py`, `try_delete.py`, `reset_seed.py`.

1. **A CHECK that autogenerate does not see** (`level IN ('beginner', 'intermediate', 'advanced')`).
   With the `CheckConstraint` in the model, `alembic check` was clean and autogenerate gave an
   empty migration (`pass`): Alembic does not compare CHECK constraints, so they are written by
   hand with `op.create_check_constraint`. After the migration, `UPDATE courses SET level = 'expert'`
   failed with `violates check constraint "courses_level_check"`. The first `downgrade` failed:
   `constraint "courses_courses_level_check_check" ... does not exist` — a name that is not wrapped
   in `op.f(...)` goes through `naming_convention` again and gets `courses_` and `_check` twice.
   `op.f("courses_level_check")` marks the name as final; after that the rollback worked.
2. **Renaming a column without losing data** (on a throwaway `scratch` database). After renaming
   `description` to `summary` in the model, autogenerate proposed
   `add_column('summary', nullable=False)` + `drop_column('description')`: every description would
   be lost (and the `NOT NULL` column could not even be added to a table with rows).
   `op.alter_column("courses", "description", new_column_name="summary")` is one
   `ALTER TABLE ... RENAME COLUMN`: the descriptions stayed under the new name and `alembic check`
   was clean.
3. **N+1** (`try_n_plus_1.py`): lazy loading — 7 queries for 6 courses (1 for the list + 1 per
   course); `selectinload` — 2 queries (the list + one `WHERE course_id IN (...)`); `joinedload` —
   1 query with a `LEFT OUTER JOIN`. N+1 is visible with `SQL_ECHO=true`: many identical queries that
   differ only in the parameter. `joinedload` repeats the course columns for every enrollment row,
   so for one-to-many lists `selectinload` is usually the better choice.
4. **Lost update** (`try_lost_update.py`): with `a.likes += 1` both sessions read 11 and both wrote
   12 — one like was lost. With `python try_lost_update.py fixed` (`a.likes = Course.likes + 1`) the
   database computes `likes + 1` from the current value at the moment of the `UPDATE`, so the result
   is 13. If two such `UPDATE`s run at the same time, the second waits for the row lock of the first
   (as in Lab 6) and then adds 1 to the committed value.
5. **passive_deletes and ON DELETE CASCADE** (`try_delete.py`): without `passive_deletes=True` the
   ORM loaded the student's enrollments and ran `UPDATE enrollments SET student_id=NULL` →
   `NotNullViolation ... null value in column "student_id"`. With it, SQLAlchemy deletes only the
   student and the database's `ON DELETE CASCADE` removes the enrollment: 2 students and 5
   enrollments were left.
