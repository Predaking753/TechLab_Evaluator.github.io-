"""
models.py
---------
Flask-SQLAlchemy models for the TechLab system.

Tables
------
students     : roster of enrolled students
attendance   : one row per student per session date (Present/Absent/Late)
evaluations  : one row per graded session; stores the three 1-5 criteria
               plus a server-computed `average_score`
"""

from datetime import date, datetime
from enum import Enum

from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import CheckConstraint, UniqueConstraint

db = SQLAlchemy()


class AttendanceStatus(str, Enum):
    PRESENT = "Present"
    ABSENT = "Absent"
    LATE = "Late"


class Student(db.Model):
    __tablename__ = "students"

    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=True)
    cohort = db.Column(db.String(60), nullable=True)  # e.g. "TechLab - Batch 2026A"
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    attendance_records = db.relationship(
        "Attendance", backref="student", lazy="dynamic", cascade="all, delete-orphan"
    )
    evaluations = db.relationship(
        "Evaluation", backref="student", lazy="dynamic", cascade="all, delete-orphan"
    )

    def to_dict(self):
        return {
            "id": self.id,
            "full_name": self.full_name,
            "email": self.email,
            "cohort": self.cohort,
        }

    def __repr__(self):
        return f"<Student {self.id} {self.full_name}>"


class Attendance(db.Model):
    __tablename__ = "attendance"
    __table_args__ = (
        # A student can only have one attendance record per calendar date.
        UniqueConstraint("student_id", "session_date", name="uq_attendance_student_date"),
    )

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("students.id"), nullable=False)
    session_date = db.Column(db.Date, nullable=False, default=date.today)
    status = db.Column(db.String(10), nullable=False)  # Present | Absent | Late
    notes = db.Column(db.String(255), nullable=True)
    recorded_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            "id": self.id,
            "student_id": self.student_id,
            "student_name": self.student.full_name if self.student else None,
            "session_date": self.session_date.isoformat(),
            "status": self.status,
            "notes": self.notes,
        }


class Evaluation(db.Model):
    __tablename__ = "evaluations"
    __table_args__ = (
        CheckConstraint("tech_skills BETWEEN 1 AND 5", name="ck_tech_skills_range"),
        CheckConstraint("problem_solving BETWEEN 1 AND 5", name="ck_problem_solving_range"),
        CheckConstraint("communication BETWEEN 1 AND 5", name="ck_communication_range"),
    )

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("students.id"), nullable=False)
    session_date = db.Column(db.Date, nullable=False, default=date.today)

    tech_skills = db.Column(db.Integer, nullable=False)
    problem_solving = db.Column(db.Integer, nullable=False)
    communication = db.Column(db.Integer, nullable=False)

    # Persisted so the DB can be queried/aggregated without recomputing
    # in every request (kept in sync in the API layer / event listener below).
    average_score = db.Column(db.Float, nullable=False)

    evaluator_name = db.Column(db.String(120), nullable=True)
    comments = db.Column(db.String(500), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def compute_average(self):
        return round((self.tech_skills + self.problem_solving + self.communication) / 3, 2)

    def to_dict(self):
        return {
            "id": self.id,
            "student_id": self.student_id,
            "student_name": self.student.full_name if self.student else None,
            "session_date": self.session_date.isoformat(),
            "tech_skills": self.tech_skills,
            "problem_solving": self.problem_solving,
            "communication": self.communication,
            "average_score": self.average_score,
            "evaluator_name": self.evaluator_name,
            "comments": self.comments,
        }


# Automatically recompute average_score whenever an Evaluation row is
# inserted or updated, so it can never drift from the three criteria
# even if a caller forgets to set it explicitly.
from sqlalchemy import event  # noqa: E402


@event.listens_for(Evaluation, "before_insert")
@event.listens_for(Evaluation, "before_update")
def _sync_average_score(mapper, connection, target: Evaluation):
    target.average_score = target.compute_average()
