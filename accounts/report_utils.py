"""Monthly attendance detail report (SalaryBox-style)."""

import calendar as cal_module
from datetime import date, datetime, time, timedelta

from django.db.models import Q

from .attendance_utils import (
    aggregate_day_attendance,
    group_attendance_by_date,
    scheduled_shift_minutes,
)
from .models import AttendanceMaster, HolidayMaster


MONTH_NAMES = [
    "",
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]

DAY_ABBR = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def _time_to_minutes(value):
    if value is None:
        return 0
    if isinstance(value, datetime):
        value = value.time()
    if isinstance(value, time):
        return value.hour * 60 + value.minute
    return 0


def _minutes_to_display(mins):
    if not mins or mins <= 0:
        return "-"
    mins = int(mins)
    hours, minutes = divmod(mins, 60)
    return f"{hours:02d}:{minutes:02d}"


def _minutes_to_total_display(mins):
    if not mins or mins <= 0:
        return "00h 00m"
    mins = int(mins)
    hours, minutes = divmod(mins, 60)
    return f"{hours:02d}h {minutes:02d}m"


def _format_time(value):
    if value is None:
        return "-"
    if isinstance(value, datetime):
        value = value.time()
    if isinstance(value, time):
        return value.strftime("%I:%M %p").lstrip("0")
    return "-"


def _format_schedule_time(value):
    if value is None:
        return "-"
    if isinstance(value, datetime):
        value = value.time()
    if isinstance(value, time):
        if value.hour == 0 and value.minute == 0:
            return "12:00 AM"
        return value.strftime("%I:%M %p").lstrip("0")
    return "-"


def _scheduled_times(employee):
    sched_in = employee.check_in or time(9, 0)
    sched_out = employee.check_out or time(19, 0)
    sched_mins = scheduled_shift_minutes(sched_in, sched_out)
    return sched_in, sched_out, sched_mins


def _attendance_for_month(employee, month, year):
    filters = {"att_date__month": month, "att_date__year": year}
    try:
        emp_id_int = int(employee.emp_id)
        return AttendanceMaster.objects.filter(
            Q(emp_id=emp_id_int) | Q(full_name=employee.full_name),
            **filters,
        ).order_by("att_date", "check_in", "id")
    except (ValueError, TypeError):
        return AttendanceMaster.objects.filter(
            full_name=employee.full_name, **filters
        ).order_by("att_date", "check_in", "id")


def _holiday_dates(month, year):
    return {
        h.holiday_date
        for h in HolidayMaster.objects.filter(
            holiday_date__month=month, holiday_date__year=year
        )
    }


def _status_code(day_sessions, is_sunday, is_holiday, day_date, today):
    if is_holiday:
        return "PH"
    if is_sunday:
        return "WO"
    if day_sessions:
        statuses = [(s.attendance_status or "").strip() for s in day_sessions]
        if any(s == "Half Day" for s in statuses):
            return "HD"
        if any(s == "On Leave" for s in statuses):
            return "PL"
        if any(s == "Absent" for s in statuses) and not any(
            s.check_in for s in day_sessions
        ):
            return "A"
        if any(s.check_in for s in day_sessions):
            return "P"
        if any(s in ("Present", "Late") for s in statuses):
            return "P"
    if day_date > today:
        return "-"
    return "A"


