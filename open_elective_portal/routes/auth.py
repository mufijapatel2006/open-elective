from flask import Blueprint, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from db import DBIntegrityError, execute_query, fetch_all, fetch_one
from services.elective_service import (
    MDM_OPTIONS,
    VALID_MDM_VALUES,
    ensure_mdm_schema,
    get_all_departments,
    get_current_session,
    get_electives_with_seat_stats,
    is_elective_blocked_by_mdm,
)
from utils.decorators import load_logged_in_user, login_required, redirect_to_role_dashboard
from utils.validators import is_valid_email, is_valid_roll_number

auth_bp = Blueprint("auth", __name__)


@auth_bp.route("/")
def index():
    user = load_logged_in_user()
    if user:
        return redirect_to_role_dashboard(user["role"])
    return redirect(url_for("auth.login"))


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    user = load_logged_in_user()
    if user:
        return redirect_to_role_dashboard(user["role"])

    if request.method == "POST":
        identifier = (request.form.get("identifier") or "").strip()
        password = request.form.get("password") or ""

        if not identifier or not password:
            flash("Please enter your email (or roll number) and password.", "danger")
            return render_template("login.html", identifier=identifier)

        account = fetch_one(
            """
            SELECT id, full_name, email, roll_number, password_hash, role, department_id, is_active
            FROM users
            WHERE LOWER(email) = %s OR UPPER(roll_number) = %s
            LIMIT 1
            """,
            (identifier.lower(), identifier.upper()),
        )

        if not account or not check_password_hash(account["password_hash"], password):
            flash("Invalid credentials. Please verify your email/roll number and password.", "danger")
            return render_template("login.html", identifier=identifier)

        if not account["is_active"]:
            flash("Your account has been deactivated. Please contact the administrator.", "danger")
            return render_template("login.html", identifier=identifier)

        session.clear()
        session.permanent = True
        session["user_id"] = account["id"]
        session["role"] = account["role"]

        flash(f"Welcome back, {account['full_name']}.", "success")
        return redirect_to_role_dashboard(account["role"])

    return render_template("login.html", identifier=request.args.get("identifier", ""))


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    user = load_logged_in_user()
    if user:
        return redirect_to_role_dashboard(user["role"])

    ensure_mdm_schema()
    departments = get_all_departments(active_only=True)

    if request.method == "POST":
        full_name = (request.form.get("full_name") or "").strip()
        roll_number = (request.form.get("roll_number") or "").strip().upper()
        email = (request.form.get("email") or "").strip().lower()
        department_id = request.form.get("department_id") or ""
        mdm = (request.form.get("mdm") or "").strip()
        password = request.form.get("password") or ""
        confirm_password = request.form.get("confirm_password") or ""

        form_data = {
            "full_name": full_name,
            "roll_number": roll_number,
            "email": email,
            "department_id": department_id,
            "mdm": mdm,
        }

        if len(full_name) < 3:
            flash("Full name must be at least 3 characters.", "danger")
            return render_template("register.html", departments=departments, mdm_options=MDM_OPTIONS, form_data=form_data)

        if not is_valid_roll_number(roll_number):
            flash("Roll number must be 3–40 characters (letters, numbers, -, _, /).", "danger")
            return render_template("register.html", departments=departments, mdm_options=MDM_OPTIONS, form_data=form_data)

        if not is_valid_email(email):
            flash("Please provide a valid institutional or personal email address.", "danger")
            return render_template("register.html", departments=departments, mdm_options=MDM_OPTIONS, form_data=form_data)

        dept = fetch_one("SELECT id FROM departments WHERE id = %s AND is_active = 1", (department_id,))
        if not dept:
            flash("Please select a valid engineering branch.", "danger")
            return render_template("register.html", departments=departments, mdm_options=MDM_OPTIONS, form_data=form_data)

        if mdm not in VALID_MDM_VALUES:
            flash("Please select your MDM option (Artificial Intelligence, Cyber Security, or None of the above).", "danger")
            return render_template("register.html", departments=departments, mdm_options=MDM_OPTIONS, form_data=form_data)

        if len(password) < 8:
            flash("Password must be at least 8 characters long.", "danger")
            return render_template("register.html", departments=departments, mdm_options=MDM_OPTIONS, form_data=form_data)

        if password != confirm_password:
            flash("Passwords do not match.", "danger")
            return render_template("register.html", departments=departments, mdm_options=MDM_OPTIONS, form_data=form_data)

        existing = fetch_one(
            "SELECT id, email, roll_number FROM users WHERE email = %s OR roll_number = %s LIMIT 1",
            (email, roll_number),
        )
        if existing:
            if existing["email"] == email:
                flash("An account with this email address already exists.", "danger")
            else:
                flash("An account with this roll number is already registered.", "danger")
            return render_template("register.html", departments=departments, mdm_options=MDM_OPTIONS, form_data=form_data)

        try:
            execute_query(
                """
                INSERT INTO users (full_name, email, roll_number, password_hash, role, department_id, mdm, is_active)
                VALUES (%s, %s, %s, %s, 'student', %s, %s, 1)
                """,
                (full_name, email, roll_number, generate_password_hash(password), dept["id"], mdm),
            )
        except DBIntegrityError:
            flash("Duplicate registration detected. Please use unique email and roll number.", "danger")
            return render_template("register.html", departments=departments, mdm_options=MDM_OPTIONS, form_data=form_data)

        flash("Registration successful! You can now sign in with your credentials.", "success")
        return redirect(url_for("auth.login", identifier=roll_number))

    return render_template("register.html", departments=departments, mdm_options=MDM_OPTIONS, form_data={})


