from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from data import find_course, get_all_courses
from schemas import Course, Enrollment, EnrollmentIn, Stats

app = FastAPI(title="Course Catalog API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],  # the frontend origin: scheme + host + port, no slash
    allow_methods=["*"],  # allow all methods
    allow_headers=["*"],  # allow all headers
)

# an in-memory "database": reset on every server restart
ENROLLMENTS: list[Enrollment] = []


def pagination(
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
):
    # offset is how many items to skip
    return {"offset": (page - 1) * page_size, "limit": page_size}


@app.get("/")
def read_root():
    return {"message": "Course Catalog API is running"}


@app.get("/courses", response_model=list[Course])
def list_courses(
    p: Annotated[dict, Depends(pagination)],
    is_elective: bool | None = None,
    sort: Literal["popular", "title"] = "popular",
    q: str | None = None,
):
    courses = get_all_courses()

    # 1. Filter: "is not None", because ?is_elective=false must also filter
    if is_elective is not None:
        courses = [c for c in courses if c.is_elective == is_elective]

    # 2. Search by title: case-insensitive substring
    if q:
        courses = [c for c in courses if q.lower() in c.title.lower()]

    # 3. Sort: by title alphabetically, otherwise by likes (most popular first)
    if sort == "title":
        courses = sorted(courses, key=lambda c: c.title)
    else:
        courses = sorted(courses, key=lambda c: c.likes, reverse=True)

    # 4. Paginate: only the requested "slice" of the list
    return courses[p["offset"] : p["offset"] + p["limit"]]


@app.get("/courses/{course_id}", response_model=Course)
def get_course(course_id: str):
    course = find_course(course_id)
    if course is None:
        raise HTTPException(status_code=404, detail="Course not found")
    return course


@app.get("/stats", response_model=Stats)
def get_stats():
    courses = get_all_courses()
    return Stats(
        total=len(courses),
        total_credits=sum(c.credits for c in courses),
        electives=sum(1 for c in courses if c.is_elective),
    )


@app.post("/courses/{course_id}/like", response_model=Course)
def like_course(course_id: str):
    course = find_course(course_id)
    if course is None:
        raise HTTPException(status_code=404, detail="Course not found")
    course.likes += 1
    return course


@app.post("/enrollments", response_model=Enrollment, status_code=201)
def create_enrollment(data: EnrollmentIn):
    if find_course(data.course_id) is None:
        raise HTTPException(status_code=404, detail="Course not found")
    enrollment = Enrollment(
        id=len(ENROLLMENTS) + 1,
        course_id=data.course_id,
        student_name=data.student_name,
    )
    ENROLLMENTS.append(enrollment)
    return enrollment


@app.get("/enrollments", response_model=list[Enrollment])
def list_enrollments():
    return ENROLLMENTS