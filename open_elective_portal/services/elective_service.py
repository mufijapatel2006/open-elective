import time
from db import (
    DBIntegrityError,
    DBOperationalError,
    fetch_all,
    fetch_one,
    get_db_connection,
    get_db_engine,
    transaction,
)
from utils.validators import evaluate_selection_window

MDM_OPTIONS = [
    ("Artificial Intelligence", "Artificial Intelligence"),
    ("Cyber Security", "Cyber Security"),
    ("None", "None of the above"),
]
VALID_MDM_VALUES = {val for val, _ in MDM_OPTIONS}
_MDM_SCHEMA_READY = False


class BusinessRuleError(Exception):
    """Raised when an Open Elective business or concurrency rule is violated."""


def is_elective_blocked_by_mdm(elective, student_mdm):
    """Return True if the student's MDM track conflicts with the elective's MDM rule."""
    restricted_track = (elective.get("mdm_restricted_track") or "").strip()
    if not restricted_track or not elective.get("mdm_enforcement_enabled"):
        return False
    return bool(student_mdm and student_mdm != "None" and student_mdm == restricted_track)


def ensure_mdm_schema():
    """Safely migrate existing databases to support MDM tracking & rules."""
    global _MDM_SCHEMA_READY
    if _MDM_SCHEMA_READY:
        return

    if get_db_engine() == "sqlite":
        conn = get_db_connection()
        cur = conn.cursor()
        try:
            cur.execute("PRAGMA table_info(users)")
            user_cols = {row[1] for row in cur.fetchall()}
            if user_cols and "mdm" not in user_cols:
                cur.execute("ALTER TABLE users ADD COLUMN mdm TEXT NOT NULL DEFAULT 'None'")
            cur.execute("PRAGMA table_info(electives)")
            elec_cols = {row[1] for row in cur.fetchall()}
            if elec_cols and "mdm_restricted_track" not in elec_cols:
                cur.execute("ALTER TABLE electives ADD COLUMN mdm_restricted_track TEXT NULL")
            conn.commit()
            _MDM_SCHEMA_READY = True
            return
        finally:
            cur.close()

    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            """
            SELECT COUNT(*)
            FROM INFORMATION_SCHEMA.COLUMNS
            WHERE TABLE_SCHEMA = DATABASE()
              AND TABLE_NAME = 'users'
              AND COLUMN_NAME = 'mdm'
            """
        )
        if cur.fetchone()[0] == 0:
            cur.execute(
                "ALTER TABLE users ADD COLUMN mdm VARCHAR(60) NOT NULL DEFAULT 'None' AFTER department_id"
            )

        cur.execute(
            """
            SELECT COUNT(*)
            FROM INFORMATION_SCHEMA.COLUMNS
            WHERE TABLE_SCHEMA = DATABASE()
              AND TABLE_NAME = 'electives'
              AND COLUMN_NAME = 'mdm_restricted_track'
            """
        )
        if cur.fetchone()[0] == 0:
            cur.execute(
                "ALTER TABLE electives ADD COLUMN mdm_restricted_track VARCHAR(60) NULL AFTER is_active"
            )
            cur.execute(
                """
                UPDATE electives
                SET mdm_restricted_track = 'Artificial Intelligence',
                    mdm_future_restriction = 'Invalid for Artificial Intelligence MDM',
                    mdm_enforcement_enabled = 1
                WHERE title = 'Prompt Engineering' AND mdm_restricted_track IS NULL
                """
            )
            cur.execute(
                """
                UPDATE electives
                SET mdm_restricted_track = 'Cyber Security',
                    mdm_future_restriction = 'Invalid for Cyber Security MDM',
                    mdm_enforcement_enabled = 1
                WHERE title = 'Information Security' AND mdm_restricted_track IS NULL
                """
            )

        conn.commit()
        _MDM_SCHEMA_READY = True
    except Exception:
        if conn.in_transaction:
            conn.rollback()
        raise
    finally:
        cur.close()


