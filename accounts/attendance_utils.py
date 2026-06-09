"""Helpers for per-employee attendance rules (GPS, IP, selfie)."""

import base64
import uuid
from datetime import datetime, time

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage


def get_client_ip(request):
    xff = request.META.get("HTTP_X_FORWARDED_FOR")
    if xff:
        return xff.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR", "") or ""


def gps_is_on(emp):
    return (getattr(emp, "gps_tracking", None) or "OFF").upper() == "ON"


def self_is_on(emp):
    return (getattr(emp, "self_attendance", None) or "OFF").upper() == "ON"


def multi_login_is_on(emp):
    """Allow multiple check-in / check-out sessions per day; pay on total hours."""
    return (getattr(emp, "multi_login", None) or "OFF").upper() == "ON"


def _time_to_minutes(value):
    if value is None:
        return 0
    if isinstance(value, datetime):
        value = value.time()
    if isinstance(value, time):
        return value.hour * 60 + value.minute
    return 0


def shift_duration_minutes(start, end):
    """Minutes between two clock times; supports overnight shifts (e.g. 15:00 to 00:00)."""
    start_m = _time_to_minutes(start)
    end_m = _time_to_minutes(end)
    if end_m <= start_m:
        end_m += 24 * 60
    return max(0, end_m - start_m)


def scheduled_shift_minutes(sched_in, sched_out):
    """Daily scheduled minutes; midnight checkout means end of shift."""
    return shift_duration_minutes(sched_in or time(9, 0), sched_out or time(19, 0))


def _session_worked_minutes(row, att_date=None, today=None):
    if row.worked_hours is not None:
        return int(float(row.worked_hours) * 60)
    if row.check_in and row.check_out:
        return shift_duration_minutes(row.check_in, row.check_out)
    if row.check_in and att_date and today and att_date == today:
        return shift_duration_minutes(row.check_in, datetime.now().time())
    return 0


def _minutes_on_shift(value, sched_in):
    """Normalize clock time onto overnight shift timeline."""
    minutes = _time_to_minutes(value)
    if sched_in and _time_to_minutes(sched_in) >= 12 * 60 and minutes < _time_to_minutes(sched_in):
        minutes += 24 * 60
    return minutes


def aggregate_day_attendance(
    sessions, sched_in=None, sched_out=None, sched_mins=None, att_date=None, today=None
):
    """Merge multiple same-day attendance rows into one day summary."""
    if not sessions:
        return None

    sched_in = sched_in or time(9, 0)
    sched_out = sched_out or time(19, 0)
    if sched_mins is None:
        sched_mins = scheduled_shift_minutes(sched_in, sched_out)

    sessions = sorted(sessions, key=lambda row: row.check_in or time.min)
    primary = sessions[0]

    total_worked_mins = 0
    for row in sessions:
        total_worked_mins += _session_worked_minutes(row, att_date=att_date, today=today)

    first_in = sessions[0].check_in
    last_out = None
    open_session = False
    for row in reversed(sessions):
        if row.check_out:
            last_out = row.check_out
            break
    if last_out is None and sessions and sessions[-1].check_in:
        open_session = True

    late_mins = 0
    if first_in:
        late_mins = _minutes_on_shift(first_in, sched_in) - _minutes_on_shift(sched_in, sched_in)
        if late_mins < 0:
            late_mins = 0

    early_mins = 0
    if last_out:
        sched_end = _minutes_on_shift(sched_out, sched_in)
        if sched_end <= _minutes_on_shift(sched_in, sched_in):
            sched_end += 24 * 60
        early_mins = sched_end - _minutes_on_shift(last_out, sched_in)
        if early_mins < 0:
            early_mins = 0

    overtime_mins = max(0, total_worked_mins - sched_mins)

    return {
        "primary": primary,
        "sessions": sessions,
        "check_in": first_in,
        "check_out": last_out,
        "open_session": open_session,
        "worked_mins": total_worked_mins,
        "late_mins": late_mins,
        "early_mins": early_mins,
        "overtime_mins": overtime_mins,
        "session_count": len(sessions),
    }


def group_attendance_by_date(queryset):
    """Return {date: [attendance rows]} preserving check-in order."""
    grouped = {}
    for row in queryset.order_by("att_date", "check_in", "id"):
        grouped.setdefault(row.att_date, []).append(row)
    return grouped


def validate_employee_attendance(emp, request, photo="", skip_selfie=False):
    """Return list of error messages (empty if OK)."""
    errors = []
    if emp is None:
        return errors

    if not skip_selfie and self_is_on(emp) and not (photo or "").strip():
        errors.append("Self attendance mode requires a selfie photo at check-in.")

    allowed_ip = (getattr(emp, "allowed_ip", None) or "").strip()
    if allowed_ip:
        client_ip = get_client_ip(request)
        if client_ip != allowed_ip:
            errors.append(
                f"Check-in is only allowed from office IP {allowed_ip}. "
                f"Your current IP is {client_ip or 'unknown'}."
            )

    return errors


def save_attendance_photo(photo_data):
    """Save base64 camera capture; return stored path or empty string."""
    if not photo_data or not str(photo_data).startswith("data:image/"):
        return (photo_data or "").strip()[:255]
    try:
        header, imgstr = photo_data.split(";base64,", 1)
        ext = header.split("/")[1].split(";")[0]
        fname = f"attendance_photos/{uuid.uuid4().hex}.{ext}"
        path = default_storage.save(fname, ContentFile(base64.b64decode(imgstr)))
        return path[:255]
    except Exception:
        return ""
