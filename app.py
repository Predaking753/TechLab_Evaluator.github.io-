"""
app.py
------
Flask application factory and REST API for the TechLab Performance
Evaluator & Attendance System.

Routes
------
POST /api/students             Create a student
GET  /api/students             List students
POST /api/attendance           Record daily attendance
GET  /api/attendance           List attendance (optional ?date=YYYY-MM-DD)
POST /api/evaluations          Submit a performance evaluation (1-5 scale)
GET  /api/evaluations          List evaluations
GET  /api/dashboard-metrics    Aggregated stats for Chart.js
GET  /api/export/excel         Download the styled .xlsx report
"""

from datetime import datetime, date

from flask import Flask, request, jsonify, send_file, render_template
from sqlalchemy import func

from config import get_config
from models import db, Student, Attendance, Evaluation, AttendanceStatus
from excel_exporter import build_evaluation_report


def create_app(config_object=None):
    """Application factory. Keeps the app importable/testable without
    side effects at module import time."""
    app = Flask(__name__)
    app.config.from_object(config_object or get_config())

    db.init_app(app)

    with app.app_context():
        db.create_all()  # for demo/dev convenience; use Alembic migrations in real production

    register_routes(app)
    return app


# ---------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------

def _parse_date(value, default=None):
    if not value:
        return default or date.today()
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return default or date.today()


def _validate_rating(value, field_name):
    """Returns (int_value, error_message_or_None)."""
    try:
        rating = int(value)
    except (TypeError, ValueError):
        return None, f"'{field_name}' must be an integer between 1 and 5."
    if rating < 1 or rating > 5:
        return None, f"'{field_name}' must be between 1 and 5 (got {rating})."
    return rating, None


