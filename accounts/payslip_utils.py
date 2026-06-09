"""Helpers for payslip generation, save, and edit."""

import calendar as cal_module
import json
from datetime import date

from .models import AttendanceMaster, EmpItemMaster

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


def amount_to_words_inr(amount):
    """Convert amount to Indian English words (Rupees ... only)."""
    try:
        amount = round(float(amount), 2)
    except (TypeError, ValueError):
        return ""

    if amount < 0:
        return ""
    if amount == 0:
        return "Rupees Zero only"

    ones = [
        "",
        "One",
        "Two",
        "Three",
        "Four",
        "Five",
        "Six",
        "Seven",
        "Eight",
        "Nine",
        "Ten",
        "Eleven",
        "Twelve",
        "Thirteen",
        "Fourteen",
        "Fifteen",
        "Sixteen",
        "Seventeen",
        "Eighteen",
        "Nineteen",
    ]
    tens = [
        "",
        "",
        "Twenty",
        "Thirty",
        "Forty",
        "Fifty",
        "Sixty",
        "Seventy",
        "Eighty",
        "Ninety",
    ]

    def words_under_1000(n):
        if n == 0:
            return ""
        if n < 20:
            return ones[n]
        if n < 100:
            return (tens[n // 10] + (" " + ones[n % 10] if n % 10 else "")).strip()
        return (
            ones[n // 100]
            + " Hundred"
            + (" " + words_under_1000(n % 100) if n % 100 else "")
        ).strip()

    rupees = int(amount)
    paise = int(round((amount - rupees) * 100))

    parts = []
    if rupees >= 10000000:
        parts.append(words_under_1000(rupees // 10000000) + " Crore")
        rupees %= 10000000
    if rupees >= 100000:
        parts.append(words_under_1000(rupees // 100000) + " Lakh")
        rupees %= 100000
    if rupees >= 1000:
        parts.append(words_under_1000(rupees // 1000) + " Thousand")
        rupees %= 1000
    if rupees:
        parts.append(words_under_1000(rupees))

    text = " ".join(p for p in parts if p).strip()
    if paise:
        text += " and " + words_under_1000(paise) + " Paise"
    return "Rupees " + text + " only"


def _is_hourly_salary(employee):
    return (getattr(employee, "salary_type", None) or "").strip().lower() == "hourly"


def _attendance_records(employee, employee_id, month, year):
    try:
        emp_id_int = int(employee_id)
    except (ValueError, TypeError):
        emp_id_int = None

    if emp_id_int is not None:
        return AttendanceMaster.objects.filter(
            emp_id=emp_id_int,
            att_date__month=int(month),
            att_date__year=int(year),
        )
    return AttendanceMaster.objects.filter(
        full_name=employee.full_name,
        att_date__month=int(month),
        att_date__year=int(year),
    )


def _total_worked_hours(employee, employee_id, month, year):
    records = _attendance_records(employee, employee_id, month, year)
    total = 0.0
    for att in records:
        if att.worked_hours is not None:
            total += float(att.worked_hours)
    if total > 0:
        return round(total, 2)
    return float(records.count()) * 9.0


def _attendance_count(employee, employee_id, month, year):
    return (
        _attendance_records(employee, employee_id, month, year)
        .values("att_date")
        .distinct()
        .count()
    )


def _late_attendance_count(employee, employee_id, month, year):
    return (
        _attendance_records(employee, employee_id, month, year)
        .filter(attendance_status__iexact="Late")
        .count()
    )


def _calculate_late_fee(employee, employee_id, month, year, basic_salary, total_days_in_month):
    """Return total late fee for the month (0 if not applicable)."""
    late_count = _late_attendance_count(employee, employee_id, month, year)
    if late_count <= 0:
        return 0.0

    hourly_employee = _is_hourly_salary(employee)
    late_fee_auto = (getattr(employee, "late_fee_auto", None) or "OFF").upper() == "ON"
    configured_fine = float(employee.half_abd_fine or 0)

    if hourly_employee:
        if not late_fee_auto and configured_fine <= 0:
            return 0.0
        rate = configured_fine if configured_fine > 0 else float(employee.salary_amt or 0)
        return round(late_count * rate, 2) if rate > 0 else 0.0

    if configured_fine > 0:
        return round(late_count * configured_fine, 2)
    if late_fee_auto and basic_salary > 0 and total_days_in_month > 0:
        daily_rate = basic_salary / total_days_in_month
        return round(late_count * daily_rate, 2)
    return 0.0


def _append_auto_deductions(
    employee,
    employee_id,
    month,
    year,
    basic_salary,
    total_days_in_month,
    deductions_list,
    total_deductions,
):
    """Add late fee and other configured payroll deductions to the payslip."""
    late_fee_total = _calculate_late_fee(
        employee, employee_id, month, year, basic_salary, total_days_in_month
    )
    if late_fee_total > 0:
        deductions_list.append({"name": "Late Fee", "amount": late_fee_total})
        total_deductions += late_fee_total

    return deductions_list, total_deductions


def _build_salary_rows(earnings_rows, deductions_rows):
    max_rows = max(len(earnings_rows), len(deductions_rows), 1)
    salary_rows = []
    for i in range(max_rows):
        e = earnings_rows[i] if i < len(earnings_rows) else None
        d = deductions_rows[i] if i < len(deductions_rows) else None
        salary_rows.append({"earning": e, "deduction": d})
    return salary_rows


def build_payslip_data(employee, month, year, days_paid_override=None):
    """
    Build payslip dict for display / save.
    If no attendance, pays full month (so admin can still issue payslip).
    """
    employee_id = str(employee.emp_id)
    month = int(month)
    year = int(year)
    month_name = MONTH_NAMES[month]

    hourly_employee = _is_hourly_salary(employee)
    basic_salary = float(employee.salary_amt) if employee.salary_amt else 0
    attendance_count = _attendance_count(employee, employee_id, month, year)
    total_days_in_month = cal_module.monthrange(year, month)[1]

    if days_paid_override is not None:
        days_paid = max(0, min(int(days_paid_override), total_days_in_month))
    elif attendance_count > 0:
        days_paid = attendance_count
    else:
        days_paid = total_days_in_month

    proration_factor = (
        days_paid / total_days_in_month if total_days_in_month > 0 else 1.0
    )

    if hourly_employee:
        total_hours = _total_worked_hours(employee, employee_id, month, year)
        prorated_basic = round(basic_salary * total_hours, 2)
        basic_label = "Basic Salary (Hourly)"
    else:
        prorated_basic = round(basic_salary * proration_factor, 2)
        basic_label = "Basic Salary"

    emp_items = EmpItemMaster.objects.filter(emp_id=employee_id)
    earnings_list = []
    deductions_list = []
    total_earnings = 0.0
    total_deductions = 0.0

    for item in emp_items:
        if item.item_amt_type == "Percentage":
            calculated_amt = prorated_basic * (float(item.item_amt or 0) / 100)
        else:
            calculated_amt = float(item.item_amt or 0) * proration_factor

        item_data = {"name": item.item_name, "amount": round(calculated_amt, 2)}
        if item.item_type == "Earning":
            earnings_list.append(item_data)
            total_earnings += calculated_amt
        elif item.item_type == "Deduction":
            deductions_list.append(item_data)
            total_deductions += calculated_amt

    deductions_list, total_deductions = _append_auto_deductions(
        employee,
        employee_id,
        month,
        year,
        basic_salary,
        total_days_in_month,
        deductions_list,
        total_deductions,
    )

    gross_salary = prorated_basic + total_earnings
    net_salary = gross_salary - total_deductions
    lop_days = max(0, total_days_in_month - days_paid)

    earnings_rows = [{"name": basic_label, "amount": round(prorated_basic, 2)}]
    earnings_rows.extend(earnings_list)
    deductions_rows = deductions_list or []

    return {
        "employee": employee,
        "month": month_name,
        "year": str(year),
        "month_num": month,
        "attendance_days": attendance_count,
        "days_paid": days_paid,
        "total_days": total_days_in_month,
        "lop_days": lop_days,
        "basic_salary_full": round(basic_salary, 2),
        "basic_salary": round(prorated_basic, 2),
        "earnings_list": earnings_list,
        "deductions_list": deductions_list,
        "earnings_rows": earnings_rows,
        "deductions_rows": deductions_rows,
        "salary_rows": _build_salary_rows(earnings_rows, deductions_rows),
        "total_earnings": round(total_earnings, 2),
        "gross_salary": round(gross_salary, 2),
        "total_deductions": round(total_deductions, 2),
        "net_salary": round(net_salary, 2),
        "net_salary_words": amount_to_words_inr(net_salary),
        "payslip_id": None,
        "status": "draft",
    }


def payslip_from_post(employee, month, year, post):
    """Rebuild payslip from editable form fields."""
    days_paid = post.get("days_paid", "")
    try:
        days_paid_val = int(days_paid)
    except (ValueError, TypeError):
        days_paid_val = None

    earnings_rows = []
    for name, amt in zip(
        post.getlist("earning_name[]"),
        post.getlist("earning_amt[]"),
    ):
        name = (name or "").strip()
        if not name:
            continue
        try:
            amount = round(float(amt or 0), 2)
        except (ValueError, TypeError):
            amount = 0.0
        earnings_rows.append({"name": name, "amount": amount})

    deductions_rows = []
    for name, amt in zip(
        post.getlist("deduction_name[]"),
        post.getlist("deduction_amt[]"),
    ):
        name = (name or "").strip()
        if not name:
            continue
        try:
            amount = round(float(amt or 0), 2)
        except (ValueError, TypeError):
            amount = 0.0
        deductions_rows.append({"name": name, "amount": amount})

    month = int(month)
    year = int(year)
    total_days_in_month = cal_module.monthrange(year, month)[1]
    if days_paid_val is None:
        days_paid_val = total_days_in_month
    days_paid_val = max(0, min(days_paid_val, total_days_in_month))

    basic_row = next(
        (r for r in earnings_rows if r["name"].lower() == "basic salary"),
        None,
    )
    prorated_basic = basic_row["amount"] if basic_row else 0.0
    other_earnings = [r for r in earnings_rows if r is not basic_row]
    total_earnings = sum(r["amount"] for r in other_earnings)
    total_deductions = sum(r["amount"] for r in deductions_rows)
    gross_salary = prorated_basic + total_earnings
    net_salary = gross_salary - total_deductions
    lop_days = max(0, total_days_in_month - days_paid_val)

    return {
        "employee": employee,
        "month": MONTH_NAMES[month],
        "year": str(year),
        "month_num": month,
        "attendance_days": 0,
        "days_paid": days_paid_val,
        "total_days": total_days_in_month,
        "lop_days": lop_days,
        "basic_salary_full": prorated_basic,
        "basic_salary": prorated_basic,
        "earnings_list": other_earnings,
        "deductions_list": deductions_rows,
        "earnings_rows": earnings_rows,
        "deductions_rows": deductions_rows,
        "salary_rows": _build_salary_rows(earnings_rows, deductions_rows),
        "total_earnings": round(total_earnings, 2),
        "gross_salary": round(gross_salary, 2),
        "total_deductions": round(total_deductions, 2),
        "net_salary": round(net_salary, 2),
        "net_salary_words": amount_to_words_inr(net_salary),
        "payslip_id": post.get("payslip_id") or None,
        "status": post.get("payslip_status", "saved"),
    }


def payslip_from_record(record):
    """Load payslip dict from PayslipMaster row."""
    from .models import EmpMaster

    employee = EmpMaster.objects.get(emp_id=record.emp_id)
    try:
        payload = json.loads(record.salary_rows_json or "{}")
    except json.JSONDecodeError:
        payload = {}

    earnings_rows = payload.get("earnings_rows", [])
    deductions_rows = payload.get("deductions_rows", [])
    if not earnings_rows and not deductions_rows:
        earnings_rows = payload.get("earnings_list", [])
        deductions_rows = payload.get("deductions_list", [])

    gross = float(record.gross_salary or 0)
    net = float(record.net_salary or 0)
    total_ded = float(record.total_deductions or 0)

    return {
        "employee": employee,
        "month": MONTH_NAMES[int(record.month)],
        "year": str(record.year),
        "month_num": int(record.month),
        "attendance_days": 0,
        "days_paid": int(record.days_paid or 0),
        "total_days": int(record.total_days or 0),
        "lop_days": int(record.lop_days or 0),
        "basic_salary_full": float(record.basic_salary or 0),
        "basic_salary": float(record.basic_salary or 0),
        "earnings_list": [r for r in earnings_rows if r.get("name") != "Basic Salary"],
        "deductions_list": deductions_rows,
        "earnings_rows": earnings_rows,
        "deductions_rows": deductions_rows,
        "salary_rows": _build_salary_rows(earnings_rows, deductions_rows),
        "total_earnings": round(
            gross - float(record.basic_salary or 0), 2
        ),
        "gross_salary": round(gross, 2),
        "total_deductions": round(total_ded, 2),
        "net_salary": round(net, 2),
        "net_salary_words": amount_to_words_inr(net),
        "payslip_id": record.id,
        "status": record.status or "saved",
    }


def save_payslip_record(payslip_data, status="saved"):
    """Create or update PayslipMaster for employee/month/year."""
    from .models import PayslipMaster

    employee = payslip_data["employee"]
    month = int(payslip_data["month_num"])
    year = int(payslip_data["year"])

    payload = {
        "earnings_rows": payslip_data.get("earnings_rows", []),
        "deductions_rows": payslip_data.get("deductions_rows", []),
    }

    record, _created = PayslipMaster.objects.update_or_create(
        emp_id=str(employee.emp_id),
        month=month,
        year=year,
        defaults={
            "full_name": employee.full_name or "",
            "total_days": payslip_data.get("total_days", 0),
            "days_paid": payslip_data.get("days_paid", 0),
            "lop_days": payslip_data.get("lop_days", 0),
            "basic_salary": payslip_data.get("basic_salary", 0),
            "gross_salary": payslip_data.get("gross_salary", 0),
            "total_deductions": payslip_data.get("total_deductions", 0),
            "net_salary": payslip_data.get("net_salary", 0),
            "salary_rows_json": json.dumps(payload),
            "status": status,
        },
    )
    payslip_data["payslip_id"] = record.id
    payslip_data["status"] = status
    return record
