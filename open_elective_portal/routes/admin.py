from flask import Blueprint, flash, g, redirect, render_template, request, url_for

from db import DBIntegrityError, execute_query, fetch_all, fetch_one, transaction
from services.elective_service import (
    MDM_OPTIONS,
    VALID_MDM_VALUES,
    BusinessRuleError,
    admin_correct_student_selection,
    get_all_departments,
    get_current_session,
    get_electives_with_seat_stats,
    get_selection_records,
    get_selection_settings,
)
from utils.decorators import roles_required
from utils.exporters import build_csv_response, build_xlsx_response
from utils.validators import (
    evaluate_selection_window,
    is_valid_code,
    parse_datetime_local,
    parse_positive_int,
)

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


@admin_bp.route("/dashboard")
@roles_required("admin")
def dashboard():
    session_row = get_current_session()
    session_id = session_row["id"]
    settings = get_selection_settings(session_id)
    window_open, window_message = evaluate_selection_window(settings)

    counts = fetch_one(
        """
        SELECT
            (SELECT COUNT(*) FROM users WHERE role = 'student' AND is_active = 1) AS total_students,
            (SELECT COUNT(*) FROM departments WHERE is_active = 1) AS total_departments,
            (SELECT COUNT(*) FROM electives WHERE session_id = %s AND is_active = 1) AS total_electives,
            (SELECT COUNT(*) FROM selections WHERE session_id = %s) AS total_selections,
            (SELECT COALESCE(SUM(intake), 0) FROM electives WHERE session_id = %s AND is_active = 1) AS total_intake
        """,
        (session_id, session_id, session_id),
    )

    dept_stats = fetch_all(
        """
        SELECT
            d.id,
            d.code,
            d.short_label,
            d.name,
            COUNT(DISTINCT CASE WHEN u.role = 'student' AND u.is_active = 1 THEN u.id END) AS registered_students,
            COUNT(DISTINCT CASE WHEN s.session_id = %s THEN s.id END) AS submitted_selections
        FROM departments d
        LEFT JOIN users u ON u.department_id = d.id
        LEFT JOIN selections s ON s.student_id = u.id AND s.session_id = %s
        WHERE d.is_active = 1
        GROUP BY d.id, d.code, d.short_label, d.name
        ORDER BY d.id ASC
        """,
        (session_id, session_id),
    )

    elective_stats = get_electives_with_seat_stats(session_id, include_inactive=False)

    return render_template(
        "admin_dashboard.html",
        user=g.current_user,
        academic_session=session_row,
        settings=settings,
        window_open=window_open,
        window_message=window_message,
        counts=counts,
        dept_stats=dept_stats,
        elective_stats=elective_stats,
    )


@admin_bp.route("/settings", methods=["POST"])
@roles_required("admin")
def update_settings():
    session_row = get_current_session()
    session_id = session_row["id"]

    try:
        opens_at = parse_datetime_local(request.form.get("opens_at"), "Opening Date & Time")
        closes_at = parse_datetime_local(request.form.get("closes_at"), "Closing Date & Time")
        if closes_at <= opens_at:
            raise ValueError("Closing date & time must be after the opening date & time.")

        is_open = 1 if request.form.get("is_selection_open") == "1" else 0
        mdm_note = (request.form.get("mdm_future_policy_note") or "").strip()[:255]

        execute_query(
            """
            UPDATE selection_settings
            SET opens_at = %s,
                closes_at = %s,
                is_selection_open = %s,
                mdm_future_policy_note = %s,
                updated_by = %s
            WHERE session_id = %s
            """,
            (opens_at, closes_at, is_open, mdm_note or None, g.current_user["id"], session_id),
        )
        flash("Selection window and MDM configuration updated.", "success")
    except ValueError as exc:
        flash(str(exc), "danger")

    return redirect(url_for("admin.dashboard"))


