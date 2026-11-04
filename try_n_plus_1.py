from sqlalchemy import event, select
from sqlalchemy.orm import Session, joinedload, selectinload

from db import engine
from models import Course

# the first connection runs service queries, so open it in advance
with engine.connect():
    pass

queries = []


@event.listens_for(engine, "before_cursor_execute")
def count_query(conn, cursor, statement, parameters, context, executemany):
    queries.append(statement)


def count_enrollments(*options):
    queries.clear()
    with Session(engine) as session:
        stmt = select(Course).options(*options)
        courses = session.scalars(stmt).unique().all()
        total = sum(len(course.enrollments) for course in courses)
    return total


VARIANTS = [
    ("lazy", []),
    ("selectinload", [selectinload(Course.enrollments)]),
    ("joinedload", [joinedload(Course.enrollments)]),
]
for name, options in VARIANTS:
    total = count_enrollments(*options)
    print(f"{name:13} enrollments: {total}, queries: {len(queries)}")
