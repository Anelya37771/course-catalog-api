from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel


class CamelModel(BaseModel):
    """Base model: snake_case in Python, camelCase in JSON."""

    model_config = ConfigDict(
        alias_generator=to_camel,  # is_elective -> isElective in JSON
        validate_by_name=True,  # accept is_elective=... (used in data.py)
        validate_by_alias=True,  # and isElective=... (sent by the frontend)
    )


class Course(CamelModel):
    id: str
    title: str
    description: str
    credits: int
    is_elective: bool = False  # in JSON this will be isElective
    likes: int = 0


class Stats(CamelModel):
    total: int
    total_credits: int  # in JSON this will be totalCredits
    electives: int


class EnrollmentIn(CamelModel):
    course_id: str
    student_name: str = Field(min_length=2)


class Enrollment(EnrollmentIn):
    id: int