@admin_bp.route("/departments", methods=["GET", "POST"])
@roles_required("admin")
def manage_departments():
    session_row = get_current_session()

    if request.method == "POST":
        action = request.form.get("action")
        try:
            if action == "create":
                code = (request.form.get("code") or "").strip()
                short_label = (request.form.get("short_label") or code).strip()
                name = (request.form.get("name") or "").strip()
                if not is_valid_code(code):
                    raise ValueError("Department code must be 2–30 valid characters.")
                if len(name) < 3:
                    raise ValueError("Department full name must be at least 3 characters.")

                with transaction() as conn:
                    cur = conn.cursor()
                    try:
                        cur.execute(
                            "INSERT INTO departments (code, short_label, name, is_active) VALUES (%s, %s, %s, 1)",
                            (code, short_label[:20], name[:150]),
                        )
                        new_dept_id = cur.lastrowid
                        cur.execute(
                            """
                            INSERT INTO eligibility (elective_id, department_id, is_valid, note)
                            SELECT id, %s, 1, 'Default eligible for newly added branch'
                            FROM electives
                            WHERE session_id = %s
                            """,
                            (new_dept_id, session_row["id"]),
                        )
                    finally:
                        cur.close()
                flash(f"Department '{name}' added and initialized in eligibility matrix.", "success")

            elif action == "edit":
                dept_id = parse_positive_int(request.form.get("department_id"), "Department")
                code = (request.form.get("code") or "").strip()
                short_label = (request.form.get("short_label") or code).strip()
                name = (request.form.get("name") or "").strip()
                if not is_valid_code(code) or len(name) < 3:
                    raise ValueError("Provide a valid department code and full name.")
                execute_query(
                    "UPDATE departments SET code = %s, short_label = %s, name = %s WHERE id = %s",
                    (code, short_label[:20], name[:150], dept_id),
                )
                flash("Department details updated.", "success")

            elif action == "toggle":
                dept_id = parse_positive_int(request.form.get("department_id"), "Department")
                execute_query(
                    "UPDATE departments SET is_active = CASE WHEN is_active = 1 THEN 0 ELSE 1 END WHERE id = %s",
                    (dept_id,),
                )
                flash("Department status updated.", "success")
        except DBIntegrityError:
            flash("Department code or name already exists.", "danger")
        except ValueError as exc:
            flash(str(exc), "danger")

        return redirect(url_for("admin.manage_departments"))

    departments = fetch_all(
        """
        SELECT
            d.id,
            d.code,
            d.short_label,
            d.name,
            d.is_active,
            COUNT(DISTINCT CASE WHEN u.role = 'student' THEN u.id END) AS student_count,
            COUNT(DISTINCT e.id) AS elective_count
        FROM departments d
        LEFT JOIN users u ON u.department_id = d.id
        LEFT JOIN electives e ON e.department_id = d.id AND e.session_id = %s
        GROUP BY d.id, d.code, d.short_label, d.name, d.is_active
        ORDER BY d.id ASC
        """,
        (session_row["id"],),
    )

    return render_template(
        "manage_departments.html",
        user=g.current_user,
        academic_session=session_row,
        departments=departments,
    )


