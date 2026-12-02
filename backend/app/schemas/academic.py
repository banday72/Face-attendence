from __future__ import annotations

from datetime import datetime, time

from pydantic import Field

from app.schemas.common import ORMModel


class DepartmentOption(ORMModel):
    id: str
    name: str
    code: str


class SemesterOption(ORMModel):
    id: str
    name: str
    code: str
    academic_year: str
    is_active: bool


class CourseOption(ORMModel):
    id: str
    code: str
    name: str
    department_id: str


class StudentProgramSemester(ORMModel):
    id: str
    number: int
    name: str
    code: str
    academic_year: str
    is_active: bool


class StudentProgramTeacher(ORMModel):
    id: str
    full_name: str
    employee_id: str
    title: str | None = None


class StudentProgramSubject(ORMModel):
    id: str
    code: str
    name: str
    credits: int
    course_type: str
    description: str | None = None
    syllabus: str | None = None
    teachers: list[StudentProgramTeacher] = Field(default_factory=list)


class StudentProgramOut(ORMModel):
    department_id: str | None = None
    department_name: str | None = None
    department_code: str | None = None
    program: str | None = None
    current_semester: int
    semester: StudentProgramSemester | None = None
    subjects: list[StudentProgramSubject] = Field(default_factory=list)


class ClassroomOption(ORMModel):
    id: str
    name: str
    building: str | None
    room: str | None
    latitude: float
    longitude: float
    radius_override_meters: float | None
    is_active: bool


class ScheduleOut(ORMModel):
    id: str
    class_id: str
    classroom_id: str | None
    day_of_week: int
    start_time: time
    end_time: time
    created_at: datetime


class StudentScheduleItem(ORMModel):
    id: str
    class_id: str
    class_name: str | None
    course_id: str
    course_name: str
    professor_name: str | None
    classroom_id: str | None
    classroom_name: str | None
    day_of_week: int
    day_name: str
    start_time: time
    end_time: time
