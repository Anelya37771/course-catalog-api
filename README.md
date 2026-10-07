# Course Catalog API

A FastAPI backend for the course catalog that used to live in `lib/courses.ts` (Advanced Web Technologies, Lab 4).

## How to run

Requires Python 3.10 or newer.

```bash
# 1. Create and activate a virtual environment
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\Activate.ps1

# 2. Install dependencies
pip install -r requirements.txt

# 3. Start the dev server
fastapi dev main.py
```

The API runs at http://127.0.0.1:8000, the interactive docs at http://127.0.0.1:8000/docs.

### Routes

| Method | Path | Description |
| --- | --- | --- |
| GET | `/` | checks that the server is alive |
| GET | `/courses` | course list: `is_elective` filter, `sort` (`popular` / `title`), pagination (`page`, `page_size`) |
| GET | `/courses/{course_id}` | a single course, or 404 if it doesn't exist |

## What was verified

All requests were checked through `/docs` (Try it out → Execute).

| Request | Result |
| --- | --- |
| `/` | `{"message": "Course Catalog API is running"}` |
| `/courses` | 6 courses; `ai-integration` first (32 likes), `api-design` last (11) |
| `/courses?is_elective=true` | 2 courses: `ai-integration`, `api-design` |
| `/courses?is_elective=false` | 4 courses: `modern-frontend`, `web-security`, `backend-fastapi`, `databases-postgresql` |
| `/courses?sort=title` | `ai-integration`, `api-design`, `backend-fastapi`, `modern-frontend`, `databases-postgresql`, `web-security` |
| `/courses?page=1&page_size=2` | `ai-integration`, `modern-frontend` |
| `/courses?page=2&page_size=2` | `web-security`, `backend-fastapi` |
| `/courses?page=3&page_size=2` | `databases-postgresql`, `api-design` |
| `/courses?page=4&page_size=2` | `[]` (empty list) |
| `/courses/web-security` | one course: Web Security Essentials |
| `/courses/nope` | 404, `{"detail": "Course not found"}` |
| `/courses/web-security` with `course_id: int` (temporary experiment) | 422, `Input should be a valid integer` |

Pydantic validation: `Course(id="x", title="t", description="d", credits="five")` raises a `ValidationError` (`Input should be a valid integer`), while `credits="5"` is converted to the number `5`.

## Bonus tasks

| Request | Result |
| --- | --- |
| `/courses?sort=banana` | 422 (`sort` is `Literal["popular", "title"]`) |
| `/courses?page=0` | 422 (`page` has `ge=1`) |
| `/courses?page_size=1000` | 422 (`page_size` has `le=100`) |
| `/courses?q=react` | `modern-frontend` |
| `/courses?q=api` | `backend-fastapi`, `api-design` |
| `/stats` | `{"total": 6, "total_credits": 28, "electives": 2}` |