def get_current_session():
    ensure_mdm_schema()
    session_row = fetch_one(
        "SELECT id, session_name, is_current FROM academic_sessions WHERE is_current = 1 ORDER BY id DESC LIMIT 1"
    )
    if not session_row:
        raise BusinessRuleError("No active academic session configured.")
    return session_row


def get_selection_settings(session_id):
    return fetch_one(
        """
        SELECT id, session_id, opens_at, closes_at, is_selection_open, mdm_future_policy_note, updated_at
        FROM selection_settings
        WHERE session_id = %s
        """,
        (session_id,),
    )


def get_all_departments(active_only=True):
    where = "WHERE d.is_active = 1" if active_only else ""
    return fetch_all(
        f"""
        SELECT d.id, d.code, d.short_label, d.name, d.is_active, d.created_at
        FROM departments d
        {where}
        ORDER BY d.id ASC
        """
    )


def get_electives_with_seat_stats(
    session_id,
    student_department_id=None,
    student_mdm="None",
    include_inactive=False,
):
    active_filter = "" if include_inactive else "AND e.is_active = 1"
    if student_department_id is not None:
        rows = fetch_all(
            f"""
            SELECT
                e.id,
                e.course_code,
                e.title,
                e.intake,
                e.is_active,
                e.department_id,
                e.mdm_restricted_track,
                e.mdm_future_restriction,
                e.mdm_enforcement_enabled,
                d.code AS dept_code,
                d.short_label AS dept_short_label,
                d.name AS dept_name,
                COUNT(s.id) AS filled_seats,
                CASE WHEN e.intake - COUNT(s.id) > 0 THEN e.intake - COUNT(s.id) ELSE 0 END AS remaining_seats,
                COALESCE(el.is_valid, 0) AS is_eligible,
                COALESCE(el.note, 'Eligibility rule not configured') AS eligibility_note
            FROM electives e
            JOIN departments d ON d.id = e.department_id
            LEFT JOIN selections s ON s.elective_id = e.id AND s.session_id = e.session_id
            LEFT JOIN eligibility el ON el.elective_id = e.id AND el.department_id = %s
            WHERE e.session_id = %s {active_filter}
            GROUP BY e.id, e.course_code, e.title, e.intake, e.is_active, e.department_id,
                     e.mdm_restricted_track, e.mdm_future_restriction, e.mdm_enforcement_enabled,
                     d.code, d.short_label, d.name, el.is_valid, el.note
            ORDER BY e.id ASC
            """,
            (student_department_id, session_id),
        )
        for row in rows:
            branch_ok = bool(row["is_eligible"])
            mdm_blocked = is_elective_blocked_by_mdm(row, student_mdm)
            row["is_branch_eligible"] = 1 if branch_ok else 0
            row["is_mdm_blocked"] = 1 if mdm_blocked else 0
            row["is_eligible"] = 1 if (branch_ok and not mdm_blocked) else 0
            if not branch_ok and mdm_blocked:
                row["ineligible_reason"] = f"Invalid for your branch & {student_mdm} MDM"
            elif not branch_ok:
                row["ineligible_reason"] = "Invalid for your branch"
            elif mdm_blocked:
                row["ineligible_reason"] = f"Invalid for {student_mdm} MDM"
            else:
                row["ineligible_reason"] = "Eligible"
        return rows

    return fetch_all(
        f"""
        SELECT
            e.id,
            e.course_code,
            e.title,
            e.intake,
            e.is_active,
            e.department_id,
            e.mdm_restricted_track,
            e.mdm_future_restriction,
            e.mdm_enforcement_enabled,
            d.code AS dept_code,
            d.short_label AS dept_short_label,
            d.name AS dept_name,
            COUNT(s.id) AS filled_seats,
            CASE WHEN e.intake - COUNT(s.id) > 0 THEN e.intake - COUNT(s.id) ELSE 0 END AS remaining_seats
        FROM electives e
        JOIN departments d ON d.id = e.department_id
        LEFT JOIN selections s ON s.elective_id = e.id AND s.session_id = e.session_id
        WHERE e.session_id = %s {active_filter}
        GROUP BY e.id, e.course_code, e.title, e.intake, e.is_active, e.department_id,
                 e.mdm_restricted_track, e.mdm_future_restriction, e.mdm_enforcement_enabled,
                 d.code, d.short_label, d.name
        ORDER BY e.id ASC
        """,
        (session_id,),
    )


