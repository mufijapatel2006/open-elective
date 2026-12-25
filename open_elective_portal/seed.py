"""
Initialize the configured database (SQLite or MySQL) and create starter
Admin, Faculty, and Student accounts using secure password hashing.
"""

import os
import sqlite3
import mysql.connector
from werkzeug.security import generate_password_hash
from config import get_config


def split_sql_statements(sql_text):
    """Split a SQL script on semicolons outside single-quoted literals and comments."""
    statements = []
    current = []
    in_single_quote = False
    i = 0
    length = len(sql_text)

    while i < length:
        ch = sql_text[i]
        if ch == "-" and not in_single_quote and i + 1 < length and sql_text[i + 1] == "-":
            while i < length and sql_text[i] != "\n":
                i += 1
            continue
        if ch == "'" and (i == 0 or sql_text[i - 1] != "\\"):
            in_single_quote = not in_single_quote
        if ch == ";" and not in_single_quote:
            stmt = "".join(current).strip()
            if stmt:
                statements.append(stmt)
            current = []
        else:
            current.append(ch)
        i += 1

    tail = "".join(current).strip()
    if tail:
        statements.append(tail)
    return statements


def _starter_users(dept_map):
    return [
        ("Portal Administrator", "admin@college.edu", None, "Admin@1234", "admin", None),
        ("Dr. Priya Kulkarni", "faculty.cse@college.edu", None, "Faculty@1234", "faculty", dept_map.get("CSE")),
        ("Prof. Rajesh Sharma", "faculty.aids@college.edu", None, "Faculty@1234", "faculty", dept_map.get("AIDS")),
        ("Aarav Deshmukh", "aarav.cse@student.edu", "2026CSE001", "Student@1234", "student", dept_map.get("CSE")),
        ("Sneha Patil", "sneha.aids@student.edu", "2026AIDS002", "Student@1234", "student", dept_map.get("AIDS")),
        ("Kabir Verma", "kabir.chem@student.edu", "2026CHEM003", "Student@1234", "student", dept_map.get("Chem")),
    ]


def _seed_sqlite(cfg, base_dir):
    schema_path = os.path.join(base_dir, "schema_sqlite.sql")
    db_path = cfg.SQLITE_PATH
    parent = os.path.dirname(os.path.abspath(db_path))
    if parent:
        os.makedirs(parent, exist_ok=True)

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")

    with open(schema_path, "r", encoding="utf-8") as fh:
        conn.executescript(fh.read())

    cur = conn.cursor()
    cur.execute("SELECT id, code FROM departments")
    dept_map = {row["code"]: row["id"] for row in cur.fetchall()}

    cur.execute("SELECT id, course_code FROM electives")
    elective_map = {row["course_code"]: row["id"] for row in cur.fetchall()}

    for full_name, email, roll_no, raw_pw, role, dept_id in _starter_users(dept_map):
        cur.execute(
            """
            INSERT INTO users (full_name, email, roll_number, password_hash, role, department_id, mdm, is_active)
            VALUES (?, ?, ?, ?, ?, ?, 'None', 1)
            ON CONFLICT(email) DO UPDATE SET
                full_name = excluded.full_name,
                role = excluded.role,
                department_id = excluded.department_id
            """,
            (full_name, email, roll_no, generate_password_hash(raw_pw), role, dept_id),
        )

    faculty_specs = [
        ("faculty.cse@college.edu", "FAC-CSE-01", dept_map.get("CSE"), "Associate Professor", elective_map.get("OE1-CSE")),
        ("faculty.aids@college.edu", "FAC-AIDS-01", dept_map.get("AIDS"), "Assistant Professor", elective_map.get("OE1-AIDS")),
    ]
    for email, emp_code, dept_id, designation, elective_id in faculty_specs:
        cur.execute("SELECT id FROM users WHERE email = ?", (email,))
        u = cur.fetchone()
        if u and dept_id:
            cur.execute(
                """
                INSERT INTO faculty_profiles (user_id, employee_code, department_id, designation, assigned_elective_id)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    designation = excluded.designation,
                    assigned_elective_id = excluded.assigned_elective_id
                """,
                (u["id"], emp_code, dept_id, designation, elective_id),
            )

    conn.commit()
    cur.close()
    conn.close()
    print(f"SQLite database seeded successfully at {db_path}.")