def build_monthly_attendance_detail(employee, month, year, today=None):
    """Build one employee monthly report dict matching client PDF layout."""
    today = today or date.today()
    month = int(month)
    year = int(year)
    num_days = cal_module.monthrange(year, month)[1]
    sched_in, sched_out, sched_mins = _scheduled_times(employee)
    holidays = _holiday_dates(month, year)

    att_by_date = group_attendance_by_date(_attendance_for_month(employee, month, year))

    days = []
    totals = {
        "worked": 0,
        "late": 0,
        "early": 0,
        "overtime": 0,
        "present": 0,
        "absent": 0,
        "half": 0,
        "week_off": 0,
        "paid_leave": 0,
        "unpaid_leave": 0,
        "public_holiday": 0,
    }

    for day in range(1, num_days + 1):
        day_date = date(year, month, day)
        weekday = day_date.weekday()
        is_sunday = weekday == 6
        is_holiday = day_date in holidays
        day_sessions = att_by_date.get(day_date, [])
        code = _status_code(day_sessions, is_sunday, is_holiday, day_date, today)

        punch_in = "-"
        punch_out = "-"
        worked_mins = 0
        late_mins = 0
        early_mins = 0
        overtime_mins = 0

        if day_sessions:
            agg = aggregate_day_attendance(
                day_sessions,
                sched_in,
                sched_out,
                sched_mins,
                att_date=day_date,
                today=today,
            )
            if agg:
                punch_in = _format_time(agg["check_in"])
                if agg["check_out"]:
                    punch_out = _format_time(agg["check_out"])
                elif agg.get("open_session"):
                    punch_out = "Open"
                else:
                    punch_out = "-"
                worked_mins = agg["worked_mins"]
                late_mins = agg["late_mins"]
                early_mins = agg["early_mins"]
                overtime_mins = agg["overtime_mins"]
                if code in ("A", "-") and agg["check_in"]:
                    code = "P"

        if code == "P":
            totals["present"] += 1
            totals["worked"] += worked_mins
            totals["late"] += late_mins
            totals["early"] += early_mins
            totals["overtime"] += overtime_mins
        elif code == "A":
            totals["absent"] += 1
            if worked_mins > 0:
                totals["worked"] += worked_mins
        elif code == "HD":
            totals["half"] += 1
            totals["worked"] += worked_mins
            totals["late"] += late_mins
            totals["early"] += early_mins
            totals["overtime"] += overtime_mins
        elif code == "WO":
            totals["week_off"] += 1
            if worked_mins > 0:
                totals["overtime"] += overtime_mins
        elif code == "PL":
            totals["paid_leave"] += 1
        elif code == "UPL":
            totals["unpaid_leave"] += 1
        elif code == "PH":
            totals["public_holiday"] += 1

        days.append(
            {
                "day": day,
                "month_abbr": MONTH_NAMES[month][:3],
                "day_abbr": DAY_ABBR[weekday],
                "status": code,
                "punch_in": punch_in,
                "punch_out": punch_out,
                "worked": _minutes_to_display(worked_mins),
                "late": _minutes_to_display(late_mins),
                "early": _minutes_to_display(early_mins),
                "overtime": _minutes_to_display(overtime_mins),
            }
        )

    payable_days = (
        totals["present"]
        + totals["half"] * 0.5
        + totals["week_off"]
        + totals["paid_leave"]
        + totals["public_holiday"]
    )

    phone = employee.contact or "-"
    if phone and phone.isdigit() and not phone.startswith("+"):
        phone = f"+91 {phone}"

    return {
        "employee": employee,
        "month": month,
        "month_name": MONTH_NAMES[month],
        "year": year,
        "days": days,
        "summary": {
            "payable_days": round(payable_days, 1),
            "present": totals["present"],
            "absent": totals["absent"],
            "half_days": totals["half"],
            "double_present": 0,
            "week_off": totals["week_off"],
            "paid_leaves": totals["paid_leave"],
            "unpaid_leaves": totals["unpaid_leave"],
            "public_holiday": totals["public_holiday"],
        },
        "totals": {
            "worked": _minutes_to_total_display(totals["worked"]),
            "late": _minutes_to_total_display(totals["late"]),
            "early": _minutes_to_total_display(totals["early"]),
            "overtime": _minutes_to_total_display(totals["overtime"]),
        },
        "employee_details": {
            "name": employee.full_name or "-",
            "phone": phone,
            "branch": employee.dept or "-",
            "department": employee.dept or "-",
            "emp_id": employee.emp_id or "-",
            "designation": employee.desig or "-",
            "schedule": f"{_format_schedule_time(sched_in)} - {_format_schedule_time(sched_out)}",
            "scheduled_hours": _minutes_to_total_display(sched_mins),
        },
    }