def register_routes(app: Flask):

    # -------------------------------------------------------------
    # Frontend
    # -------------------------------------------------------------
    @app.route("/")
    def index():
        return render_template("index.html")

    # -------------------------------------------------------------
    # Students
    # -------------------------------------------------------------
    @app.route("/api/students", methods=["GET"])
    def list_students():
        students = Student.query.order_by(Student.full_name.asc()).all()
        return jsonify([s.to_dict() for s in students]), 200

    @app.route("/api/students", methods=["POST"])
    def create_student():
        data = request.get_json(silent=True) or {}
        full_name = (data.get("full_name") or "").strip()
        if not full_name:
            return jsonify({"error": "'full_name' is required."}), 400

        student = Student(
            full_name=full_name,
            email=(data.get("email") or "").strip() or None,
            cohort=(data.get("cohort") or "").strip() or None,
        )
        db.session.add(student)
        db.session.commit()
        return jsonify(student.to_dict()), 201

    # -------------------------------------------------------------
    # Attendance
    # -------------------------------------------------------------
    @app.route("/api/attendance", methods=["POST"])
    def record_attendance():
        """
        Body:
        {
          "student_id": 1,
          "session_date": "2026-07-23",   # optional, defaults to today
          "status": "Present" | "Absent" | "Late",
          "notes": "optional string"
        }
        Also accepts { "records": [ {...}, {...} ] } for bulk roll-call.
        """
        data = request.get_json(silent=True) or {}
        records = data.get("records") if "records" in data else [data]

        valid_statuses = {s.value for s in AttendanceStatus}
        created, errors = [], []

        for i, rec in enumerate(records):
            student_id = rec.get("student_id")
            status = rec.get("status")

            if not student_id or not Student.query.get(student_id):
                errors.append({"index": i, "error": "Valid 'student_id' is required."})
                continue
            if status not in valid_statuses:
                errors.append({"index": i, "error": f"'status' must be one of {sorted(valid_statuses)}."})
                continue

            session_date = _parse_date(rec.get("session_date"))

            # Upsert: one attendance record per student per day.
            existing = Attendance.query.filter_by(
                student_id=student_id, session_date=session_date
            ).first()
            if existing:
                existing.status = status
                existing.notes = rec.get("notes")
                created.append(existing)
            else:
                entry = Attendance(
                    student_id=student_id,
                    session_date=session_date,
                    status=status,
                    notes=rec.get("notes"),
                )
                db.session.add(entry)
                created.append(entry)

        db.session.commit()
        response = {"saved": [c.to_dict() for c in created]}
        if errors:
            response["errors"] = errors
        return jsonify(response), (207 if errors and created else 400 if errors else 201)

    @app.route("/api/attendance", methods=["GET"])
    def list_attendance():
        query = Attendance.query
        date_filter = request.args.get("date")
        if date_filter:
            query = query.filter_by(session_date=_parse_date(date_filter))
        records = query.order_by(Attendance.session_date.desc()).all()
        return jsonify([r.to_dict() for r in records]), 200

    # -------------------------------------------------------------
    # Evaluations
    # -------------------------------------------------------------
    @app.route("/api/evaluations", methods=["POST"])
    def create_evaluation():
        """
        Body:
        {
          "student_id": 1,
          "session_date": "2026-07-23",
          "tech_skills": 4,
          "problem_solving": 5,
          "communication": 3,
          "evaluator_name": "Le Bref",
          "comments": "Great progress this week."
        }
        """
        data = request.get_json(silent=True) or {}

        student_id = data.get("student_id")
        student = Student.query.get(student_id) if student_id else None
        if not student:
            return jsonify({"error": "Valid 'student_id' is required."}), 400

        tech_skills, err1 = _validate_rating(data.get("tech_skills"), "tech_skills")
        problem_solving, err2 = _validate_rating(data.get("problem_solving"), "problem_solving")
        communication, err3 = _validate_rating(data.get("communication"), "communication")

        errors = [e for e in (err1, err2, err3) if e]
        if errors:
            return jsonify({"error": " ".join(errors)}), 400

        evaluation = Evaluation(
            student_id=student_id,
            session_date=_parse_date(data.get("session_date")),
            tech_skills=tech_skills,
            problem_solving=problem_solving,
            communication=communication,
            evaluator_name=(data.get("evaluator_name") or "").strip() or None,
            comments=(data.get("comments") or "").strip() or None,
        )
        # average_score is also auto-synced by the SQLAlchemy event listener
        # in models.py, but we set it explicitly too for immediate use below.
        evaluation.average_score = evaluation.compute_average()

        db.session.add(evaluation)
        db.session.commit()
        return jsonify(evaluation.to_dict()), 201

    @app.route("/api/evaluations", methods=["GET"])
    def list_evaluations():
        student_id = request.args.get("student_id")
        query = Evaluation.query
        if student_id:
            query = query.filter_by(student_id=student_id)
        records = query.order_by(Evaluation.created_at.desc()).all()
        return jsonify([r.to_dict() for r in records]), 200

    # -------------------------------------------------------------
    # Dashboard metrics (aggregations for Chart.js)
    # -------------------------------------------------------------
    @app.route("/api/dashboard-metrics", methods=["GET"])
    def dashboard_metrics():
        # --- Evaluation averages per criterion, across all evaluations ---
        criteria_avgs = db.session.query(
            func.avg(Evaluation.tech_skills),
            func.avg(Evaluation.problem_solving),
            func.avg(Evaluation.communication),
            func.avg(Evaluation.average_score),
            func.count(Evaluation.id),
        ).first()

        tech_avg, prob_avg, comm_avg, overall_avg, eval_count = criteria_avgs

        # --- Per-student average score (for a class comparison bar chart) ---
        per_student = (
            db.session.query(Student.full_name, func.avg(Evaluation.average_score))
            .join(Evaluation, Evaluation.student_id == Student.id)
            .group_by(Student.id)
            .order_by(Student.full_name.asc())
            .all()
        )

        # --- Attendance distribution (for a pie chart) ---
        attendance_counts = (
            db.session.query(Attendance.status, func.count(Attendance.id))
            .group_by(Attendance.status)
            .all()
        )
        attendance_map = {status: 0 for status in (s.value for s in AttendanceStatus)}
        for status, count in attendance_counts:
            attendance_map[status] = count

        return jsonify({
            "criteria_averages": {
                "tech_skills": round(tech_avg or 0, 2),
                "problem_solving": round(prob_avg or 0, 2),
                "communication": round(comm_avg or 0, 2),
                "overall": round(overall_avg or 0, 2),
            },
            "evaluation_count": eval_count or 0,
            "student_averages": [
                {"student_name": name, "average_score": round(avg or 0, 2)}
                for name, avg in per_student
            ],
            "attendance_distribution": attendance_map,
        }), 200

    # -------------------------------------------------------------
    # Excel export
    # -------------------------------------------------------------
    @app.route("/api/export/excel", methods=["GET"])
    def export_excel():
        evaluations = Evaluation.query.order_by(Student.full_name.asc()).join(Student).all()
        buffer = build_evaluation_report([e.to_dict() for e in evaluations])
        filename = f"TechLab_Evaluation_Report_{date.today().isoformat()}.xlsx"
        return send_file(
            buffer,
            as_attachment=True,
            download_name=filename,
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )

    # -------------------------------------------------------------
    # Error handlers
    # -------------------------------------------------------------
    @app.errorhandler(404)
    def not_found(_err):
        return jsonify({"error": "Resource not found."}), 404

    @app.errorhandler(500)
    def server_error(_err):
        db.session.rollback()
        return jsonify({"error": "Internal server error."}), 500


if __name__ == "__main__":
    application = create_app()
    application.run(debug=True, host="0.0.0.0", port=5000)
