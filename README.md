# course-catalog-api

Backend of the course catalog: FastAPI, SQLAlchemy 2.1, PostgreSQL, and Alembic
migrations (Labs 4–7 of "Advanced Web Technologies").

- **Full name:** Anelya Dossan
- **Group:** IT3-2301
- **Lab number:** 04, 05, 07 (the database schema of Lab 06 is in the `course-catalog-db` repository)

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
pip install -r requirements.txt
cp .env.example .env                 # the database address; edit it if your port/password differ
alembic upgrade head                 # creates the tables: migrations 0001 and 0002
psql -h localhost -U catalog_app -d course_catalog -v ON_ERROR_STOP=1 -f seed.sql
alembic check                        # must print: No new upgrade operations detected.
fastapi dev main.py
```

`seed.sql` can also be run from pgAdmin: Query Tool on the database → Open File → `seed.sql` → Execute.

API documentation: http://localhost:8000/docs. The password `change-me` is for
teaching; in a real project, passwords are never put into the repository.

Checks (the last one needs the running server):

```bash
python check_db.py       # connected to course_catalog as catalog_app, PostgreSQL ...
python check_models.py   # names only in models / in database: none
python try_errors.py     # 5 of 5 as expected
```

## What changed in the API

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

## Migrations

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

## Experiment log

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

## Decisions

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

## Migration 0002 self-check

| What to check | Result |
|---------------|--------|
| Goal and steps | yes — one change (a required `level` column) in three clear steps |
| Data | yes — the six existing rows are filled by a rule before `SET NOT NULL` |
| Renames and drops | yes — no renames; only `downgrade` drops `level` |
| Rollback | yes — `downgrade` works, but it erases the `level` values; acceptable here because the same rule restores them |
| Verification | yes — read the `--sql` output, passed `downgrade -1` → `upgrade head`, `alembic check` is clean |
| History | yes — one head (`alembic heads` → `0002`); the migration is committed together with the model, schema, filter, and seed changes |
| Application | yes — `level` is added to `CourseOut`, a `?level=` filter, and `seed.sql`; clients get a new field in course responses |