def get_student_selection(session_id, student_id):
    return fetch_one(
        """
        SELECT
            s.id AS selection_id,
            s.session_id,
            s.selected_at,
            s.updated_at,
            e.id AS elective_id,
            e.course_code,
            e.title AS elective_title,
            e.intake,
            d.code AS offering_dept_code,
            d.name AS offering_dept_name,
            updater.full_name AS updated_by_name
        FROM selections s
        JOIN electives e ON e.id = s.elective_id
        JOIN departments d ON d.id = e.department_id
        LEFT JOIN users updater ON updater.id = s.updated_by
        WHERE s.session_id = %s AND s.student_id = %s
        """,
        (session_id, student_id),
    )


def submit_student_selection(student_id, elective_id):
    """
    Atomically validate eligibility, selection window, single-selection constraint,
    and seat capacity using per-student and per-elective row locks without
    serializing unrelated electives behind a global settings lock.
    """
    session_row = get_current_session()
    session_id = session_row["id"]

    for attempt in range(3):
        try:
            with transaction() as conn:
                cursor = conn.cursor(dictionary=True)
                try:
                    # 1. Verify selection settings window (read-only; no global row lock)
                    cursor.execute(
                        """
                        SELECT id, opens_at, closes_at, is_selection_open
                        FROM selection_settings
                        WHERE session_id = %s
                        """,
                        (session_id,),
                    )
                    settings = cursor.fetchone()
                    is_open, window_msg = evaluate_selection_window(settings)
                    if not is_open:
                        raise BusinessRuleError(window_msg)

                    # 2. Lock student user row to prevent duplicate concurrent submissions
                    cursor.execute(
                        """
                        SELECT id, role, department_id, mdm, is_active
                        FROM users
                        WHERE id = %s
                        FOR UPDATE
                        """,
                        (student_id,),
                    )
                    student = cursor.fetchone()
                    if not student or student["role"] != "student" or not student["is_active"]:
                        raise BusinessRuleError("Student account is not eligible to submit selections.")
                    if not student["department_id"]:
                        raise BusinessRuleError("Your profile has no engineering branch assigned.")

                    # 3. Ensure student has not already selected an elective
                    cursor.execute(
                        """
                        SELECT id
                        FROM selections
                        WHERE session_id = %s AND student_id = %s
                        """,
                        (session_id, student_id),
                    )
                    if cursor.fetchone():
                        raise BusinessRuleError(
                            "You have already confirmed your Open Elective. Self-modification is not permitted."
                        )

                    # 4. Lock target elective row so last-seat bookings serialize per elective
                    cursor.execute(
                        """
                        SELECT id, title, intake, is_active, mdm_restricted_track, mdm_enforcement_enabled
                        FROM electives
                        WHERE id = %s AND session_id = %s
                        FOR UPDATE
                        """,
                        (elective_id, session_id),
                    )
                    elective = cursor.fetchone()
                    if not elective or not elective["is_active"]:
                        raise BusinessRuleError("Selected elective is unavailable or deactivated.")

                    # 5. Server-side branch + MDM eligibility verification
                    cursor.execute(
                        """
                        SELECT is_valid
                        FROM eligibility
                        WHERE elective_id = %s AND department_id = %s
                        """,
                        (elective_id, student["department_id"]),
                    )
                    elig = cursor.fetchone()
                    if not elig or not elig["is_valid"]:
                        raise BusinessRuleError(
                            f"'{elective['title']}' is not valid for your engineering branch."
                        )
                    if is_elective_blocked_by_mdm(elective, student.get("mdm")):
                        raise BusinessRuleError(
                            f"'{elective['title']}' is not valid for students with {student['mdm']} MDM."
                        )

                    # 6. Check live seat availability (already serialized by elective FOR UPDATE lock)
                    cursor.execute(
                        """
                        SELECT COUNT(*) AS filled_count
                        FROM selections
                        WHERE session_id = %s AND elective_id = %s
                        """,
                        (session_id, elective_id),
                    )
                    filled_count = cursor.fetchone()["filled_count"]
                    if filled_count >= elective["intake"]:
                        raise BusinessRuleError(
                            f"'{elective['title']}' is full ({elective['intake']}/{elective['intake']} seats filled). Please select another eligible elective."
                        )

                    # 7. Insert selection & audit log
                    cursor.execute(
                        """
                        INSERT INTO selections (session_id, student_id, elective_id, updated_by)
                        VALUES (%s, %s, %s, %s)
                        """,
                        (session_id, student_id, elective_id, student_id),
                    )
                    cursor.execute(
                        """
                        INSERT INTO selection_audit_logs
                            (session_id, student_id, old_elective_id, new_elective_id, changed_by, action_type, reason)
                        VALUES (%s, %s, NULL, %s, %s, 'CREATE', %s)
                        """,
                        (session_id, student_id, elective_id, student_id, "Student initial confirmed selection"),
                    )
                    return elective["title"]
                finally:
                    cursor.close()
        except DBIntegrityError:
            raise BusinessRuleError(
                "You have already confirmed your Open Elective. Self-modification is not permitted."
            )
        except DBOperationalError as err:
            err_text = str(err).lower()
            is_retryable = getattr(err, "errno", None) in (1205, 1213) or "locked" in err_text or "busy" in err_text
            if is_retryable and attempt < 2:
                time.sleep(0.08 * (attempt + 1))
                continue
            raise BusinessRuleError("The system is experiencing high traffic. Please click confirm once more.")


