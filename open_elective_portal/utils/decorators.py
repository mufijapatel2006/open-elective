from functools import wraps
from flask import flash, g, redirect, session, url_for
from db import fetch_one


def load_logged_in_user():
    """Load the authenticated user record into flask.g for the active request."""
    user_id = session.get("user_id")
    if not user_id:
        g.current_user = None
        return None

    user = fetch_one(
        """
        SELECT
            u.id,
            u.full_name,
            u.email,
            u.roll_number,
            u.role,
            u.department_id,
            u.mdm,
            u.is_active,
            d.code AS dept_code,
            d.short_label AS dept_short_label,
            d.name AS dept_name
        FROM users u
        LEFT JOIN departments d ON d.id = u.department_id
        WHERE u.id = %s
        """,
        (user_id,),
    )
    if not user or not user["is_active"]:
        session.clear()
        g.current_user = None
        return None

    g.current_user = user
    return user


def redirect_to_role_dashboard(role):
    if role == "admin":
        return redirect(url_for("admin.dashboard"))
    if role == "faculty":
        return redirect(url_for("faculty.dashboard"))
    return redirect(url_for("student.dashboard"))


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        user = getattr(g, "current_user", None) or load_logged_in_user()
        if not user:
            flash("Please sign in to access your dashboard.", "warning")
            return redirect(url_for("auth.login"))
        return view(*args, **kwargs)

    return wrapped


def roles_required(*allowed_roles):
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            user = getattr(g, "current_user", None) or load_logged_in_user()
            if not user:
                flash("Please sign in to continue.", "warning")
                return redirect(url_for("auth.login"))
            if user["role"] not in allowed_roles:
                flash("You are not authorized to access that section.", "danger")
                return redirect_to_role_dashboard(user["role"])
            return view(*args, **kwargs)

        return wrapped

    return decorator