def _seed_mysql(cfg, base_dir):
    schema_path = os.path.join(base_dir, "schema.sql")

    try:
        conn = mysql.connector.connect(
            host=cfg.MYSQL_HOST,
            port=cfg.MYSQL_PORT,
            user=cfg.MYSQL_USER,
            password=cfg.MYSQL_PASSWORD,
            database=cfg.MYSQL_DATABASE,
            charset="utf8mb4",
            use_unicode=True,
        )
        cursor = conn.cursor(dictionary=True)
    except mysql.connector.Error as err:
        if getattr(err, "errno", None) != 1049:
            raise
        conn = mysql.connector.connect(
            host=cfg.MYSQL_HOST,
            port=cfg.MYSQL_PORT,
            user=cfg.MYSQL_USER,
            password=cfg.MYSQL_PASSWORD,
            charset="utf8mb4",
            use_unicode=True,
        )
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            f"CREATE DATABASE IF NOT EXISTS `{cfg.MYSQL_DATABASE}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
        )
        cursor.execute(f"USE `{cfg.MYSQL_DATABASE}`")

    with open(schema_path, "r", encoding="utf-8") as fh:
        sql_script = fh.read()

    migrated = False
    for stmt in split_sql_statements(sql_script):
        upper_stmt = stmt.upper()
        if upper_stmt.startswith("CREATE DATABASE ") or upper_stmt.startswith("USE "):
            continue
        if not migrated and upper_stmt.startswith("INSERT "):
            cursor.execute(
                """
                SELECT COUNT(*) AS cnt
                FROM INFORMATION_SCHEMA.COLUMNS
                WHERE TABLE_SCHEMA = %s AND TABLE_NAME = 'users' AND COLUMN_NAME = 'mdm'
                """,
                (cfg.MYSQL_DATABASE,),
            )
            if cursor.fetchone()["cnt"] == 0:
                cursor.execute(
                    "ALTER TABLE users ADD COLUMN mdm VARCHAR(60) NOT NULL DEFAULT 'None' AFTER department_id"
                )
            cursor.execute(
                """
                SELECT COUNT(*) AS cnt
                FROM INFORMATION_SCHEMA.COLUMNS
                WHERE TABLE_SCHEMA = %s AND TABLE_NAME = 'electives' AND COLUMN_NAME = 'mdm_restricted_track'
                """,
                (cfg.MYSQL_DATABASE,),
            )
            if cursor.fetchone()["cnt"] == 0:
                cursor.execute(
                    "ALTER TABLE electives ADD COLUMN mdm_restricted_track VARCHAR(60) NULL AFTER is_active"
                )
            migrated = True
        cursor.execute(stmt)
    conn.commit()

    cursor.execute("SELECT id, code FROM departments")
    dept_map = {row["code"]: row["id"] for row in cursor.fetchall()}

    cursor.execute("SELECT id, course_code FROM electives")
    elective_map = {row["course_code"]: row["id"] for row in cursor.fetchall()}

    for full_name, email, roll_no, raw_pw, role, dept_id in _starter_users(dept_map):
        cursor.execute(
            """
            INSERT INTO users (full_name, email, roll_number, password_hash, role, department_id, is_active)
            VALUES (%s, %s, %s, %s, %s, %s, 1)
            ON DUPLICATE KEY UPDATE
                full_name = VALUES(full_name),
                role = VALUES(role),
                department_id = VALUES(department_id)
            """,
            (full_name, email, roll_no, generate_password_hash(raw_pw), role, dept_id),
        )

    faculty_specs = [
        ("faculty.cse@college.edu", "FAC-CSE-01", dept_map.get("CSE"), "Associate Professor", elective_map.get("OE1-CSE")),
        ("faculty.aids@college.edu", "FAC-AIDS-01", dept_map.get("AIDS"), "Assistant Professor", elective_map.get("OE1-AIDS")),
    ]
    for email, emp_code, dept_id, designation, elective_id in faculty_specs:
        cursor.execute("SELECT id FROM users WHERE email = %s", (email,))
        u = cursor.fetchone()
        if u and dept_id:
            cursor.execute(
                """
                INSERT INTO faculty_profiles (user_id, employee_code, department_id, designation, assigned_elective_id)
                VALUES (%s, %s, %s, %s, %s)
                ON DUPLICATE KEY UPDATE
                    designation = VALUES(designation),
                    assigned_elective_id = VALUES(assigned_elective_id)
                """,
                (u["id"], emp_code, dept_id, designation, elective_id),
            )

    conn.commit()
    cursor.close()
    conn.close()
    print("MySQL database schema and starter users seeded successfully.")


def run_seed():
    cfg = get_config()
    base_dir = os.path.dirname(os.path.abspath(__file__))
    if (cfg.DB_ENGINE or "mysql").lower() == "sqlite":
        _seed_sqlite(cfg, base_dir)
    else:
        _seed_mysql(cfg, base_dir)


if __name__ == "__main__":
    run_seed()
