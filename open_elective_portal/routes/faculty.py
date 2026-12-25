from flask import Blueprint, g, render_template, request

from db import fetch_one
from services.elective_service import (
    get_all_departments,
    get_current_session,
    get_electives_with_seat_stats,
    get_selection_records,
)
from utils.decorators import roles_required
from utils.exporters import build_csv_response, build_xlsx_response

faculty_bp = Blueprint("faculty", __name__, url_prefix="/faculty")


@faculty_bp.route("/dashboard")
@roles_required("faculty")
def dashboard():
    user = g.current_user
    session_row = get_current_session()
    session_id = session_row["id"]

    faculty_profile = fetch_one(
        """
        SELECT fp.employee_code, fp.designation, fp.assigned_elective_id, e.title AS assigned_elective_title
        FROM faculty_profiles fp
        LEFT JOIN electives e ON e.id = fp.assigned_elective_id
        WHERE fp.user_id = %s
        """,
        (user["id"],),
    )

    search = request.args.get("q", "")
    dept_filter = request.args.get("department_id", "")
    elective_filter = request.args.get("elective_id", "")

    electives = get_electives_with_seat_stats(session_id, include_inactive=False)
    departments = get_all_departments(active_only=True)

    records = get_selection_records(
        session_id=session_id,
        search=search,
        department_id=int(dept_filter) if dept_filter.isdigit() else None,
        elective_id=int(elective_filter) if elective_filter.isdigit() else None,
    )

    total_enrolled = sum(e["filled_seats"] for e in electives)
    total_intake = sum(e["intake"] for e in electives)

    return render_template(
        "faculty_dashboard.html",
        user=user,
        faculty_profile=faculty_profile,
        academic_session=session_row,
        electives=electives,
        departments=departments,
        records=records,
        total_enrolled=total_enrolled,
        total_intake=total_intake,
        search=search,
        dept_filter=dept_filter,
        elective_filter=elective_filter,
    )


@faculty_bp.route("/export")
@roles_required("faculty")
def export_allocations():
    session_row = get_current_session()
    fmt = (request.args.get("format") or "csv").lower()
    search = request.args.get("q", "")
    dept_filter = request.args.get("department_id", "")
    elective_filter = request.args.get("elective_id", "")

    records = get_selection_records(
        session_id=session_row["id"],
        search=search,
        department_id=int(dept_filter) if dept_filter.isdigit() else None,
        elective_id=int(elective_filter) if elective_filter.isdigit() else None,
    )

    headers = [
        "Roll Number",
        "Student Name",
        "Student Branch",
        "MDM",
        "Course Code",
        "Enrolled Open Elective",
        "Offering Department",
        "Allocated At",
    ]
    rows = [
        [
            r["roll_number"],
            r["student_name"],
            f"{r['student_dept_code']} - {r['student_dept_name']}",
            "None of the above" if (r.get("student_mdm") in (None, "", "None")) else r["student_mdm"],
            r["course_code"],
            r["elective_title"],
            r["offering_dept_name"],
            r["selected_at"].strftime("%Y-%m-%d %H:%M:%S") if r["selected_at"] else "",
        ]
        for r in records
    ]

    if fmt == "xlsx":
        return build_xlsx_response(
            "Faculty Allocation List",
            headers,
            rows,
            "faculty_oe1_allocations_2026_27.xlsx",
        )
    return build_csv_response(headers, rows, "faculty_oe1_allocations_2026_27.csv")