@auth_bp.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    user = g.current_user
    faculty_profile = None
    if user["role"] == "faculty":
        faculty_profile = fetch_one(
            """
            SELECT fp.employee_code, fp.designation, e.title AS assigned_elective_title
            FROM faculty_profiles fp
            LEFT JOIN electives e ON e.id = fp.assigned_elective_id
            WHERE fp.user_id = %s
            """,
            (user["id"],),
        )

    if request.method == "POST":
        action = request.form.get("action")
        if action == "update_profile":
            full_name = (request.form.get("full_name") or "").strip()
            if len(full_name) < 3:
                flash("Name must be at least 3 characters.", "danger")
                return redirect(url_for("auth.profile"))
            execute_query("UPDATE users SET full_name = %s WHERE id = %s", (full_name, user["id"]))
            flash("Profile updated successfully.", "success")
            return redirect(url_for("auth.profile"))

        if action == "change_password":
            current_pw = request.form.get("current_password") or ""
            new_pw = request.form.get("new_password") or ""
            confirm_pw = request.form.get("confirm_password") or ""

            row = fetch_one("SELECT password_hash FROM users WHERE id = %s", (user["id"],))
            if not row or not check_password_hash(row["password_hash"], current_pw):
                flash("Current password is incorrect.", "danger")
                return redirect(url_for("auth.profile"))
            if len(new_pw) < 8:
                flash("New password must be at least 8 characters.", "danger")
                return redirect(url_for("auth.profile"))
            if new_pw != confirm_pw:
                flash("New passwords do not match.", "danger")
                return redirect(url_for("auth.profile"))

            execute_query(
                "UPDATE users SET password_hash = %s WHERE id = %s",
                (generate_password_hash(new_pw), user["id"]),
            )
            flash("Password updated successfully.", "success")
            return redirect(url_for("auth.profile"))

    return render_template("profile.html", user=user, faculty_profile=faculty_profile)


@auth_bp.route("/matrix-checker")
def matrix_checker():
    session_row = get_current_session()
    departments = get_all_departments(active_only=True)
    electives = get_electives_with_seat_stats(session_row["id"], include_inactive=False)

    raw_branch_id = request.args.get("branch_id", "")
    raw_mdm = request.args.get("mdm", "")
    selected_branch = None
    if raw_branch_id.isdigit():
        selected_branch = next((d for d in departments if str(d["id"]) == raw_branch_id), None)
    if not selected_branch and getattr(g, "current_user", None) and g.current_user.get("department_id"):
        selected_branch = next(
            (d for d in departments if d["id"] == g.current_user["department_id"]),
            None,
        )
    if not selected_branch and departments:
        selected_branch = departments[0]

    if raw_mdm in VALID_MDM_VALUES:
        selected_mdm = raw_mdm
    elif getattr(g, "current_user", None) and g.current_user.get("mdm") in VALID_MDM_VALUES:
        selected_mdm = g.current_user["mdm"]
    else:
        selected_mdm = "None"

    rows = fetch_all(
        """
        SELECT el.elective_id, el.department_id, el.is_valid
        FROM eligibility el
        JOIN electives e ON e.id = el.elective_id
        WHERE e.session_id = %s AND e.is_active = 1
        """,
        (session_row["id"],),
    )
    matrix_map = {(r["elective_id"], r["department_id"]): bool(r["is_valid"]) for r in rows}

    branch_results = []
    if selected_branch:
        for e in electives:
            branch_ok = matrix_map.get((e["id"], selected_branch["id"]), False)
            mdm_blocked = is_elective_blocked_by_mdm(e, selected_mdm)
            is_valid = branch_ok and not mdm_blocked
            if not branch_ok and mdm_blocked:
                reason = f"Restricted for {selected_branch['code']} branch & {selected_mdm} MDM"
            elif not branch_ok:
                reason = f"Restricted for {selected_branch['code']} branch"
            elif mdm_blocked:
                reason = f"Restricted for {selected_mdm} MDM"
            else:
                reason = "Eligible"
            branch_results.append({**e, "is_valid": is_valid, "reason": reason})

    return render_template(
        "matrix_checker.html",
        academic_session=session_row,
        departments=departments,
        electives=electives,
        selected_branch=selected_branch,
        selected_mdm=selected_mdm,
        mdm_options=MDM_OPTIONS,
        matrix_map=matrix_map,
        branch_results=branch_results,
    )


@auth_bp.route("/logout", methods=["POST"])
@login_required
def logout():
    session.clear()
    flash("You have been signed out securely.", "info")
    return redirect(url_for("auth.login"))
