from flask import Blueprint, flash, g, redirect, render_template, request, url_for

from services.elective_service import (
    BusinessRuleError,
    get_current_session,
    get_electives_with_seat_stats,
    get_selection_settings,
    get_student_selection,
    submit_student_selection,
)
from utils.decorators import roles_required
from utils.validators import evaluate_selection_window, parse_positive_int

student_bp = Blueprint("student", __name__, url_prefix="/student")


@student_bp.route("/dashboard")
@roles_required("student")
def dashboard():
    user = g.current_user
    session_row = get_current_session()
    settings = get_selection_settings(session_row["id"])
    window_open, window_message = evaluate_selection_window(settings)

    electives = get_electives_with_seat_stats(
        session_id=session_row["id"],
        student_department_id=user["department_id"],
        student_mdm=user.get("mdm") or "None",
        include_inactive=False,
    )
    selected = get_student_selection(session_row["id"], user["id"])

    eligible_count = sum(1 for e in electives if e["is_eligible"])
    available_eligible_count = sum(
        1 for e in electives if e["is_eligible"] and e["remaining_seats"] > 0
    )

    return render_template(
        "student_dashboard.html",
        user=user,
        academic_session=session_row,
        settings=settings,
        window_open=window_open,
        window_message=window_message,
        electives=electives,
        selected=selected,
        eligible_count=eligible_count,
        available_eligible_count=available_eligible_count,
    )


@student_bp.route("/select", methods=["POST"])
@roles_required("student")
def select_elective():
    user = g.current_user
    raw_elective_id = request.form.get("elective_id")

    try:
        elective_id = parse_positive_int(raw_elective_id, "Elective")
        elective_title = submit_student_selection(user["id"], elective_id)
        flash(
            f"Selection confirmed! You are enrolled in '{elective_title}' for AY 2026-27.",
            "success",
        )
    except (ValueError, BusinessRuleError) as exc:
        flash(str(exc), "danger")

    return redirect(url_for("student.dashboard"))


@student_bp.route("/confirmation")
@roles_required("student")
def confirmation():
    user = g.current_user
    session_row = get_current_session()
    selected = get_student_selection(session_row["id"], user["id"])
    if not selected:
        flash("You have not confirmed an Open Elective yet.", "warning")
        return redirect(url_for("student.dashboard"))

    return render_template(
        "print_confirmation.html",
        user=user,
        academic_session=session_row,
        selected=selected,
    )
