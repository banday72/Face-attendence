from __future__ import annotations

from decimal import Decimal

from pydantic import Field, field_validator, model_validator

from app.schemas.common import ORMModel, Page, StrictModel


class GradeComponentOut(ORMModel):
    key: str
    label: str
    max_marks: float


class GradeRowOut(ORMModel):
    student_id: str
    university_id: str
    student_name: str
    enrollment_status: str
    quiz_1: float | None = None
    quiz_2: float | None = None
    quiz_3: float | None = None
    quiz_4: float | None = None
    quiz_5: float | None = None
    quiz_6: float | None = None
    assignment_1: float | None = None
    assignment_2: float | None = None
    assignment_3: float | None = None
    assignment_4: float | None = None
    lab_report_1: float | None = None
    lab_report_2: float | None = None
    lab_report_3: float | None = None
    lab_report_4: float | None = None
    lab_report_5: float | None = None
    lab_report_6: float | None = None
    project_proposal: float | None = None
    project_presentation: float | None = None
    midterm: float | None = None
    final_term: float | None = None
    total_obtained: float = 0
    total_max: float = 0
    percentage: float = 0


class GradebookOut(ORMModel):
    class_id: str
    course_code: str
    course_name: str
    course_credits: int
    section: str
    components: list[GradeComponentOut]
    rows: list[GradeRowOut]


class GradeRowIn(StrictModel):
    student_id: str
    quiz_1: Decimal | None = Field(default=None, ge=0)
    quiz_2: Decimal | None = Field(default=None, ge=0)
    quiz_3: Decimal | None = Field(default=None, ge=0)
    quiz_4: Decimal | None = Field(default=None, ge=0)
    quiz_5: Decimal | None = Field(default=None, ge=0)
    quiz_6: Decimal | None = Field(default=None, ge=0)
    assignment_1: Decimal | None = Field(default=None, ge=0)
    assignment_2: Decimal | None = Field(default=None, ge=0)
    assignment_3: Decimal | None = Field(default=None, ge=0)
    assignment_4: Decimal | None = Field(default=None, ge=0)
    lab_report_1: Decimal | None = Field(default=None, ge=0)
    lab_report_2: Decimal | None = Field(default=None, ge=0)
    lab_report_3: Decimal | None = Field(default=None, ge=0)
    lab_report_4: Decimal | None = Field(default=None, ge=0)
    lab_report_5: Decimal | None = Field(default=None, ge=0)
    lab_report_6: Decimal | None = Field(default=None, ge=0)
    project_proposal: Decimal | None = Field(default=None, ge=0)
    project_presentation: Decimal | None = Field(default=None, ge=0)
    midterm: Decimal | None = Field(default=None, ge=0)
    final_term: Decimal | None = Field(default=None, ge=0)
    notes: str | None = Field(default=None, max_length=500)

    @field_validator("*", mode="before")
    @classmethod
    def blank_to_none(cls, value: object) -> object:
        if value == "":
            return None
        return value


class GradebookUpsertIn(StrictModel):
    rows: list[GradeRowIn] = Field(default_factory=list)

    @model_validator(mode="after")
    def unique_students(self) -> GradebookUpsertIn:
        seen: set[str] = set()
        for row in self.rows:
            if row.student_id in seen:
                raise ValueError(f"Duplicate student_id in grade rows: {row.student_id}")
            seen.add(row.student_id)
        return self


class StudentGradeClassOut(ORMModel):
    class_id: str
    course_code: str
    course_name: str
    course_credits: int
    section: str
    term: str
    components: list[GradeComponentOut]
    row: GradeRowOut | None = None


StudentGradePage = Page[StudentGradeClassOut]