@admin_bp.route("/electives", methods=["GET", "POST"])
@roles_required("admin")
def manage_electives():
    session_row = get_current_session()
    session_id = session_row["id"]

    if request.method == "POST":
        action = request.form.get("action")
        try:
            if action == "create":
                department_id = parse_positive_int(request.form.get("department_id"), "Department")
                course_code = (request.form.get("course_code") or "").strip().upper()
                title = (request.form.get("title") or "").strip()
                intake = parse_positive_int(request.form.get("intake"), "Intake")
                mdm_track = (request.form.get("mdm_restricted_track") or "").strip()
                if mdm_track not in VALID_MDM_VALUES or mdm_track == "None":
                    mdm_track = None
                mdm_note = (request.form.get("mdm_future_restriction") or "").strip()[:120]
                if mdm_track and not mdm_note:
                    mdm_note = f"Invalid for {mdm_track} MDM"

                if not is_valid_code(course_code):
                    raise ValueError("Course code must be 2–30 valid characters.")
                if len(title) < 3:
                    raise ValueError("Elective title must be at least 3 characters.")

                with transaction() as conn:
                    cur = conn.cursor()
                    try:
                        cur.execute(
                            """
                            INSERT INTO electives
                                (session_id, department_id, course_code, title, intake, is_active, mdm_restricted_track, mdm_future_restriction, mdm_enforcement_enabled)
                            VALUES (%s, %s, %s, %s, %s, 1, %s, %s, %s)
                            """,
                            (
                                session_id,
                                department_id,
                                course_code,
                                title[:180],
                                intake,
                                mdm_track,
                                mdm_note or None,
                                1 if mdm_track else 0,
                            ),
                        )
                        new_elective_id = cur.lastrowid
                        cur.execute(
                            """
                            INSERT INTO eligibility (elective_id, department_id, is_valid, note)
                            SELECT %s, id,
                                   CASE WHEN id = %s THEN 0 ELSE 1 END,
                                   CASE WHEN id = %s THEN 'Home branch default restriction' ELSE 'Default eligible' END
                            FROM departments
                            """,
                            (new_elective_id, department_id, department_id),
                        )
                    finally:
                        cur.close()
                flash(f"Open Elective '{title}' created with intake {intake}.", "success")

            elif action == "edit":
                elective_id = parse_positive_int(request.form.get("elective_id"), "Elective")
                department_id = parse_positive_int(request.form.get("department_id"), "Department")
                course_code = (request.form.get("course_code") or "").strip().upper()
                title = (request.form.get("title") or "").strip()
                intake = parse_positive_int(request.form.get("intake"), "Intake")
                mdm_track = (request.form.get("mdm_restricted_track") or "").strip()
                if mdm_track not in VALID_MDM_VALUES or mdm_track == "None":
                    mdm_track = None
                mdm_note = (request.form.get("mdm_future_restriction") or "").strip()[:120]
                if mdm_track and not mdm_note:
                    mdm_note = f"Invalid for {mdm_track} MDM"

                if not is_valid_code(course_code) or len(title) < 3:
                    raise ValueError("Please provide a valid course code and elective title.")

                filled = fetch_one(
                    "SELECT COUNT(*) AS cnt FROM selections WHERE session_id = %s AND elective_id = %s",
                    (session_id, elective_id),
                )["cnt"]
                if intake < filled:
                    raise ValueError(
                        f"Intake cannot be reduced to {intake} because {filled} students are already enrolled."
                    )

                execute_query(
                    """
                    UPDATE electives
                    SET department_id = %s,
                        course_code = %s,
                        title = %s,
                        intake = %s,
                        mdm_restricted_track = %s,
                        mdm_future_restriction = %s,
                        mdm_enforcement_enabled = %s
                    WHERE id = %s AND session_id = %s
                    """,
                    (
                        department_id,
                        course_code,
                        title[:180],
                        intake,
                        mdm_track,
                        mdm_note or None,
                        1 if mdm_track else 0,
                        elective_id,
                        session_id,
                    ),
                )
                flash(f"Updated elective '{title}'.", "success")

            elif action == "toggle":
                elective_id = parse_positive_int(request.form.get("elective_id"), "Elective")
                execute_query(
                    "UPDATE electives SET is_active = CASE WHEN is_active = 1 THEN 0 ELSE 1 END WHERE id = %s AND session_id = %s",
                    (elective_id, session_id),
                )
                flash("Elective availability status updated.", "success")
        except DBIntegrityError:
            flash("An elective with this course code or title already exists for this session.", "danger")
        except ValueError as exc:
            flash(str(exc), "danger")

        return redirect(url_for("admin.manage_electives"))

    electives = get_electives_with_seat_stats(session_id, include_inactive=True)
    departments = get_all_departments(active_only=False)

    return render_template(
        "manage_electives.html",
        user=g.current_user,
        academic_session=session_row,
        electives=electives,
        departments=departments,
        mdm_options=MDM_OPTIONS,
    )


@admin_bp.route("/eligibility-matrix", methods=["GET", "POST"])
@roles_required("admin")
def eligibility_matrix():
    session_row = get_current_session()
    session_id = session_row["id"]
    settings = get_selection_settings(session_id)

    departments = get_all_departments(active_only=True)
    electives = get_electives_with_seat_stats(session_id, include_inactive=True)

    if request.method == "POST":
        action = request.form.get("action")
        if action == "save_matrix":
            with transaction() as conn:
                cur = conn.cursor()
                try:
                    for elective in electives:
                        for dept in departments:
                            field_name = f"cell_{elective['id']}_{dept['id']}"
                            is_valid = 1 if request.form.get(field_name) == "1" else 0
                            note = (
                                "Eligible per administrator matrix"
                                if is_valid
                                else "Restricted per administrator matrix"
                            )
                            cur.execute(
                                """
                                UPDATE eligibility
                                SET is_valid = %s, note = %s
                                WHERE elective_id = %s AND department_id = %s
                                """,
                                (is_valid, note, elective["id"], dept["id"]),
                            )
                            if cur.rowcount == 0:
                                cur.execute(
                                    """
                                    INSERT INTO eligibility (elective_id, department_id, is_valid, note)
                                    VALUES (%s, %s, %s, %s)
                                    """,
                                    (elective["id"], dept["id"], is_valid, note),
                                )

                        mdm_track = (request.form.get(f"mdm_track_{elective['id']}") or "").strip()
                        if mdm_track not in VALID_MDM_VALUES or mdm_track == "None":
                            mdm_track = None
                        mdm_text = (request.form.get(f"mdm_note_{elective['id']}") or "").strip()[:120]
                        if mdm_track and not mdm_text:
                            mdm_text = f"Invalid for {mdm_track} MDM"
                        mdm_enabled = 1 if request.form.get(f"mdm_enabled_{elective['id']}") == "1" else 0
                        cur.execute(
                            """
                            UPDATE electives
                            SET mdm_restricted_track = %s,
                                mdm_future_restriction = %s,
                                mdm_enforcement_enabled = %s
                            WHERE id = %s
                            """,
                            (mdm_track, mdm_text or None, mdm_enabled, elective["id"]),
                        )
                finally:
                    cur.close()
            flash("Eligibility matrix and MDM configuration saved.", "success")
            return redirect(url_for("admin.eligibility_matrix"))

    rows = fetch_all(
        """
        SELECT el.elective_id, el.department_id, el.is_valid
        FROM eligibility el
        JOIN electives e ON e.id = el.elective_id
        WHERE e.session_id = %s
        """,
        (session_id,),
    )
    matrix_map = {(r["elective_id"], r["department_id"]): bool(r["is_valid"]) for r in rows}

    return render_template(
        "eligibility_matrix.html",
        user=g.current_user,
        academic_session=session_row,
        settings=settings,
        departments=departments,
        electives=electives,
        mdm_options=MDM_OPTIONS,
        matrix_map=matrix_map,
    )


