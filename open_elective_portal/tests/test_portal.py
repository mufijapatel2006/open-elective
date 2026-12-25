from datetime import datetime, timedelta
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from config import TestingConfig
from app import create_app
from services.elective_service import VALID_MDM_VALUES, is_elective_blocked_by_mdm
from utils.exporters import build_csv_response, build_xlsx_response
from utils.validators import (
    evaluate_selection_window,
    is_valid_email,
    is_valid_roll_number,
    parse_positive_int,
)


def test_validators():
    assert is_valid_email("student@college.edu")
    assert not is_valid_email("invalid-email")
    assert is_valid_roll_number("2026CSE042")
    assert not is_valid_roll_number("A")
    assert parse_positive_int("75", "Intake") == 75

    now = datetime(2026, 8, 1, 12, 0, 0)
    open_settings = {
        "is_selection_open": 1,
        "opens_at": now - timedelta(days=1),
        "closes_at": now + timedelta(days=5),
    }
    ok, _ = evaluate_selection_window(open_settings, now=now)
    assert ok is True

    expired_settings = {
        "is_selection_open": 1,
        "opens_at": now - timedelta(days=10),
        "closes_at": now - timedelta(days=1),
    }
    ok, msg = evaluate_selection_window(expired_settings, now=now)
    assert ok is False
    assert "closed" in msg.lower()


def test_exporters_csv_and_xlsx():
    headers = ["Roll No", "Name", "Elective"]
    rows = [["2026CSE001", "Aarav", "Prompt Engineering"], ["2026AIDS002", "=CMD()", "Information Security"]]

    csv_resp = build_csv_response(headers, rows, "test.csv")
    assert csv_resp.status_code == 200
    body = csv_resp.get_data(as_text=True)
    assert "Prompt Engineering" in body
    assert "'=CMD()" in body  # Formula injection neutralized

    xlsx_resp = build_xlsx_response("Selections", headers, rows, "test.xlsx")
    assert xlsx_resp.status_code == 200
    assert xlsx_resp.data[:2] == b"PK"  # Valid ZIP/XLSX container header


def test_app_routes_require_authentication(monkeypatch):
    import app as app_module

    monkeypatch.setattr(app_module, "load_logged_in_user", lambda: None)
    test_app = create_app(TestingConfig)
    client = test_app.test_client()

    login_resp = client.get("/login")
    assert login_resp.status_code == 200
    assert b"Open Elective Selection Portal" in login_resp.data

    for protected in ("/student/dashboard", "/admin/dashboard", "/faculty/dashboard"):
        resp = client.get(protected, follow_redirects=False)
        assert resp.status_code == 302
        assert "/login" in resp.headers["Location"]


def test_mdm_eligibility_rules():
    assert VALID_MDM_VALUES == {"Artificial Intelligence", "Cyber Security", "None"}

    prompt_eng = {"mdm_restricted_track": "Artificial Intelligence", "mdm_enforcement_enabled": 1}
    info_sec = {"mdm_restricted_track": "Cyber Security", "mdm_enforcement_enabled": 1}
    disaster_mgmt = {"mdm_restricted_track": None, "mdm_enforcement_enabled": 1}

    assert is_elective_blocked_by_mdm(prompt_eng, "Artificial Intelligence") is True
    assert is_elective_blocked_by_mdm(prompt_eng, "Cyber Security") is False
    assert is_elective_blocked_by_mdm(prompt_eng, "None") is False

    assert is_elective_blocked_by_mdm(info_sec, "Cyber Security") is True
    assert is_elective_blocked_by_mdm(info_sec, "Artificial Intelligence") is False
    assert is_elective_blocked_by_mdm(info_sec, "None") is False

    assert is_elective_blocked_by_mdm(disaster_mgmt, "Artificial Intelligence") is False
    assert is_elective_blocked_by_mdm(disaster_mgmt, "Cyber Security") is False


def test_sqlite_end_to_end_selection_and_mdm(tmp_path):
    from werkzeug.security import generate_password_hash
    from db import execute_query, fetch_one
    from seed import _seed_sqlite
    from services.elective_service import BusinessRuleError, submit_student_selection

    db_file = tmp_path / "test_oe.db"

    class LocalSqliteTestConfig(TestingConfig):
        DB_ENGINE = "sqlite"
        SQLITE_PATH = str(db_file)

    _seed_sqlite(LocalSqliteTestConfig, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
    test_app = create_app(LocalSqliteTestConfig)

    with test_app.app_context():
        chem = fetch_one("SELECT id FROM departments WHERE code = 'Chem'")
        prompt = fetch_one("SELECT id FROM electives WHERE title = 'Prompt Engineering'")
        ipr = fetch_one("SELECT id FROM electives WHERE title = 'Intellectual Property Rights'")

        res = execute_query(
            """
            INSERT INTO users (full_name, email, roll_number, password_hash, role, department_id, mdm, is_active)
            VALUES (%s, %s, %s, %s, 'student', %s, %s, 1)
            """,
            ("Test Chem AI", "chem.ai@student.edu", "2026CHEM999", generate_password_hash("Pass@1234"), chem["id"], "Artificial Intelligence"),
        )
        student_id = res["lastrowid"]

        # Chem student with AI MDM must be blocked from Prompt Engineering
        try:
            submit_student_selection(student_id, prompt["id"])
            assert False, "Expected BusinessRuleError for AI MDM on Prompt Engineering"
        except BusinessRuleError as exc:
            assert "Artificial Intelligence MDM" in str(exc)

        # Chem student with AI MDM CAN select Intellectual Property Rights
        chosen = submit_student_selection(student_id, ipr["id"])
        assert chosen == "Intellectual Property Rights"

        # Cannot select a second elective
        try:
            submit_student_selection(student_id, ipr["id"])
            assert False, "Expected BusinessRuleError on duplicate selection"
        except BusinessRuleError:
            pass
