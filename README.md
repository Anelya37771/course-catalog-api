# Course Catalog API

A FastAPI backend for the course catalog that used to live in `lib/courses.ts` (Advanced Web Technologies, Labs 4–5). Since Lab 5 it serves the Next.js frontend `course-catalog`.

**Author:** Anelya Dossan, group IT3-2301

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
| GET | `/courses` | course list: `is_elective` filter, `q` title search, `sort` (`popular` / `title`), pagination (`page`, `page_size`) |
| GET | `/courses/{course_id}` | a single course, or 404 if it doesn't exist |
| GET | `/stats` | totals for the catalog (Lab 4 bonus) |
| POST | `/courses/{course_id}/like` | adds one like, returns the updated course (404 if no such course) |
| POST | `/enrollments` | enrolls a student in a course, returns the record with an `id` (201) |
| GET | `/enrollments` | all enrollments (for checking) |

## What was verified (Lab 4)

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

## Bonus tasks (Lab 4)

| Request | Result |
| --- | --- |
| `/courses?sort=banana` | 422 (`sort` is `Literal["popular", "title"]`) |
| `/courses?page=0` | 422 (`page` has `ge=1`) |
| `/courses?page_size=1000` | 422 (`page_size` has `le=100`) |
| `/courses?q=react` | `modern-frontend` |
| `/courses?q=api` | `backend-fastapi`, `api-design` |
| `/stats` | `{"total": 6, "total_credits": 28, "electives": 2}` (since Lab 5 the key is `totalCredits`, see below) |

## What changed (Lab 5)

### CORS: the allowed origin

`CORSMiddleware` allows exactly one origin: `http://localhost:3000` (scheme, host and port, no path, no trailing slash). That is where the Next.js frontend runs. Client Components (the elective filter, the like button, the enrollment form) send requests straight from the browser to `http://localhost:8000`, which is a different origin. Without the `access-control-allow-origin` header in the response, the browser would block JavaScript from reading it. Requests from any other origin get no permission header.

| Request | Result |
| --- | --- |
| `curl -i -H "Origin: http://localhost:3000" http://localhost:8000/` | `access-control-allow-origin: http://localhost:3000`, `vary: Origin` |
| `curl -i -H "Origin: http://evil.example" http://localhost:8000/` | 200, but no `access-control-allow-origin` |
| preflight `OPTIONS /enrollments` from `http://localhost:3000` | 200, `access-control-allow-methods`, `access-control-allow-headers: content-type`, `access-control-max-age: 600` |

CORS does not protect the data: the server still executes a request from a foreign origin. It only tells the browser whether the page may read the response.

### camelCase in JSON

All models (`Course`, `Stats`, `EnrollmentIn`, `Enrollment`) inherit from `CamelModel` (`alias_generator=to_camel`, `validate_by_name=True`, `validate_by_alias=True`). Python code keeps snake_case, while JSON uses camelCase, matching the TypeScript types in the frontend: `is_elective` → `isElective`, `course_id` → `courseId`, `student_name` → `studentName`. `validate_by_name=True` is required because `data.py` creates courses by field name (`is_elective=True`). Without it the value is silently ignored and every course becomes non-elective. Requires Pydantic 2.11+.

Query parameters are not affected by aliases: the filter is still `?is_elective=true`.

| Request | Result |
| --- | --- |
| `/courses` | 6 courses, keys `id, title, description, credits, isElective, likes` |
| `/courses?is_elective=true` | 2 courses: `ai-integration`, `api-design` |
| `/courses?isElective=true` | all 6 courses (unknown parameter is ignored) |
| `/stats` | `{"total": 6, "totalCredits": 28, "electives": 2}` |

### New routes

The likes and enrollments are kept in memory, so they reset on every server restart.

**`POST /courses/web-security/like`** → `200`

```json
{"id": "web-security", "title": "Web Security Essentials", "description": "JWT/OAuth2, XSS, CSRF, and SQL injection defense.", "credits": 4, "isElective": false, "likes": 22}
```

**`POST /courses/nope/like`** → `404`, `{"detail": "Course not found"}`

**`POST /enrollments`** with body `{"courseId": "web-security", "studentName": "Aigerim"}` → `201`

```json
{"courseId": "web-security", "studentName": "Aigerim", "id": 1}
```

- `"studentName": "A"` → `422`, `"loc": ["body", "studentName"]`, `"msg": "String should have at least 2 characters"`
- `"courseId": "nope"` → `404`, `{"detail": "Course not found"}`

**`GET /enrollments`** → `200`

```json
[{"courseId": "web-security", "studentName": "Aigerim", "id": 1}]
```