def admin_correct_student_selection(admin_id, student_id, new_elective_id, reason, allow_ineligible=False):
    """
    Allow an authorized administrator to assign, reassign, or revoke a student's
    selection atomically with seat locking and mandatory audit trail logging.
    """
    clean_reason = (reason or "").strip()
    if len(clean_reason) < 5:
        raise BusinessRuleError("Please provide an audit reason of at least 5 characters.")

    session_row = get_current_session()
    session_id = session_row["id"]

    with transaction() as conn:
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute(
                "SELECT id, full_name, role, department_id, mdm FROM users WHERE id = %s FOR UPDATE",
                (student_id,),
            )
            student = cursor.fetchone()
            if not student or student["role"] != "student":
                raise BusinessRuleError("Target student account was not found.")

            cursor.execute(
                """
                SELECT id, elective_id
                FROM selections
                WHERE session_id = %s AND student_id = %s
                FOR UPDATE
                """,
                (session_id, student_id),
            )
            existing = cursor.fetchone()
            old_elective_id = existing["elective_id"] if existing else None

            # Revoke existing selection
            if not new_elective_id:
                if not existing:
                    raise BusinessRuleError("This student does not have an active selection to revoke.")
                cursor.execute("DELETE FROM selections WHERE id = %s", (existing["id"],))
                cursor.execute(
                    """
                    INSERT INTO selection_audit_logs
                        (session_id, student_id, old_elective_id, new_elective_id, changed_by, action_type, reason)
                    VALUES (%s, %s, %s, NULL, %s, 'ADMIN_REVOKE', %s)
                    """,
                    (session_id, student_id, old_elective_id, admin_id, clean_reason),
                )
                return f"Revoked selection for {student['full_name']}."

            new_elective_id = int(new_elective_id)
            if old_elective_id == new_elective_id:
                raise BusinessRuleError("Student is already assigned to the selected elective.")

            # Lock target elective
            cursor.execute(
                """
                SELECT id, title, intake, is_active, mdm_restricted_track, mdm_enforcement_enabled
                FROM electives
                WHERE id = %s AND session_id = %s
                FOR UPDATE
                """,
                (new_elective_id, session_id),
            )
            elective = cursor.fetchone()
            if not elective or not elective["is_active"]:
                raise BusinessRuleError("Target elective does not exist or is deactivated.")

            if not allow_ineligible:
                cursor.execute(
                    "SELECT is_valid FROM eligibility WHERE elective_id = %s AND department_id = %s",
                    (new_elective_id, student["department_id"]),
                )
                elig = cursor.fetchone()
                if not elig or not elig["is_valid"]:
                    raise BusinessRuleError(
                        f"'{elective['title']}' is marked invalid for the student's branch. Check 'Override branch/MDM rule' if an exception is approved."
                    )
                if is_elective_blocked_by_mdm(elective, student.get("mdm")):
                    raise BusinessRuleError(
                        f"'{elective['title']}' is marked invalid for the student's {student['mdm']} MDM. Check 'Override branch/MDM rule' if an exception is approved."
                    )

            cursor.execute(
                """
                SELECT COUNT(*) AS filled_count
                FROM selections
                WHERE session_id = %s AND elective_id = %s
                FOR UPDATE
                """,
                (session_id, new_elective_id),
            )
            filled_count = cursor.fetchone()["filled_count"]
            if filled_count >= elective["intake"]:
                raise BusinessRuleError(
                    f"Cannot assign '{elective['title']}': intake capacity ({elective['intake']}) is full."
                )

            if existing:
                cursor.execute(
                    """
                    UPDATE selections
                    SET elective_id = %s, updated_by = %s
                    WHERE id = %s
                    """,
                    (new_elective_id, admin_id, existing["id"]),
                )
                action_type = "ADMIN_UPDATE"
            else:
                cursor.execute(
                    """
                    INSERT INTO selections (session_id, student_id, elective_id, updated_by)
                    VALUES (%s, %s, %s, %s)
                    """,
                    (session_id, student_id, new_elective_id, admin_id),
                )
                action_type = "CREATE"

            cursor.execute(
                """
                INSERT INTO selection_audit_logs
                    (session_id, student_id, old_elective_id, new_elective_id, changed_by, action_type, reason)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (session_id, student_id, old_elective_id, new_elective_id, admin_id, action_type, clean_reason),
            )
            return f"Updated selection for {student['full_name']} to {elective['title']}."
        finally:
            cursor.close()


def get_selection_records(session_id, search="", department_id=None, elective_id=None):
    conditions = ["s.session_id = %s"]
    params = [session_id]

    if department_id:
        conditions.append("u.department_id = %s")
        params.append(int(department_id))
    if elective_id:
        conditions.append("s.elective_id = %s")
        params.append(int(elective_id))
    if search:
        like = f"%{search.strip()}%"
        conditions.append("(u.full_name LIKE %s OR u.roll_number LIKE %s OR u.email LIKE %s)")
        params.extend([like, like, like])

    where_clause = " AND ".join(conditions)
    return fetch_all(
        f"""
        SELECT
            s.id AS selection_id,
            s.selected_at,
            s.updated_at,
            u.id AS student_id,
            u.full_name AS student_name,
            u.roll_number,
            u.email,
            u.mdm AS student_mdm,
            sd.id AS student_dept_id,
            sd.code AS student_dept_code,
            sd.name AS student_dept_name,
            e.id AS elective_id,
            e.course_code,
            e.title AS elective_title,
            ed.code AS offering_dept_code,
            ed.name AS offering_dept_name
        FROM selections s
        JOIN users u ON u.id = s.student_id
        JOIN departments sd ON sd.id = u.department_id
        JOIN electives e ON e.id = s.elective_id
        JOIN departments ed ON ed.id = e.department_id
        WHERE {where_clause}
        ORDER BY s.updated_at DESC, u.roll_number ASC
        """,
        tuple(params),
    )