@admin_bp.route("/students", methods=["GET", "POST"])
@roles_required("admin")
def manage_students():
    session_row = get_current_session()
    session_id = session_row["id"]

    if request.method == "POST":
        action = request.form.get("action")
        if action == "toggle_active":
            try:
                student_id = parse_positive_int(request.form.get("student_id"), "Student")
                execute_query(
                    "UPDATE users SET is_active = CASE WHEN is_active = 1 THEN 0 ELSE 1 END WHERE id = %s AND role = 'student'",
                    (student_id,),
                )
                flash("Student account status updated.", "success")
            except ValueError as exc:
                flash(str(exc), "danger")
        elif action == "update_mdm":
            try:
                student_id = parse_positive_int(request.form.get("student_id"), "Student")
                mdm = (request.form.get("mdm") or "").strip()
                if mdm not in VALID_MDM_VALUES:
                    raise ValueError("Invalid MDM selection.")
                execute_query(
                    "UPDATE users SET mdm = %s WHERE id = %s AND role = 'student'",
                    (mdm, student_id),
                )
                flash("Student MDM updated.", "success")
            except ValueError as exc:
                flash(str(exc), "danger")
        elif action == "delete_student":
            try:
                student_id = parse_positive_int(request.form.get("student_id"), "Student")
                with transaction() as conn:
                    cur = conn.cursor(dictionary=True)
                    try:
                        cur.execute(
                            "SELECT id, full_name, roll_number FROM users WHERE id = %s AND role = 'student'",
                            (student_id,),
                        )
                        target = cur.fetchone()
                        if not target:
                            raise ValueError("Student account was not found.")
                        cur.execute(
                            "DELETE FROM selection_audit_logs WHERE student_id = %s OR changed_by = %s",
                            (student_id, student_id),
                        )
                        cur.execute("DELETE FROM selections WHERE student_id = %s", (student_id,))
                        cur.execute("DELETE FROM users WHERE id = %s AND role = 'student'", (student_id,))
                    finally:
                        cur.close()
                flash(
                    f"Removed student '{target['full_name']}' ({target['roll_number']}) and freed any reserved seat.",
                    "success",
                )
            except ValueError as exc:
                flash(str(exc), "danger")
        return redirect(url_for("admin.manage_students"))

    search = (request.form.get("q") if request.method == "POST" else request.args.get("q")) or ""
    dept_filter = request.args.get("department_id", "")
    status_filter = request.args.get("status", "")

    conditions = ["u.role = 'student'"]
    params = [session_id]

    if dept_filter.isdigit():
        conditions.append("u.department_id = %s")
        params.append(int(dept_filter))
    if status_filter == "selected":
        conditions.append("s.id IS NOT NULL")
    elif status_filter == "pending":
        conditions.append("s.id IS NULL")
    if search.strip():
        like = f"%{search.strip()}%"
        conditions.append("(u.full_name LIKE %s OR u.roll_number LIKE %s OR u.email LIKE %s)")
        params.extend([like, like, like])

    where_clause = " AND ".join(conditions)
    students = fetch_all(
        f"""
        SELECT
            u.id,
            u.full_name,
            u.roll_number,
            u.email,
            u.mdm,
            u.is_active,
            u.created_at,
            d.code AS dept_code,
            d.name AS dept_name,
            e.id AS elective_id,
            e.title AS selected_elective,
            s.selected_at
        FROM users u
        LEFT JOIN departments d ON d.id = u.department_id
        LEFT JOIN selections s ON s.student_id = u.id AND s.session_id = %s
        LEFT JOIN electives e ON e.id = s.elective_id
        WHERE {where_clause}
        ORDER BY u.roll_number ASC, u.full_name ASC
        """,
        tuple(params),
    )

    departments = get_all_departments(active_only=False)
    electives = get_electives_with_seat_stats(session_id, include_inactive=False)

    return render_template(
        "manage_students.html",
        user=g.current_user,
        academic_session=session_row,
        students=students,
        departments=departments,
        electives=electives,
        mdm_options=MDM_OPTIONS,
        search=search,
        dept_filter=dept_filter,
        status_filter=status_filter,
    )


