import re
from datetime import datetime

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
ROLL_RE = re.compile(r"^[A-Za-z0-9\-_/]{3,40}$")
CODE_RE = re.compile(r"^[A-Za-z0-9&\-_]{2,30}$")


def is_valid_email(value):
    return bool(value and EMAIL_RE.match(value.strip()))


def is_valid_roll_number(value):
    return bool(value and ROLL_RE.match(value.strip()))


def is_valid_code(value):
    return bool(value and CODE_RE.match(value.strip()))


def parse_positive_int(raw_value, field_name="Value"):
    try:
        parsed = int(raw_value)
    except (TypeError, ValueError):
        raise ValueError(f"{field_name} must be a valid whole number.")
    if parsed <= 0:
        raise ValueError(f"{field_name} must be greater than zero.")
    return parsed


def parse_datetime_local(raw_value, field_name="Date/Time"):
    if not raw_value:
        raise ValueError(f"{field_name} is required.")
    for fmt in ("%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            return datetime.strptime(raw_value.strip(), fmt)
        except ValueError:
            continue
    raise ValueError(f"{field_name} has an invalid date/time format.")


def evaluate_selection_window(settings, now=None):
    """Return (is_open_bool, human_status_message) for the selection window."""
    if not settings:
        return False, "Selection settings have not been configured by the administrator."

    if not settings["is_selection_open"]:
        return False, "Elective selection is currently paused by the administrator."

    current_time = now or datetime.now()
    opens_at = settings["opens_at"]
    closes_at = settings["closes_at"]

    if current_time < opens_at:
        return False, f"Selection window opens on {opens_at.strftime('%d %b %Y, %I:%M %p')}."
    if current_time > closes_at:
        return False, f"Selection deadline closed on {closes_at.strftime('%d %b %Y, %I:%M %p')}."
    return True, f"Selection open until {closes_at.strftime('%d %b %Y, %I:%M %p')}."
