from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import Field, field_validator, model_validator

from app.schemas.common import ORMModel, StrictModel
from app.schemas.face import (
    MAX_FRAMES,
    MIN_FRAMES,
    validate_centers,
    validate_descriptors,
)

AttendanceStatus = Literal["present", "late", "absent", "excused"]
AttendanceMethod = Literal["qr", "face", "manual", "system"]
LocationStatus = Literal["verified", "out_of_range", "unavailable", "not_required"]
FaceStatus = Literal["verified", "failed", "not_required"]


class QRCheckInIn(StrictModel):
    token: str = Field(pattern=r"^uat:v1:[A-Za-z0-9_-]+$")
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    accuracy: float | None = Field(default=None, ge=0)


class FaceCheckInIn(StrictModel):
    session_id: str
    descriptors: list[list[float]] = Field(min_length=MIN_FRAMES, max_length=MAX_FRAMES)
    centers: list[list[float]] = Field(min_length=MIN_FRAMES, max_length=MAX_FRAMES)
    challenge: str = Field(min_length=1, max_length=40)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    accuracy: float | None = Field(default=None, ge=0)

    @field_validator("descriptors")
    @classmethod
    def descriptors_valid(cls, value: list[list[float]]) -> list[list[float]]:
        return validate_descriptors(value)

    @field_validator("centers")
    @classmethod
    def centers_valid(cls, value: list[list[float]]) -> list[list[float]]:
        return validate_centers(value)

    @model_validator(mode="after")
    def matching_counts(self) -> FaceCheckInIn:
        if len(self.descriptors) != len(self.centers):
            raise ValueError("descriptor and center counts must match")
        return self


class AttendanceRecordOut(ORMModel):
    id: str
    session_id: str
    student_id: str
    student_name: str | None = None
    university_id: str | None = None
    class_id: str | None = None
    class_name: str | None = None
    course_id: str | None = None
    course_name: str | None = None
    status: AttendanceStatus
    method: AttendanceMethod
    marked_at: datetime
    latitude: float | None
    longitude: float | None
    accuracy: float | None
    face_score: float | None
    location_status: LocationStatus
    face_status: FaceStatus
    challenge: str | None
    is_manual: bool
    correction_reason: str | None


class ManualCorrectionIn(StrictModel):
    status: AttendanceStatus
    method: AttendanceMethod
    reason: str = Field(min_length=3, max_length=500)


class CoursePercentage(StrictModel):
    course_id: str
    course_code: str
    course_name: str
    total_sessions: int
    attended: int
    percentage: float


class StudentAttendanceHistory(ORMModel):
    items: list[AttendanceRecordOut]
    total: int
    page: int
    page_size: int
    pages: int
    course_percentages: list[CoursePercentage]


class RosterEntry(StrictModel):
    student_id: str
    university_id: str
    student_name: str
    enrollment_status: str
    record: AttendanceRecordOut | None


class ClassAttendanceOut(StrictModel):
    class_id: str
    course_code: str
    course_name: str
    section: str
    total_students: int
    present: int
    late: int
    absent: int
    attendance_percentage: float
    roster: list[RosterEntry]


class DashboardStat(StrictModel):
    label: str
    value: int | float


class StudentDashboardOut(StrictModel):
    percentages: list[CoursePercentage]
    warnings: list[str]
    recent_activity: list[AttendanceRecordOut]
    totals: dict[str, int | float]


class ProfessorDashboardOut(StrictModel):
    counts: dict[str, int]
    attendance: dict[str, float | int]
    recent_sessions: list[dict[str, object]]