@admin_bp.route("/selections", methods=["GET", "POST"])
@roles_required("admin")
def manage_selections():
    session_row = get_current_session()
    session_id = session_row["id"]

    if request.method == "POST":
        action = request.form.get("action")
        if action == "correct_selection":
            try:
                student_id = parse_positive_int(request.form.get("student_id"), "Student")
                raw_elective = request.form.get("new_elective_id")
                new_elective_id = int(raw_elective) if raw_elective and raw_elective.isdigit() else None
                reason = request.form.get("reason") or ""
                allow_override = request.form.get("allow_ineligible") == "1"

                msg = admin_correct_student_selection(
                    admin_id=g.current_user["id"],
                    student_id=student_id,
                    new_elective_id=new_elective_id,
                    reason=reason,
                    allow_ineligible=allow_override,
                )
                flash(msg, "success")
            except (ValueError, BusinessRuleError) as exc:
                flash(str(exc), "danger")
        return redirect(url_for("admin.manage_selections"))

    search = request.args.get("q", "")
    dept_filter = request.args.get("department_id", "")
    elective_filter = request.args.get("elective_id", "")

    records = get_selection_records(
        session_id=session_id,
        search=search,
        department_id=int(dept_filter) if dept_filter.isdigit() else None,
        elective_id=int(elective_filter) if elective_filter.isdigit() else None,
    )

    all_students = fetch_all(
        """
        SELECT u.id, u.full_name, u.roll_number, d.code AS dept_code, s.elective_id
        FROM users u
        LEFT JOIN departments d ON d.id = u.department_id
        LEFT JOIN selections s ON s.student_id = u.id AND s.session_id = %s
        WHERE u.role = 'student' AND u.is_active = 1
        ORDER BY u.roll_number ASC
        """,
        (session_id,),
    )

    audit_logs = fetch_all(
        """
        SELECT
            l.id,
            l.action_type,
            l.reason,
            l.created_at,
            st.full_name AS student_name,
            st.roll_number,
            oe.title AS old_elective_title,
            ne.title AS new_elective_title,
            actor.full_name AS actor_name,
            actor.role AS actor_role
        FROM selection_audit_logs l
        JOIN users st ON st.id = l.student_id
        JOIN users actor ON actor.id = l.changed_by
        LEFT JOIN electives oe ON oe.id = l.old_elective_id
        LEFT JOIN electives ne ON ne.id = l.new_elective_id
        WHERE l.session_id = %s
        ORDER BY l.created_at DESC, l.id DESC
        LIMIT 100
        """,
        (session_id,),
    )

    departments = get_all_departments(active_only=False)
    electives = get_electives_with_seat_stats(session_id, include_inactive=False)

    return render_template(
        "selections.html",
        user=g.current_user,
        academic_session=session_row,
        records=records,
        all_students=all_students,
        audit_logs=audit_logs,
        departments=departments,
        electives=electives,
        search=search,
        dept_filter=dept_filter,
        elective_filter=elective_filter,
    )


@admin_bp.route("/selections/export")
@roles_required("admin")
def export_selections():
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
        "Email",
        "Student Branch",
        "MDM",
        "Course Code",
        "Selected Open Elective",
        "Offering Department",
        "Selected Timestamp",
    ]
    rows = [
        [
            r["roll_number"],
            r["student_name"],
            r["email"],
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
            "OE-I Selections 2026-27",
            headers,
            rows,
            "oe1_selections_ay_2026_27.xlsx",
        )
    return build_csv_response(headers, rows, "oe1_selections_ay_2026_27.csv")
