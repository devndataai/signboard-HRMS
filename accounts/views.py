from django.shortcuts import render, redirect, get_object_or_404
from django.http import HttpResponse, JsonResponse
from .models import (
    DeptMaster,
    DesigMaster,
    EmpMaster,
    AttendanceMaster,
    AttendanceReq,
    LeaveRequest,
    HolidayMaster,
    EmpItemMaster,
    PayslipMaster,
    EmpTemp,
    Users,
)
from .forms import departmentForm, designationForm, employeeForm
from django.contrib import messages
from django.contrib.auth.models import User, Group
from django.contrib.auth import authenticate, login as auth_login, logout as auth_logout
from django.contrib.auth.decorators import login_required, permission_required
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import EmailMessage
from django.utils.http import urlsafe_base64_encode, urlsafe_base64_decode
from django.utils.encoding import force_bytes, force_str
from django.urls import reverse

# Create your views here.


@login_required(login_url="login")
def home(request):
    from datetime import date, datetime

    today = date.today()
    is_employee_dashboard = _is_restricted_employee_user(request.user)
    upcoming_holidays = HolidayMaster.objects.filter(holiday_date__gte=today).order_by(
        "holiday_date"
    )[:5]

    context = {
        "is_employee_dashboard": is_employee_dashboard,
        "upcoming_holidays": upcoming_holidays,
    }

    if is_employee_dashboard:
        own_emp = None
        try:
            own_emp = EmpMaster.objects.get(contact=request.user.username)
        except EmpMaster.DoesNotExist:
            own_emp = None

        emp_total_hours = 0.0
        emp_total_attendance = 0
        emp_today_completed_seconds = 0
        emp_live_checkin_iso = ""
        emp_leave_applied = 0

        if own_emp:
            try:
                emp_id_int = int(own_emp.emp_id)
            except (TypeError, ValueError):
                emp_id_int = None

            if emp_id_int is not None:
                month_records = AttendanceMaster.objects.filter(
                    emp_id=emp_id_int,
                    att_date__year=today.year,
                    att_date__month=today.month,
                )
                emp_total_attendance = month_records.values("att_date").distinct().count()
                for row in month_records:
                    if row.worked_hours is not None:
                        emp_total_hours += float(row.worked_hours)

                today_sessions = list(
                    AttendanceMaster.objects.filter(
                        emp_id=emp_id_int, att_date=today
                    ).order_by("check_in", "id")
                )
                open_session = next(
                    (
                        row
                        for row in today_sessions
                        if row.check_in and not row.check_out
                    ),
                    None,
                )
                for row in today_sessions:
                    if row.worked_hours is not None:
                        emp_today_completed_seconds += int(
                            float(row.worked_hours) * 3600
                        )
                if open_session and open_session.check_in:
                    checkin_dt = datetime.combine(today, open_session.check_in)
                    emp_live_checkin_iso = checkin_dt.isoformat()

            emp_leave_applied = LeaveRequest.objects.filter(
                emp_id=int(own_emp.emp_id)
            ).count()

        context.update(
            {
                "emp_total_hours": round(emp_total_hours, 2),
                "emp_total_attendance": emp_total_attendance,
                "emp_today_completed_seconds": emp_today_completed_seconds,
                "emp_live_checkin_iso": emp_live_checkin_iso,
                "emp_leave_applied": emp_leave_applied,
                "dashboard_month_label": today.strftime("%B %Y"),
            }
        )
    else:
        context.update(
            {
                "total_employees": EmpMaster.objects.count(),
                "today_attendance": AttendanceMaster.objects.filter(
                    att_date=today
                ).count(),
                "pending_leaves": LeaveRequest.objects.filter(leave_status=0).count(),
                "pending_registrations": EmpTemp.objects.filter(
                    status="PENDING"
                ).count(),
            }
        )

    return render(request, "accounts/index.html", context)


def get_employee_by_mobile(request):
    """AJAX endpoint to fetch employee details from User table by mobile number"""
    mobile = request.GET.get("mobile", "")
    if mobile:
        # Check User table (username is phone number)
        try:
            user = User.objects.get(username=mobile)
            data = {
                "found": True,
                "full_name": f"{user.first_name} {user.last_name}".strip() or "",
                "email": user.email or "",
                "dob": "",
                "gender": "",
                "address": "",
                "father_name": "",
                "emergency_contact": "",
                "blood_group": "",
                "bank_name": "",
                "branch_name": "",
                "account_name": "",
                "account_number": "",
                "ifsc_code": "",
            }
            return JsonResponse(data)
        except User.DoesNotExist:
            return JsonResponse({"found": False})
    return JsonResponse({"found": False})


def designation_add(request):
    if request.method == "POST":
        dept_name = request.POST.get("department_name", "")
        desig_name = request.POST.get("designation_name", "")
        if dept_name and desig_name:
            desig = DesigMaster()
            desig.dept_name = dept_name
            desig.desig_name = desig_name
            desig.save()
            messages.success(request, "Designation successfully added")
            return redirect("designation_list")
        else:
            messages.error(request, "All fields are required")
    departments = DeptMaster.objects.all()
    return render(
        request, "accounts/designation_add.html", {"departments": departments}
    )


def department_list(request):
    form = DeptMaster.objects.all()
    context = {"form": form}
    return render(request, "accounts/department_list.html", context)


def department_add(request):
    if request.method == "POST":
        dept_name = request.POST.get("department_name", "")
        if dept_name:
            dept = DeptMaster()
            dept.dept_name = dept_name
            dept.save()
            messages.success(request, "Department successfully added")
            return redirect("department_list")
        else:
            messages.error(request, "Department name is required")
    return render(request, "accounts/department_add.html")


def department_edit(request, id):
    obj = get_object_or_404(DeptMaster, id=id)
    if request.method == "POST":
        dept_name = request.POST.get("dept_name", "")
        if dept_name:
            obj.dept_name = dept_name
            obj.save()
            messages.success(request, "Department updated successfully")
            return redirect("department_list")
        else:
            messages.error(request, "Department name is required")
    form = departmentForm(instance=obj)
    context = {"form": form}
    return render(request, "accounts/department_edit.html", context)


def department_delete(request, id):
    obj = get_object_or_404(DeptMaster, id=id)
    obj.delete()
    messages.success(request, "Department deleted successfully")
    return redirect("department_list")


@login_required(login_url="login")
@permission_required("accounts.view_empmaster", raise_exception=True)
def employee_list(request):
    # Check if user is a restricted employee (not admin/superuser)
    is_restricted_user = not (
        request.user.is_superuser
        or request.user.has_perm("accounts.add_empmaster")
        or request.user.has_perm("accounts.change_empmaster")
    )

    if is_restricted_user:
        # For restricted users, show only their own employee record
        # Match by username (phone number) with contact field
        employees = EmpMaster.objects.filter(contact=request.user.username)
    else:
        # For admins/managers, show all employees
        employees = EmpMaster.objects.all()

    context = {"employees": employees, "is_restricted_user": is_restricted_user}
    return render(request, "accounts/employee_list.html", context)


def _calc_age_from_dob(dob):
    if not dob:
        return None
    from datetime import date

    today = date.today()
    return (
        today.year
        - dob.year
        - ((today.month, today.day) < (dob.month, dob.day))
    )


def employee_view(request, id):
    employee = get_object_or_404(EmpMaster, id=id)
    context = {
        "employee": employee,
        "employee_age": _calc_age_from_dob(employee.dob),
    }
    return render(request, "accounts/employee_view.html", context)


def _suggested_next_emp_id():
    from django.db.models import Max, IntegerField
    from django.db.models.functions import Cast

    max_id = (
        EmpMaster.objects.aggregate(max_id=Max(Cast("emp_id", IntegerField())))[
            "max_id"
        ]
        or 0
    )
    return str(max_id + 1)


def _save_emp_payroll_items(emp_id, post):
    """Replace payroll rows for one employee; ignore duplicate names in POST."""
    emp_id = (emp_id or "").strip()
    EmpItemMaster.objects.filter(emp_id=emp_id).delete()

    item_names = post.getlist("item_name[]")
    item_amts = post.getlist("item_amt[]")
    item_amt_types = post.getlist("item_amt_type[]")
    item_types = post.getlist("item_type[]")

    seen = set()
    for i in range(len(item_names)):
        name = (item_names[i] or "").strip()
        if not name:
            continue
        key = name.casefold()
        if key in seen:
            continue
        seen.add(key)

        emp_item = EmpItemMaster()
        emp_item.emp_id = emp_id
        emp_item.item_name = name
        emp_item.item_amt = item_amts[i] if i < len(item_amts) and item_amts[i] else None
        emp_item.item_amt_type = (
            item_amt_types[i] if i < len(item_amt_types) and item_amt_types[i] else None
        )
        emp_item.item_type = (
            item_types[i] if i < len(item_types) and item_types[i] else None
        )
        emp_item.save()


def _apply_employee_multi_login(emp, post):
    """Multiple login applies to hourly employees only."""
    salary_type = (post.get("salary_type", "") or getattr(emp, "salary_type", "") or "").strip()
    if salary_type.lower() == "hourly":
        emp.multi_login = post.get("multi_login", "OFF") or "OFF"
    else:
        emp.multi_login = "OFF"


def _apply_employee_late_fee(emp, post):
    """Optional auto late fee on payslip (hourly rate or daily fine per late day)."""
    salary_type = (post.get("salary_type", "") or "Monthly").strip()
    emp.late_fee_auto = post.get("late_fee_auto", "OFF") or "OFF"
    if salary_type == "Hourly":
        if (emp.late_fee_auto or "").upper() == "ON":
            fee = post.get("late_fee_amount", "").strip() or post.get(
                "salary_amount", ""
            )
            emp.half_abd_fine = fee or None
        else:
            emp.half_abd_fine = post.get("half_day_absence_fine", "") or None
    elif (emp.late_fee_auto or "").upper() == "ON":
        fee = post.get("late_fee_amount", "").strip()
        emp.half_abd_fine = fee or post.get("half_day_absence_fine", "") or None
    else:
        emp.half_abd_fine = post.get("half_day_absence_fine", "") or None


def _validate_employee_password(password, confirm_password):
    """Return error message or None if passwords are valid."""
    if not password:
        return "Password is required."
    if len(password) < 6:
        return "Password must be at least 6 characters."
    if password != confirm_password:
        return "Password and Confirm Password do not match."
    return None


def _validate_employee_password_optional(password, confirm_password):
    """On edit: skip validation when both blank; otherwise same rules as add."""
    if not password and not confirm_password:
        return None
    if not password:
        return "Please enter a password."
    return _validate_employee_password(password, confirm_password)


def _setup_employee_login(contact, email, full_name, password, reg_id=None):
    """
    Create or update Django + legacy Users login for an employee.
    Username = 10-digit mobile (contact).
    """
    import hashlib

    contact = (contact or "").strip()
    email = (email or "").strip()
    if not contact or len(contact) != 10 or not contact.isdigit():
        return False, "Mobile number must be 10 digits for employee login."

    hashed_password = hashlib.md5(password.encode()).hexdigest()
    name_parts = (full_name or "").split(" ", 1)
    first_name = name_parts[0] if name_parts else ""
    last_name = name_parts[1] if len(name_parts) > 1 else ""

    django_user = User.objects.filter(username=contact).first()
    legacy_user = Users.objects.filter(contact=contact).first()

    if reg_id:
        if django_user:
            django_user.set_password(password)
            django_user.email = email or django_user.email
            django_user.first_name = first_name
            django_user.last_name = last_name
            django_user.is_active = True
            django_user.save()
        else:
            if User.objects.filter(email=email).exclude(username=contact).exists():
                return False, "Another account already uses this email."
            django_user = User.objects.create_user(
                username=contact,
                email=email or "",
                password=password,
                first_name=first_name,
                last_name=last_name,
                is_active=True,
            )

        if legacy_user:
            legacy_user.full_name = full_name
            legacy_user.email = email
            legacy_user.password = hashed_password
            legacy_user.save()
        else:
            Users.objects.create(
                full_name=full_name,
                email=email,
                password=hashed_password,
                contact=contact,
                type=2,
            )
    else:
        if django_user or legacy_user:
            return False, f"Login account for mobile {contact} already exists."
        if email and User.objects.filter(email=email).exists():
            return False, "Another account already uses this email."
        if Users.objects.filter(email=email).exists():
            return False, "User record with this email already exists."

        Users.objects.create(
            full_name=full_name,
            email=email,
            password=hashed_password,
            contact=contact,
            type=2,
        )
        django_user = User.objects.create_user(
            username=contact,
            email=email or "",
            password=password,
            first_name=first_name,
            last_name=last_name,
            is_active=True,
        )

    try:
        django_user.groups.remove(Group.objects.get(name="customer"))
    except (Group.DoesNotExist, AttributeError):
        pass
    try:
        django_user.groups.add(Group.objects.get(name="employee"))
    except Group.DoesNotExist:
        pass

    return True, None


@login_required(login_url="login")
@permission_required("accounts.add_empmaster", raise_exception=True)
def employee_add(request):
    departments = DeptMaster.objects.all()
    designations = DesigMaster.objects.all()
    prefill = None
    reg_id = request.GET.get("reg_id")
    if reg_id:
        try:
            prefill = EmpTemp.objects.get(id=reg_id)
        except EmpTemp.DoesNotExist:
            pass

    if request.method == "POST":
        emp_id = request.POST.get("emp_id", "").strip()
        if not emp_id:
            messages.error(request, "Employee ID is required.")
            att_opts = {
                "gps_tracking": request.POST.get("gps_tracking", "ON") or "ON",
                "allowed_ip": request.POST.get("allowed_ip", "").strip(),
                "self_attendance": request.POST.get("self_attendance", "OFF") or "OFF",
            }
            return render(
                request,
                "accounts/employee_add.html",
                {
                    "departments": departments,
                    "designations": designations,
                    "prefill": prefill,
                    "reg_id": reg_id,
                    "next_emp_id": emp_id or _suggested_next_emp_id(),
                    "att_opts": att_opts,
                },
            )
        if EmpMaster.objects.filter(emp_id=emp_id).exists():
            messages.error(request, f"Employee ID '{emp_id}' already exists.")
            att_opts = {
                "gps_tracking": request.POST.get("gps_tracking", "ON") or "ON",
                "allowed_ip": request.POST.get("allowed_ip", "").strip(),
                "self_attendance": request.POST.get("self_attendance", "OFF") or "OFF",
            }
            return render(
                request,
                "accounts/employee_add.html",
                {
                    "departments": departments,
                    "designations": designations,
                    "prefill": prefill,
                    "reg_id": reg_id,
                    "next_emp_id": emp_id,
                    "att_opts": att_opts,
                },
            )

        password = request.POST.get("password", "")
        confirm_password = request.POST.get("confirm_password", "")
        pwd_err = _validate_employee_password(password, confirm_password)
        if pwd_err:
            messages.error(request, pwd_err)
            return render(
                request,
                "accounts/employee_add.html",
                {
                    "departments": departments,
                    "designations": designations,
                    "prefill": prefill,
                    "reg_id": reg_id,
                    "next_emp_id": emp_id,
                    "att_opts": {
                        "gps_tracking": request.POST.get("gps_tracking", "ON") or "ON",
                        "allowed_ip": request.POST.get("allowed_ip", "").strip(),
                        "self_attendance": request.POST.get("self_attendance", "OFF")
                        or "OFF",
                    },
                },
            )

        mobile_no = request.POST.get("mobile_no", "").strip()
        full_name = request.POST.get("full_name", "").strip()
        email = request.POST.get("email", "").strip()

        # Create employee object from POST data
        emp = EmpMaster()
        emp.emp_id = emp_id
        emp.contact = request.POST.get("mobile_no", "")
        emp.full_name = request.POST.get("full_name", "")
        emp.email = request.POST.get("email", "")
        emp.dob = request.POST.get("dob", None) or None
        emp.gender = request.POST.get("gender", "")
        emp.present_addr = request.POST.get("present_address", "")
        emp.perm_addr = request.POST.get("permanent_address", "")
        emp.join_date = request.POST.get("joining_date", None) or None
        emp.end_date = request.POST.get("end_date", None) or None
        emp.check_in = request.POST.get("check_in", None) or None
        emp.check_out = request.POST.get("check_out", None) or None
        emp.dept = request.POST.get("department_name", "")
        emp.desig = request.POST.get("designation_name", "")
        emp.salary_type = request.POST.get("salary_type", "") or "Monthly"
        emp.salary_amt = request.POST.get("salary_amount", "")
        emp.full_abs_fine = request.POST.get("full_day_absence_fine", "") or None
        _apply_employee_late_fee(emp, request.POST)
        emp.yearly_leaves = request.POST.get("yearly_leave_limit", "") or None
        emp.bank_name = request.POST.get("bank_name", "")
        emp.branch_name = request.POST.get("branch_name", "")
        emp.account_name = request.POST.get("account_name", "")
        emp.account_no = request.POST.get("account_number", "")
        emp.ifsc_code = request.POST.get("ifsc_code", "")
        emp.total_yearly_leaves = emp.yearly_leaves or "0"
        emp.profile_photo = ""
        emp.blood_group = request.POST.get("blood_group", "")
        emp.father_name = request.POST.get("father_name", "")
        emp.emergency_contact = int(request.POST.get("emergency_contact", 0) or 0)
        emp.gps_tracking = request.POST.get("gps_tracking", "ON") or "ON"
        emp.allowed_ip = request.POST.get("allowed_ip", "").strip()
        emp.self_attendance = request.POST.get("self_attendance", "OFF") or "OFF"
        _apply_employee_multi_login(emp, request.POST)
        emp.save()

        login_ok, login_err = _setup_employee_login(
            mobile_no, email, full_name, password, reg_id=reg_id or None
        )
        if not login_ok:
            emp.delete()
            messages.error(request, login_err)
            return render(
                request,
                "accounts/employee_add.html",
                {
                    "departments": departments,
                    "designations": designations,
                    "prefill": prefill,
                    "reg_id": reg_id,
                    "next_emp_id": emp_id,
                    "att_opts": {
                        "gps_tracking": request.POST.get("gps_tracking", "ON") or "ON",
                        "allowed_ip": request.POST.get("allowed_ip", "").strip(),
                        "self_attendance": request.POST.get("self_attendance", "OFF")
                        or "OFF",
                    },
                },
            )

        _save_emp_payroll_items(emp.emp_id, request.POST)

        reg_id_post = request.POST.get("reg_id")
        if reg_id_post:
            try:
                reg_request = EmpTemp.objects.get(id=reg_id_post)
                if reg_request.status == "PENDING":
                    reg_request.status = "APPROVED"
                    reg_request.save()
            except EmpTemp.DoesNotExist:
                pass

        messages.success(request, "Employee and login account created successfully")
        return redirect("employee_list")

    context = {
        "departments": departments,
        "designations": designations,
        "prefill": prefill,
        "reg_id": reg_id,
        "next_emp_id": _suggested_next_emp_id(),
        "att_opts": {
            "gps_tracking": "ON",
            "allowed_ip": "",
            "self_attendance": "OFF",
            "multi_login": "OFF",
        },
    }
    return render(request, "accounts/employee_add.html", context)


@login_required(login_url="login")
@permission_required("accounts.change_empmaster", raise_exception=True)
def employee_edit(request, id):
    obj = get_object_or_404(EmpMaster, id=id)

    if request.method == "POST":
        password = request.POST.get("password", "")
        confirm_password = request.POST.get("confirm_password", "")
        pwd_err = _validate_employee_password_optional(password, confirm_password)
        if pwd_err:
            messages.error(request, pwd_err)
            emp_items = EmpItemMaster.objects.filter(emp_id=obj.emp_id)
            departments = DeptMaster.objects.all()
            designations = DesigMaster.objects.all()
            return render(
                request,
                "accounts/employee_edit.html",
                {
                    "employee": obj,
                    "att_opts": obj,
                    "emp_items": emp_items,
                    "departments": departments,
                    "designations": designations,
                },
            )

        obj.full_name = request.POST.get("full_name", "")
        obj.contact = request.POST.get("mobile_no", "")
        obj.email = request.POST.get("email", "")
        obj.dob = request.POST.get("dob", "") or None
        obj.gender = request.POST.get("gender", "")
        obj.present_addr = request.POST.get("present_address", "")
        obj.perm_addr = request.POST.get("permanent_address", "")
        obj.join_date = request.POST.get("joining_date", "") or None
        obj.end_date = request.POST.get("end_date", "") or None
        obj.check_in = request.POST.get("check_in", "") or None
        obj.check_out = request.POST.get("check_out", "") or None
        obj.dept = request.POST.get("department_name", "")
        obj.desig = request.POST.get("designation_name", "")
        obj.salary_type = request.POST.get("salary_type", "") or "Monthly"
        obj.salary_amt = request.POST.get("salary_amount", "")
        obj.full_abs_fine = request.POST.get("full_day_absence_fine", "") or None
        _apply_employee_late_fee(obj, request.POST)
        obj.yearly_leaves = request.POST.get("yearly_leave_limit", "") or None
        obj.bank_name = request.POST.get("bank_name", "")
        obj.branch_name = request.POST.get("branch_name", "")
        obj.account_name = request.POST.get("account_name", "")
        obj.account_no = request.POST.get("account_number", "")
        obj.ifsc_code = request.POST.get("ifsc_code", "")
        obj.gps_tracking = request.POST.get("gps_tracking", "ON") or "ON"
        obj.allowed_ip = request.POST.get("allowed_ip", "").strip()
        obj.self_attendance = request.POST.get("self_attendance", "OFF") or "OFF"
        _apply_employee_multi_login(obj, request.POST)

        obj.save()

        login_msg = None
        if password:
            mobile_no = request.POST.get("mobile_no", "").strip()
            email = request.POST.get("email", "").strip()
            full_name = request.POST.get("full_name", "").strip()
            login_ok, login_err = _setup_employee_login(
                mobile_no, email, full_name, password, reg_id=1
            )
            if not login_ok:
                login_msg = (
                    f"Employee saved but login password was not updated: {login_err}"
                )
            else:
                login_msg = "Employee and login password updated successfully"

        _save_emp_payroll_items(obj.emp_id, request.POST)

        if login_msg:
            if "not updated" in login_msg:
                messages.warning(request, login_msg)
            else:
                messages.success(request, login_msg)
        else:
            messages.success(request, "Employee updated successfully")
        return redirect("employee_list")

    # Get existing additional details for this employee
    emp_items = EmpItemMaster.objects.filter(emp_id=obj.emp_id)
    departments = DeptMaster.objects.all()
    designations = DesigMaster.objects.all()
    context = {
        "employee": obj,
        "att_opts": obj,
        "emp_items": emp_items,
        "departments": departments,
        "designations": designations,
    }
    return render(request, "accounts/employee_edit.html", context)


@login_required(login_url="login")
@permission_required("accounts.delete_empmaster", raise_exception=True)
def employee_delete(request, id):
    obj = get_object_or_404(EmpMaster, id=id)
    obj.delete()
    messages.success(request, "Employee deleted")
    return redirect("employee_list")


def designation_list(request):
    designations = DesigMaster.objects.all()
    context = {"designations": designations}
    return render(request, "accounts/designation_list.html", context)


def designation_edit(request, id):
    obj = get_object_or_404(DesigMaster, id=id)
    if request.method == "POST":
        dept = request.POST.get("department_name", "")
        name = request.POST.get("designation_name", "")
        obj.dept_name = dept
        obj.desig_name = name
        obj.save()
        messages.success(request, "Designation updated")
        return redirect("designation_list")
    context = {"designation": obj}
    return render(request, "accounts/designation_edit.html", context)


def designation_delete(request, id):
    obj = get_object_or_404(DesigMaster, id=id)
    obj.delete()
    messages.success(request, "Designation deleted")
    return redirect("designation_list")


# ==================== ATTENDANCE ====================
@login_required(login_url="login")
def attendance_list(request):
    is_restricted_user = not (
        request.user.is_superuser
        or request.user.has_perm("accounts.add_empmaster")
        or request.user.has_perm("accounts.change_empmaster")
    )
    if is_restricted_user:
        # Only show this employee's own records
        try:
            emp = EmpMaster.objects.get(contact=request.user.username)
            attendance = AttendanceMaster.objects.filter(
                emp_id=int(emp.emp_id)
            ).order_by("-att_date")
        except (EmpMaster.DoesNotExist, ValueError):
            attendance = AttendanceMaster.objects.none()
    else:
        attendance = AttendanceMaster.objects.all().order_by("-att_date")

    # Apply filters from GET params
    date_from = request.GET.get("date_from", "").strip()
    date_to = request.GET.get("date_to", "").strip()
    status_filter = request.GET.get("status", "").strip()

    if date_from:
        attendance = attendance.filter(att_date__gte=date_from)
    if date_to:
        attendance = attendance.filter(att_date__lte=date_to)
    if status_filter:
        attendance = attendance.filter(attendance_status__iexact=status_filter)

    context = {
        "attendance": attendance,
        "is_restricted_user": is_restricted_user,
        "date_from": date_from,
        "date_to": date_to,
        "status_filter": status_filter,
    }
    return render(request, "accounts/attendance_list.html", context)


@login_required(login_url="login")
def attendance_detail(request, id):
    """View a single attendance record with check-in info and movement map."""
    import json as _json
    from .models import EmployeeLocationTracking

    att = get_object_or_404(AttendanceMaster, id=id)

    is_restricted_user = not (
        request.user.is_superuser
        or request.user.has_perm("accounts.add_empmaster")
        or request.user.has_perm("accounts.change_empmaster")
    )

    # Restricted users can only view their own records
    if is_restricted_user:
        try:
            emp = EmpMaster.objects.get(contact=request.user.username)
            if att.emp_id != int(emp.emp_id):
                messages.error(request, "Access denied!")
                return redirect("attendance_list")
        except (EmpMaster.DoesNotExist, ValueError):
            messages.error(request, "Access denied!")
            return redirect("attendance_list")

    locations = EmployeeLocationTracking.objects.filter(
        emp_id=str(att.emp_id), session_date=att.att_date
    ).order_by("timestamp")

    location_points = [
        {
            "lat": float(loc.latitude),
            "lng": float(loc.longitude),
            "timestamp": loc.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
            "is_checkin": loc.is_checkin_point,
        }
        for loc in locations
    ]

    from .geocode_utils import enrich_location_points

    location_points = enrich_location_points(location_points)

    context = {
        "att": att,
        "location_points_json": _json.dumps(location_points),
        "location_count": len(location_points),
        "is_restricted_user": is_restricted_user,
        "is_hrms_staff": _is_hrms_staff_user(request.user),
    }
    return render(request, "accounts/attendance_detail.html", context)


def _is_hrms_staff_user(user):
    return user.is_superuser or user.has_perm(
        "accounts.add_empmaster"
    ) or user.has_perm("accounts.change_empmaster")


def _is_restricted_employee_user(user):
    return user.is_authenticated and not _is_hrms_staff_user(user)


@login_required(login_url="login")
def attendance_add(request):
    is_restricted_user = _is_restricted_employee_user(request.user)

    if is_restricted_user:
        return redirect("employee_checkin_out")

    # Check permissions: Either have add_attendancemaster permission OR be a restricted user
    if not (
        request.user.has_perm("accounts.add_attendancemaster") or is_restricted_user
    ):
        from django.core.exceptions import PermissionDenied

        raise PermissionDenied("You don't have permission to add attendance records.")

    # For restricted users, resolve their own employee record
    own_emp = None
    if is_restricted_user:
        try:
            own_emp = EmpMaster.objects.get(contact=request.user.username)
        except EmpMaster.DoesNotExist:
            own_emp = None

    # Customers (no EmpMaster record) must not access employee attendance
    if is_restricted_user and own_emp is None:
        messages.error(
            request, "Access denied! No employee record linked to your account."
        )
        return redirect("home")

    if request.method == "POST":
        from datetime import date as date_cls, datetime

        if is_restricted_user:
            # Force emp_id to their own record – ignore any submitted value
            emp_id = str(own_emp.emp_id) if own_emp else ""
        else:
            emp_id = request.POST.get("emp_id", "")
        att_date = request.POST.get("att_date", "")
        check_in = request.POST.get("check_in", "")
        check_out = request.POST.get("check_out", "") or None
        attendance_status = request.POST.get("attendance_status", "")
        worked_day = request.POST.get("worked_day", "")
        latitude = request.POST.get("latitude", "0")
        longitude = request.POST.get("longitude", "0")
        photo_data = request.POST.get("photo_data", "").strip()

        # --- Validation: Attendance is only allowed for today (restricted users only) ---
        if is_restricted_user and att_date:
            try:
                att_date_obj = datetime.strptime(att_date, "%Y-%m-%d").date()
                today = date_cls.today()
                if att_date_obj < today:
                    messages.error(
                        request,
                        "Attendance cannot be added for a past date. Please select today's date.",
                    )
                    return redirect("attendance_add")
                elif att_date_obj > today:
                    messages.error(
                        request,
                        "Attendance cannot be added for a future date. Please select today's date.",
                    )
                    return redirect("attendance_add")
            except ValueError:
                messages.error(request, "Invalid date format.")
                return redirect("attendance_add")

        emp = None
        try:
            emp = EmpMaster.objects.get(emp_id=emp_id)
            full_name = emp.full_name
        except EmpMaster.DoesNotExist:
            full_name = ""

        from .attendance_utils import (
            validate_employee_attendance,
            gps_is_on,
            save_attendance_photo,
            multi_login_is_on,
        )

        # One record per day unless Multiple Login (Hours Basis) is ON
        if emp_id and att_date and emp:
            if multi_login_is_on(emp):
                open_row = AttendanceMaster.objects.filter(
                    emp_id=int(emp_id),
                    att_date=att_date,
                    check_out__isnull=True,
                ).exists()
                if open_row:
                    messages.error(
                        request,
                        "This employee has an open check-in for that date. "
                        "Add check-out first or use Edit.",
                    )
                    return redirect("attendance_add")
            else:
                duplicate = AttendanceMaster.objects.filter(
                    emp_id=int(emp_id), att_date=att_date
                ).exists()
                if duplicate:
                    messages.error(
                        request,
                        "Attendance for this employee on the selected date has already been added. "
                        "If you need to add a check-out time, please use the Edit option.",
                    )
                    return redirect("attendance_add")

        photo_for_check = photo_data or request.POST.get("photo", "").strip()
        # Admin add attendance: no selfie required (selfie is for employee check-in only)
        att_errors = validate_employee_attendance(
            emp, request, photo=photo_for_check, skip_selfie=True
        )
        if emp and gps_is_on(emp) and is_restricted_user:
            if not latitude or latitude in ("0", "0.0") or not longitude or longitude in (
                "0",
                "0.0",
            ):
                att_errors.append(
                    "GPS tracking is ON for your profile. Capture location before check-in."
                )
        if att_errors:
            for msg in att_errors:
                messages.error(request, msg)
            return redirect("attendance_add")

        photo_path = save_attendance_photo(photo_data) if photo_data else ""

        att = AttendanceMaster()
        att.emp_id = int(emp_id) if emp_id else 0
        att.full_name = full_name
        att.att_date = att_date
        att.check_in = check_in
        att.check_out = check_out
        att.attendance_status = attendance_status
        att.worked_day = worked_day
        att.photo = photo_path
        att.latitude = latitude
        att.longitude = longitude
        att.out_lati = "0"
        att.out_long = "0"
        att.save()

        messages.success(request, "Attendance added successfully")
        return redirect("attendance_list")

    from datetime import date

    if is_restricted_user:
        employees = [own_emp] if own_emp else []
    else:
        employees = EmpMaster.objects.all()
    own_gps = "OFF"
    own_self = "OFF"
    own_ip = ""
    if own_emp:
        own_gps = (own_emp.gps_tracking or "OFF").upper()
        own_self = (own_emp.self_attendance or "OFF").upper()
        own_ip = own_emp.allowed_ip or ""

    context = {
        "employees": employees,
        "today": date.today().strftime("%Y-%m-%d"),
        "is_restricted_user": is_restricted_user,
        "own_emp": own_emp,
        "own_gps": own_gps,
        "own_self": own_self,
        "own_ip": own_ip,
    }
    return render(request, "accounts/attendance_add.html", context)


@login_required(login_url="login")
def employee_checkin_out(request):
    """Employee check-in / check-out with auto time, GPS, and optional selfie."""
    from datetime import date as date_cls, datetime
    from decimal import Decimal

    from .models import EmployeeLocationTracking
    from .attendance_utils import (
        validate_employee_attendance,
        save_attendance_photo,
        self_is_on,
        multi_login_is_on,
    )

    if not _is_restricted_employee_user(request.user):
        return redirect("attendance_add")

    try:
        own_emp = EmpMaster.objects.get(contact=request.user.username)
    except EmpMaster.DoesNotExist:
        messages.error(request, "No employee record linked to your account.")
        return redirect("home")

    today = date_cls.today()
    emp_id_int = int(own_emp.emp_id)
    today_sessions = list(
        AttendanceMaster.objects.filter(emp_id=emp_id_int, att_date=today).order_by(
            "check_in", "id"
        )
    )
    open_session = next(
        (row for row in today_sessions if row.check_in and not row.check_out),
        None,
    )
    multi_on = multi_login_is_on(own_emp)

    if multi_on:
        can_check_in = open_session is None
        can_check_out = open_session is not None
    else:
        can_check_in = not today_sessions
        can_check_out = open_session is not None

    today_att = open_session or (today_sessions[-1] if today_sessions else None)
    total_today_hours = round(
        sum(float(row.worked_hours or 0) for row in today_sessions if row.worked_hours),
        2,
    )

    if request.method == "POST":
        action = request.POST.get("action", "")
        latitude = request.POST.get("latitude", "").strip()
        longitude = request.POST.get("longitude", "").strip()
        photo_data = request.POST.get("photo_data", "").strip()

        def _location_missing():
            return (
                not latitude
                or not longitude
                or latitude in ("0", "0.0")
                or longitude in ("0", "0.0")
            )

        if action == "checkout" and _location_missing() and open_session:
            latitude = (str(open_session.latitude or "").strip()) or latitude
            longitude = (str(open_session.longitude or "").strip()) or longitude

        if _location_missing():
            messages.error(
                request,
                "Could not get your location. Please allow GPS/location access and try again.",
            )
            return redirect("employee_checkin_out")

        require_selfie = self_is_on(own_emp) and action == "checkin"
        att_errors = validate_employee_attendance(
            own_emp,
            request,
            photo=photo_data,
            skip_selfie=not require_selfie,
        )
        if att_errors:
            for msg in att_errors:
                messages.error(request, msg)
            return redirect("employee_checkin_out")

        now_time = datetime.now().time()

        if action == "checkin":
            if not can_check_in:
                if multi_on and open_session:
                    messages.error(
                        request,
                        "Please check out from your current session before starting a new one.",
                    )
                else:
                    messages.error(request, "You have already checked in today.")
                return redirect("employee_checkin_out")

            photo_path = save_attendance_photo(photo_data) if photo_data else ""
            att = AttendanceMaster()
            att.emp_id = int(own_emp.emp_id)
            att.full_name = own_emp.full_name or ""
            att.att_date = today
            att.check_in = now_time
            att.check_out = None
            att.attendance_status = "Present"
            att.worked_day = ""
            att.photo = photo_path
            att.latitude = latitude
            att.longitude = longitude
            att.out_lati = "0"
            att.out_long = "0"
            att.save()

            try:
                EmployeeLocationTracking.objects.create(
                    user_id=0,
                    emp_id=str(own_emp.emp_id),
                    full_name=own_emp.full_name or "",
                    latitude=float(latitude),
                    longitude=float(longitude),
                    is_checkin_point=True,
                    session_date=today,
                )
            except Exception:
                pass

            messages.success(
                request,
                f"Checked in at {now_time.strftime('%I:%M %p')}. Location saved.",
            )
            return redirect("employee_checkin_out")

        if action == "checkout":
            if not can_check_out or not open_session:
                messages.error(
                    request, "Check-out is not available. Please check in first."
                )
                return redirect("employee_checkin_out")

            out_photo = save_attendance_photo(photo_data) if photo_data else ""
            open_session.check_out = now_time
            open_session.out_lati = latitude
            open_session.out_long = longitude
            if out_photo:
                open_session.out_photo = out_photo

            ci = datetime.combine(today, open_session.check_in)
            co = datetime.combine(today, now_time)
            diff = (co - ci).total_seconds() / 3600
            open_session.worked_hours = round(Decimal(str(diff)), 2)
            open_session.save()

            try:
                EmployeeLocationTracking.objects.create(
                    user_id=0,
                    emp_id=str(own_emp.emp_id),
                    full_name=own_emp.full_name or "",
                    latitude=float(latitude),
                    longitude=float(longitude),
                    is_checkin_point=False,
                    session_date=today,
                )
            except Exception:
                pass

            messages.success(
                request,
                f"Checked out at {now_time.strftime('%I:%M %p')}. Location saved.",
            )
            return redirect("employee_checkin_out")

        messages.error(request, "Invalid action.")
        return redirect("employee_checkin_out")

    context = {
        "own_emp": own_emp,
        "today": today,
        "today_att": today_att,
        "today_sessions": today_sessions,
        "total_today_hours": total_today_hours,
        "can_check_in": can_check_in,
        "can_check_out": can_check_out,
        "self_on": self_is_on(own_emp),
        "multi_on": multi_on,
        "checkin_lat": (
            str(open_session.latitude).strip()
            if open_session and open_session.latitude
            else ""
        ),
        "checkin_lng": (
            str(open_session.longitude).strip()
            if open_session and open_session.longitude
            else ""
        ),
    }
    return render(request, "accounts/employee_checkin_out.html", context)


@login_required(login_url="login")
def attendance_edit(request, id):
    """
    Allow adding a missed check-out time to an existing attendance record.
    Only allowed when check_out is currently blank/null.
    """
    from datetime import datetime, date as date_cls

    attendance = get_object_or_404(AttendanceMaster, id=id)

    is_restricted_user = _is_restricted_employee_user(request.user)

    if is_restricted_user:
        return redirect("employee_checkin_out")

    # Only allow editing if check_out is missing
    if attendance.check_out:
        messages.warning(
            request, "Check-out time has already been recorded for this attendance."
        )
        return redirect("attendance_list")

    if request.method == "POST":
        check_out = request.POST.get("check_out", "").strip()
        if not check_out:
            messages.error(request, "Please enter a valid check-out time.")
        else:
            # Parse and validate check_out > check_in
            try:
                check_out_time = datetime.strptime(check_out, "%H:%M").time()
                if check_out_time <= attendance.check_in:
                    messages.error(
                        request, "Check-out time must be after check-in time."
                    )
                else:
                    attendance.check_out = check_out_time
                    # Calculate worked hours
                    from decimal import Decimal

                    ci = datetime.combine(date_cls.today(), attendance.check_in)
                    co = datetime.combine(date_cls.today(), check_out_time)
                    diff = (co - ci).total_seconds() / 3600
                    attendance.worked_hours = round(Decimal(str(diff)), 2)
                    attendance.save()
                    messages.success(request, "Check-out time updated successfully.")
                    return redirect("attendance_list")
            except ValueError:
                messages.error(request, "Invalid check-out time format.")

    context = {
        "attendance": attendance,
    }
    return render(request, "accounts/attendance_edit.html", context)


def attendance_req_list(request):
    is_restricted_user = not (
        request.user.is_superuser
        or request.user.has_perm("accounts.add_empmaster")
        or request.user.has_perm("accounts.change_empmaster")
    )
    if is_restricted_user:
        try:
            emp = EmpMaster.objects.get(contact=request.user.username)
            requests = AttendanceReq.objects.filter(emp_id=emp.emp_id).order_by(
                "-created_at"
            )
        except EmpMaster.DoesNotExist:
            requests = AttendanceReq.objects.none()
    else:
        requests = AttendanceReq.objects.all().order_by("-created_at")
    context = {"requests": requests, "is_restricted_user": is_restricted_user}
    return render(request, "accounts/attendance_req_list.html", context)


def attendance_req_status_update(request, id):
    if request.method == "POST":
        try:
            req = AttendanceReq.objects.get(id=id)
            status = request.POST.get("status", "Pending")
            req.approval_status = status
            req.save()
            messages.success(request, "Attendance request status updated successfully")
        except AttendanceReq.DoesNotExist:
            messages.error(request, "Attendance request not found")
    return redirect("attendance_req_list")


def attendance_req_add(request):
    is_restricted_user = not (
        request.user.is_superuser
        or request.user.has_perm("accounts.add_empmaster")
        or request.user.has_perm("accounts.change_empmaster")
    )

    own_emp = None
    if is_restricted_user:
        try:
            own_emp = EmpMaster.objects.get(contact=request.user.username)
        except EmpMaster.DoesNotExist:
            own_emp = None

    if request.method == "POST":
        if is_restricted_user:
            emp_id = str(own_emp.emp_id) if own_emp else ""
        else:
            emp_id = request.POST.get("emp_id", "")
        from datetime import time as time_cls

        reg_date = request.POST.get("reg_date", "")
        reason = request.POST.get("reason", "")
        check_in = time_cls(9, 30, 0)
        check_out = time_cls(18, 30, 0)

        # Get employee name from emp_id
        try:
            emp = EmpMaster.objects.get(emp_id=emp_id)
            full_name = emp.full_name
        except:
            full_name = ""

        req = AttendanceReq()
        req.emp_id = emp_id
        req.full_name = full_name
        req.reg_date = reg_date
        req.check_in = check_in
        req.check_out = check_out
        req.reason = reason
        req.attachment = ""
        req.approval_status = "Pending"
        req.status = "Pending"
        req.save()

        messages.success(request, "Attendance request submitted successfully")
        return redirect("attendance_req_list")

    from datetime import date

    if is_restricted_user:
        employees = [own_emp] if own_emp else []
    else:
        employees = EmpMaster.objects.all()
    context = {
        "employees": employees,
        "today": date.today().strftime("%Y-%m-%d"),
        "is_restricted_user": is_restricted_user,
        "own_emp": own_emp,
    }
    return render(request, "accounts/attendance_req_add.html", context)


# ==================== LEAVES ====================
@login_required(login_url="login")
@permission_required("accounts.view_leaverequest", raise_exception=True)
def leave_list(request):
    leaves = LeaveRequest.objects.all().order_by("-applied_at")
    context = {"leaves": leaves}
    return render(request, "accounts/leave_list.html", context)


@login_required(login_url="login")
@permission_required("accounts.add_leaverequest", raise_exception=True)
def leave_add(request):
    if request.method == "POST":
        emp_id = request.POST.get("emp_id", "")
        leave_type = request.POST.get("leave_type", "")
        start_date = request.POST.get("start_date", "")
        end_date = request.POST.get("end_date", "")
        leave_duration = request.POST.get("leave_duration", "")
        reason = request.POST.get("reason", "")
        is_paid = request.POST.get("is_paid", "1")

        # Get employee name from emp_id
        try:
            emp = EmpMaster.objects.get(emp_id=emp_id)
            full_name = emp.full_name
            yearly_leaves = emp.yearly_leaves or 0
        except:
            full_name = ""
            yearly_leaves = 0

        leave = LeaveRequest()
        leave.emp_id = int(emp_id) if emp_id else 0
        leave.full_name = full_name
        leave.leave_type = leave_type
        leave.start_date = start_date
        leave.end_date = end_date
        leave.leave_duration = leave_duration
        leave.reason = reason
        leave.is_paid = int(is_paid)
        leave.leave_status = 0  # Pending
        leave.yearly_leaves = yearly_leaves
        leave.total_leaves = 0
        leave.save()

        messages.success(request, "Leave request submitted successfully")
        return redirect("leave_list")

    employees = EmpMaster.objects.all()
    context = {"employees": employees}
    return render(request, "accounts/leave_add.html", context)


def leave_approval_list(request):
    # Show all leave requests for approval management
    leaves = LeaveRequest.objects.all().order_by("-applied_at")
    context = {"leaves": leaves}
    return render(request, "accounts/leave_approval_list.html", context)


def leave_status_update(request, id):
    if request.method == "POST":
        try:
            leave = LeaveRequest.objects.get(id=id)
            status = request.POST.get("status", "0")
            leave.leave_status = int(status)
            leave.save()
            messages.success(request, "Leave status updated successfully")
        except LeaveRequest.DoesNotExist:
            messages.error(request, "Leave request not found")
    return redirect("leave_approval_list")


def leave_approve(request, id):
    try:
        leave = LeaveRequest.objects.get(id=id)
        leave.leave_status = 1  # Approved
        leave.save()
        messages.success(request, "Leave request approved successfully")
    except LeaveRequest.DoesNotExist:
        messages.error(request, "Leave request not found")
    return redirect("leave_approval_list")


def leave_reject(request, id):
    try:
        leave = LeaveRequest.objects.get(id=id)
        leave.leave_status = 2  # Rejected
        leave.save()
        messages.success(request, "Leave request rejected")
    except LeaveRequest.DoesNotExist:
        messages.error(request, "Leave request not found")
    return redirect("leave_approval_list")


# ==================== HOLIDAY ====================
@login_required(login_url="login")
def holiday_list(request):
    is_restricted_user = not (
        request.user.is_superuser
        or request.user.has_perm("accounts.add_empmaster")
        or request.user.has_perm("accounts.change_empmaster")
    )
    holidays = HolidayMaster.objects.all().order_by("holiday_date")
    context = {"holidays": holidays, "is_restricted_user": is_restricted_user}
    return render(request, "accounts/holiday_list.html", context)


@login_required(login_url="login")
@permission_required("accounts.add_holidaymaster", raise_exception=True)
def holiday_add(request):
    if request.method == "POST":
        title = request.POST.get("holiday_title", "")
        date = request.POST.get("holiday_date", "")
        if title and date:
            holiday = HolidayMaster()
            holiday.holiday_tital = title
            holiday.holiday_date = date
            holiday.save()
            messages.success(request, "Holiday added successfully")
            return redirect("holiday_list")
    return render(request, "accounts/holiday_add.html")


def holiday_delete(request, id):
    obj = get_object_or_404(HolidayMaster, id=id)
    obj.delete()
    messages.success(request, "Holiday deleted")
    return redirect("holiday_list")


# ==================== PAYSLIP ====================
def _payslip_access(request):
    """Return (is_restricted_user, own_emp or None)."""
    is_restricted = not (
        request.user.is_superuser
        or request.user.has_perm("accounts.add_empmaster")
        or request.user.has_perm("accounts.change_empmaster")
    )
    own_emp = None
    if is_restricted:
        try:
            own_emp = EmpMaster.objects.get(contact=request.user.username)
        except EmpMaster.DoesNotExist:
            return is_restricted, None
    return is_restricted, own_emp


@login_required(login_url="login")
def payslip_list(request):
    from .payslip_utils import MONTH_NAMES

    is_restricted_user, own_emp = _payslip_access(request)
    if is_restricted_user and not own_emp:
        messages.error(request, "No employee record linked to your account.")
        return redirect("home")

    qs = PayslipMaster.objects.all().order_by("-year", "-month", "full_name")
    if is_restricted_user and own_emp:
        qs = qs.filter(emp_id=str(own_emp.emp_id), status="issued")

    payslips = []
    for row in qs:
        month_label = (
            MONTH_NAMES[int(row.month)]
            if 1 <= int(row.month) <= 12
            else str(row.month)
        )
        payslips.append(
            {
                "record": row,
                "label": f"{row.full_name or row.emp_id} — {month_label} {row.year}",
            }
        )

    return render(
        request,
        "accounts/payslip_list.html",
        {
            "payslips": payslips,
            "is_restricted_user": is_restricted_user,
        },
    )


@login_required(login_url="login")
def payslip_generate(request):
    from datetime import date as date_cls

    from .payslip_utils import (
        MONTH_NAMES,
        build_payslip_data,
        payslip_from_post,
        payslip_from_record,
        save_payslip_record,
    )

    is_restricted_user, own_emp = _payslip_access(request)
    if is_restricted_user and not own_emp:
        messages.error(request, "No employee record linked to your account.")
        return redirect("home")

    employees = EmpMaster.objects.all()
    payslip_data = None
    selected_employee_id = ""
    selected_month = str(date_cls.today().month)
    selected_year = str(date_cls.today().year)
    view_only = request.GET.get("view") == "1"

    saved_qs = PayslipMaster.objects.all().order_by("-year", "-month", "full_name")
    if is_restricted_user and own_emp:
        saved_qs = saved_qs.filter(emp_id=str(own_emp.emp_id), status="issued")

    def _load_record(record_id):
        nonlocal payslip_data, selected_employee_id, selected_month, selected_year
        try:
            record = PayslipMaster.objects.get(pk=record_id)
        except PayslipMaster.DoesNotExist:
            messages.error(request, "Payslip not found.")
            return
        if is_restricted_user and str(record.emp_id) != str(own_emp.emp_id):
            messages.error(request, "You cannot view this payslip.")
            return
        payslip_data = payslip_from_record(record)
        selected_employee_id = str(record.emp_id)
        selected_month = str(record.month)
        selected_year = str(record.year)

    if request.method == "GET":
        payslip_id = request.GET.get("payslip_id", "")
        if payslip_id:
            _load_record(payslip_id)
        selected_employee_id = (
            request.GET.get("employee_id", "") or selected_employee_id
        )
        selected_month = request.GET.get("month", "") or selected_month
        selected_year = request.GET.get("year", "") or selected_year

    if request.method == "POST":
        view_only = False
        action = request.POST.get("action", "generate")
        if is_restricted_user:
            employee_id = str(own_emp.emp_id)
        else:
            employee_id = request.POST.get("employee_id", "").strip()
        month = request.POST.get("month", "")
        year = request.POST.get("year", "")
        selected_employee_id = employee_id
        selected_month = month
        selected_year = year

        if action == "load":
            load_id = request.POST.get("load_payslip_id", "")
            if load_id:
                _load_record(load_id)
            else:
                messages.warning(request, "Please select a payslip from the list.")
        elif action in ("save", "issue"):
            try:
                employee = EmpMaster.objects.get(emp_id=employee_id)
                payslip_data = payslip_from_post(employee, month, year, request.POST)
                status = "issued" if action == "issue" else "saved"
                save_payslip_record(payslip_data, status=status)
                messages.success(
                    request,
                    "Payslip issued to employee."
                    if action == "issue"
                    else "Payslip saved successfully.",
                )
            except EmpMaster.DoesNotExist:
                messages.error(request, "Employee not found.")
        elif action == "generate":
            if not (employee_id and month and year):
                messages.error(request, "Select employee, month, and year.")
            else:
                try:
                    employee = EmpMaster.objects.get(emp_id=employee_id)
                    if not employee.salary_amt:
                        messages.warning(
                            request,
                            "Employee has no basic salary set. Edit employee and add CTC/salary first.",
                        )
                    payslip_data = build_payslip_data(employee, month, year)
                    if not EmpItemMaster.objects.filter(emp_id=employee_id).exists():
                        messages.info(
                            request,
                            "No payslip components (HRA, PF, etc.) found. "
                            "Edit employee → Additional Details → enter CTC.",
                        )
                except EmpMaster.DoesNotExist:
                    messages.error(request, "Employee not found.")
                except (ValueError, IndexError):
                    messages.error(request, "Invalid month or year.")

    saved_payslip_options = []
    for row in saved_qs:
        mname = (
            MONTH_NAMES[int(row.month)]
            if 1 <= int(row.month) <= 12
            else str(row.month)
        )
        saved_payslip_options.append(
            {
                "id": row.id,
                "label": f"{row.full_name or row.emp_id} — {mname} {row.year} ({row.status or 'saved'})",
            }
        )

    if is_restricted_user and payslip_data:
        view_only = True

    can_edit = not is_restricted_user and not view_only

    context = {
        "employees": employees,
        "payslip": payslip_data,
        "is_restricted_user": is_restricted_user,
        "own_emp": own_emp,
        "can_edit": can_edit,
        "view_only": view_only,
        "selected_employee_id": selected_employee_id,
        "selected_month": selected_month,
        "selected_year": selected_year,
        "saved_payslip_options": saved_payslip_options,
        "current_year": date_cls.today().year,
    }
    return render(request, "accounts/payslip_generate.html", context)


# ==================== REPORTS ====================
@login_required(login_url="login")
def attendance_report(request):
    from datetime import date, timedelta
    import calendar

    is_restricted_user = not (
        request.user.is_superuser
        or request.user.has_perm("accounts.add_empmaster")
        or request.user.has_perm("accounts.change_empmaster")
    )

    own_emp = None
    if is_restricted_user:
        try:
            own_emp = EmpMaster.objects.get(contact=request.user.username)
        except EmpMaster.DoesNotExist:
            messages.error(request, "No employee record linked to your account.")
            return redirect("home")

    employees = EmpMaster.objects.all()

    # Get filter parameters
    month = request.GET.get("month", str(date.today().month))
    year = request.GET.get("year", str(date.today().year))

    # Restricted users always see only their own report — ignore any employee_id param
    if is_restricted_user:
        employee_id = str(own_emp.emp_id)
    else:
        employee_id = request.GET.get("employee_id", "")

    month = int(month)
    year = int(year)

    # Get month name and number of days
    month_names = [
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
    month_name = month_names[month]
    num_days = calendar.monthrange(year, month)[1]
    days_list = list(range(1, num_days + 1))

    # Get employees to show
    if employee_id:
        emp_list = EmpMaster.objects.filter(emp_id=employee_id)
    else:
        emp_list = EmpMaster.objects.all()

    # Build attendance data for each employee
    report_data = []
    for emp in emp_list:
        # Get all attendance records for this employee in this month
        att_records = AttendanceMaster.objects.filter(
            emp_id=int(emp.emp_id), att_date__month=month, att_date__year=year
        )

        # Create a dict of date -> status (one day even with multiple sessions)
        att_dict = {}
        status_rank = {"P": 5, "L": 4, "H": 3, "A": 1}
        for att in att_records:
            day = att.att_date.day
            status = att.attendance_status
            if status == "Present":
                code = "P"
            elif status == "Absent":
                code = "A"
            elif status == "Half Day":
                code = "H"
            elif status == "Late":
                code = "L"
            elif status == "On Leave":
                code = "L"
            else:
                code = "P"
            if day not in att_dict or status_rank.get(code, 0) > status_rank.get(
                att_dict[day], 0
            ):
                att_dict[day] = code

        # Build days status list
        days_status = []
        for day in days_list:
            day_date = date(year, month, day)
            weekday = day_date.weekday()  # 0=Monday, 6=Sunday

            if weekday == 5 or weekday == 6:  # Saturday or Sunday
                days_status.append(
                    {"day": day, "status": "W", "class": "bg-primary text-white"}
                )
            elif day in att_dict:
                status = att_dict[day]
                if status == "P":
                    days_status.append(
                        {
                            "day": day,
                            "status": "P",
                            "class": "text-success font-weight-bold",
                        }
                    )
                elif status == "A":
                    days_status.append(
                        {
                            "day": day,
                            "status": "A",
                            "class": "text-danger font-weight-bold",
                        }
                    )
                elif status == "H":
                    days_status.append(
                        {
                            "day": day,
                            "status": "H",
                            "class": "text-warning font-weight-bold",
                        }
                    )
                elif status == "L":
                    days_status.append(
                        {
                            "day": day,
                            "status": "L",
                            "class": "text-info font-weight-bold",
                        }
                    )
                else:
                    days_status.append({"day": day, "status": status, "class": ""})
            else:
                # No record - show as Absent for past days, empty for future
                if day_date <= date.today():
                    days_status.append(
                        {
                            "day": day,
                            "status": "A",
                            "class": "text-danger font-weight-bold",
                        }
                    )
                else:
                    days_status.append(
                        {"day": day, "status": "-", "class": "text-muted"}
                    )

        report_data.append(
            {
                "emp_id": emp.emp_id,
                "full_name": emp.full_name,
                "days_status": days_status,
            }
        )

    context = {
        "employees": employees,
        "report_data": report_data,
        "days_list": days_list,
        "month": month,
        "month_name": month_name,
        "year": year,
        "selected_employee": employee_id,
        "is_restricted_user": is_restricted_user,
        "own_emp": own_emp,
    }
    return render(request, "accounts/attendance_report.html", context)


@login_required(login_url="login")
def attendance_detail_report(request):
    """SalaryBox-style monthly attendance report for one employee."""
    from datetime import date

    from .report_utils import MONTH_NAMES, build_monthly_attendance_detail

    is_restricted_user = not (
        request.user.is_superuser
        or request.user.has_perm("accounts.add_empmaster")
        or request.user.has_perm("accounts.change_empmaster")
    )

    own_emp = None
    if is_restricted_user:
        try:
            own_emp = EmpMaster.objects.get(contact=request.user.username)
        except EmpMaster.DoesNotExist:
            messages.error(request, "No employee record linked to your account.")
            return redirect("home")

    employees = EmpMaster.objects.all()
    month = int(request.GET.get("month", date.today().month))
    year = int(request.GET.get("year", date.today().year))

    if is_restricted_user:
        employee_id = str(own_emp.emp_id)
    else:
        employee_id = request.GET.get("employee_id", "").strip()

    report = None
    if employee_id:
        try:
            emp = EmpMaster.objects.get(emp_id=employee_id)
            report = build_monthly_attendance_detail(emp, month, year)
        except EmpMaster.DoesNotExist:
            messages.error(request, "Employee not found.")

    context = {
        "employees": employees,
        "month": month,
        "month_name": MONTH_NAMES[month],
        "year": year,
        "selected_employee": employee_id,
        "report": report,
        "report_date": date.today().strftime("%d-%m-%Y"),
        "is_restricted_user": is_restricted_user,
        "own_emp": own_emp,
    }
    return render(request, "accounts/attendance_detail_report.html", context)


# User Authentication Views
def _normalize_login_phone(value):
    """Return last 10 digits when value looks like a phone number."""
    digits = "".join(ch for ch in (value or "") if ch.isdigit())
    if len(digits) >= 10:
        return digits[-10:]
    return (value or "").strip()


def _resolve_django_user(identifier):
    """Find Django user by email address or phone (username)."""
    identifier = (identifier or "").strip()
    if not identifier:
        return None

    if "@" in identifier:
        user = User.objects.filter(email__iexact=identifier).first()
        if user:
            return user

    phone = _normalize_login_phone(identifier)
    user = User.objects.filter(username=phone).first()
    if user:
        return user

    return User.objects.filter(username=identifier).first()


def _resolve_legacy_user(identifier, password):
    """Fallback to legacy Users table (MD5 passwords) by email or contact."""
    import hashlib

    identifier = (identifier or "").strip()
    if not identifier or not password:
        return None

    hashed = hashlib.md5(password.encode()).hexdigest()
    if "@" in identifier:
        return Users.objects.filter(email__iexact=identifier, password=hashed).first()

    phone = _normalize_login_phone(identifier)
    legacy = Users.objects.filter(contact=phone, password=hashed).first()
    if legacy:
        return legacy
    return Users.objects.filter(contact=identifier, password=hashed).first()


def login(request):
    if request.user.is_authenticated:
        return redirect("home")

    if request.method == "POST":
        identifier = request.POST.get("email")
        password = request.POST.get("password")

        if not identifier or not password:
            messages.error(request, "Email/phone and password are required.")
            return render(request, "accounts/login.html")

        db_user = _resolve_django_user(identifier)

        if db_user is None:
            legacy_user = _resolve_legacy_user(identifier, password)
            if legacy_user and legacy_user.contact:
                db_user = User.objects.filter(username=legacy_user.contact).first()
                if db_user is None:
                    name_parts = (legacy_user.full_name or "").split(" ", 1)
                    db_user = User.objects.create_user(
                        username=legacy_user.contact,
                        email=legacy_user.email or "",
                        password=password,
                        first_name=name_parts[0] if name_parts else "",
                        last_name=name_parts[1] if len(name_parts) > 1 else "",
                        is_active=True,
                    )

        if db_user is not None:
            if not db_user.is_active:
                messages.error(
                    request,
                    "Your account is pending admin approval. Please try again after approval.",
                )
            else:
                user = authenticate(
                    request, username=db_user.username, password=password
                )
                if user is not None:
                    auth_login(request, user)
                    return redirect("home")
                messages.error(request, "Invalid email/phone or password.")
        else:
            pending = None
            if "@" in (identifier or ""):
                pending = EmpTemp.objects.filter(
                    email__iexact=identifier.strip()
                ).first()
            else:
                phone = _normalize_login_phone(identifier)
                pending = EmpTemp.objects.filter(contact=phone).first()
                if not pending:
                    pending = EmpTemp.objects.filter(
                        contact=identifier.strip()
                    ).first()

            if pending and pending.status == "PENDING":
                messages.warning(
                    request,
                    "Your registration is pending admin approval. You can log in after approval.",
                )
            else:
                messages.error(request, "Invalid email/phone or password.")

    return render(request, "accounts/login.html")


def register(request):
    if request.method == "POST":
        full_name = request.POST.get("full_name")
        email = request.POST.get("email")
        phone = request.POST.get("phone")
        password = request.POST.get("password")
        dob = request.POST.get("dob")
        gender = request.POST.get("gender")
        address = request.POST.get("address")
        father_name = request.POST.get("father_name")
        emergency_contact = request.POST.get("emergency_contact")

        # Validate phone number - must be exactly 10 digits
        if not phone or len(phone) != 10 or not phone.isdigit():
            messages.error(request, "Phone number must be exactly 10 digits")
            return render(request, "accounts/register.html")

        # Check if phone or email already exists in EmpTemp or Users
        if EmpTemp.objects.filter(contact=phone).exists():
            # Check if Django User also exists, if not create it
            if not User.objects.filter(username=phone).exists():
                try:
                    # Get the existing EmpTemp to create missing User
                    existing_emp = EmpTemp.objects.get(contact=phone)
                    name_parts = existing_emp.full_name.split(" ", 1)
                    first_name = name_parts[0]
                    last_name = name_parts[1] if len(name_parts) > 1 else ""

                    User.objects.create_user(
                        username=phone,
                        email=existing_emp.email,
                        password=password,  # Use the current password
                        first_name=first_name,
                        last_name=last_name,
                    )
                    messages.success(request, "Account created! You can now login.")
                    return redirect("login")
                except Exception as e:
                    messages.error(request, f"Error creating account: {str(e)}")
                    return render(request, "accounts/register.html")
            else:
                messages.error(request, "Phone number already registered")
                return render(request, "accounts/register.html")

        if EmpTemp.objects.filter(email=email).exists():
            # Check if Django User also exists, if not create it
            if not User.objects.filter(email=email).exists():
                try:
                    # Get the existing EmpTemp to create missing User
                    existing_emp = EmpTemp.objects.get(email=email)
                    name_parts = existing_emp.full_name.split(" ", 1)
                    first_name = name_parts[0]
                    last_name = name_parts[1] if len(name_parts) > 1 else ""

                    User.objects.create_user(
                        username=existing_emp.contact,
                        email=email,
                        password=password,  # Use the current password
                        first_name=first_name,
                        last_name=last_name,
                    )
                    messages.success(request, "Account created! You can now login.")
                    return redirect("login")
                except Exception as e:
                    messages.error(request, f"Error creating account: {str(e)}")
                    return render(request, "accounts/register.html")
            else:
                messages.error(request, "Email already registered")
                return render(request, "accounts/register.html")

        if User.objects.filter(username=phone).exists():
            messages.error(request, "Phone number already registered")
            return render(request, "accounts/register.html")

        if User.objects.filter(email=email).exists():
            messages.error(request, "Email already exists")
            return render(request, "accounts/register.html")

        # Create both Django User and EmpTemp entry for approval workflow
        try:
            from django.db import transaction
            import hashlib

            # Use atomic transaction to ensure both User and EmpTemp are created together
            with transaction.atomic():
                hashed_password = hashlib.md5(password.encode()).hexdigest()

                # Parse date string to date object
                from datetime import datetime

                dob_date = None
                if dob:
                    try:
                        dob_date = datetime.strptime(dob, "%Y-%m-%d").date()
                    except:
                        dob_date = None

                # Create Django User account first
                name_parts = full_name.split(" ", 1)
                first_name = name_parts[0]
                last_name = name_parts[1] if len(name_parts) > 1 else ""

                user = User.objects.create_user(
                    username=phone,
                    email=email,
                    password=password,
                    first_name=first_name,
                    last_name=last_name,
                )
                # Mark as INACTIVE until admin approves
                user.is_active = False
                user.save()

                # Assign to 'customer' group while pending approval
                try:
                    user.groups.add(Group.objects.get(name="customer"))
                except Group.DoesNotExist:
                    pass

                # Create EmpTemp entry for admin approval tracking
                EmpTemp.objects.create(
                    full_name=full_name,
                    contact=phone,
                    email=email,
                    password=hashed_password,
                    dob=dob_date,
                    gender=gender or "",
                    address=address or "",
                    father_name=father_name or "",
                    emergency_contact=emergency_contact or "",
                    status="PENDING",
                )

            messages.success(
                request,
                "Registration successful! Your account is pending admin approval. You will be able to login once approved.",
            )
            return redirect("login")
        except Exception as e:
            messages.error(request, f"Registration failed: {str(e)}")
            return render(request, "accounts/register.html")

    return render(request, "accounts/register.html")


def logout_view(request):
    auth_logout(request)
    messages.success(request, "Logged out successfully!")
    return redirect("login")


# User Management Views
@login_required(login_url="login")
@permission_required("auth.view_user", raise_exception=True)
def user_list(request):
    users = Users.objects.all().order_by("-id")
    return render(request, "accounts/user_list.html", {"users": users})


@login_required(login_url="login")
@permission_required("auth.add_user", raise_exception=True)
def user_add(request):
    departments = DeptMaster.objects.all()

    if request.method == "POST":
        import hashlib

        full_name = request.POST.get("full_name")
        email = request.POST.get("email")
        phone = request.POST.get("phone")
        password = request.POST.get("password")
        user_type = request.POST.get("type", 2)

        # Validate phone number
        if not phone or len(phone) != 10 or not phone.isdigit():
            messages.error(request, "Phone number must be exactly 10 digits")
            return render(
                request, "accounts/user_add.html", {"departments": departments}
            )

        # Check if user already exists
        if Users.objects.filter(contact=phone).exists():
            messages.error(request, "User with this phone number already exists")
            return render(
                request, "accounts/user_add.html", {"departments": departments}
            )

        if Users.objects.filter(email=email).exists():
            messages.error(request, "User with this email already exists")
            return render(
                request, "accounts/user_add.html", {"departments": departments}
            )

        # Hash password (MD5 to match legacy system)
        hashed_password = hashlib.md5(password.encode()).hexdigest()

        # Create user in the users table (legacy)
        user = Users.objects.create(
            full_name=full_name,
            email=email,
            password=hashed_password,
            contact=phone,
            type=int(user_type),
        )

        # Also create a Django auth user so the new user can log in
        from django.contrib.auth.models import User as AuthUser

        # prefer phone as username; ensure uniqueness
        username = phone or (email.split("@")[0] if email else f"legacy_{user.id}")
        base_username = username
        counter = 1
        while AuthUser.objects.filter(username=username).exists():
            username = f"{base_username}_{counter}"
            counter += 1

        # create auth user if not exists by email
        if not AuthUser.objects.filter(email=email).exists():
            name_parts = (full_name or "").split(" ", 1)
            first_name = name_parts[0] if name_parts else ""
            last_name = name_parts[1] if len(name_parts) > 1 else ""
            auth_user = AuthUser.objects.create_user(
                username=username,
                email=email or "",
                password=password,
                first_name=first_name,
                last_name=last_name,
            )

        messages.success(request, "User added successfully!")
        return redirect("user_list")

    return render(request, "accounts/user_add.html", {"departments": departments})


@login_required(login_url="login")
@permission_required("auth.change_user", raise_exception=True)
def user_edit(request, id):
    user = get_object_or_404(Users, id=id)
    if request.method == "POST":
        full_name = request.POST.get("full_name", "").strip()
        email = request.POST.get("email", "").strip()
        contact = request.POST.get("contact", "").strip()
        user_type = request.POST.get("type", 2)

        if not contact or len(contact) != 10 or not contact.isdigit():
            messages.error(request, "Phone number must be exactly 10 digits")
            return render(request, "accounts/user_edit.html", {"user": user})

        if Users.objects.filter(contact=contact).exclude(id=user.id).exists():
            messages.error(request, "User with this phone number already exists")
            return render(request, "accounts/user_edit.html", {"user": user})

        if Users.objects.filter(email=email).exclude(id=user.id).exists():
            messages.error(request, "User with this email already exists")
            return render(request, "accounts/user_edit.html", {"user": user})

        old_contact = user.contact
        old_email = user.email

        user.full_name = full_name
        user.email = email
        user.contact = contact
        user.type = int(user_type)
        user.save()

        # Keep Django auth user in sync when contact/email/name change
        try:
            auth_user = (
                User.objects.filter(username=old_contact).first()
                or User.objects.filter(email=old_email).first()
            )
            if auth_user:
                auth_user.email = email
                name_parts = (full_name or "").split(" ", 1)
                auth_user.first_name = name_parts[0] if name_parts else ""
                auth_user.last_name = name_parts[1] if len(name_parts) > 1 else ""
                if auth_user.username != contact:
                    if not User.objects.filter(username=contact).exclude(
                        pk=auth_user.pk
                    ).exists():
                        auth_user.username = contact
                auth_user.save()
        except Exception:
            pass

        messages.success(request, "User updated successfully!")
        return redirect("user_list")
    return render(request, "accounts/user_edit.html", {"user": user})


@login_required(login_url="login")
@permission_required("auth.delete_user", raise_exception=True)
def user_delete(request, id):
    user = get_object_or_404(Users, id=id)
    # Also delete the corresponding Django auth_user (matched by phone/email)
    try:
        auth_user = (
            User.objects.filter(username=user.contact).first()
            or User.objects.filter(email=user.email).first()
        )
        if auth_user:
            auth_user.delete()
    except Exception:
        pass
    user.delete()
    messages.success(request, "User deleted successfully!")
    return redirect("user_list")


# Password Reset Views
def forgot_password(request):
    if request.method == "POST":
        email = request.POST.get("email")

        if User.objects.filter(email=email).exists():
            user = User.objects.get(email=email)

            # Generate token and uid
            uid = urlsafe_base64_encode(force_bytes(user.pk))
            token = default_token_generator.make_token(user)

            # Create reset link
            reset_link = request.build_absolute_uri(
                reverse("reset_password", kwargs={"uidb64": uid, "token": token})
            )

            # Send email (will display in console for development)
            subject = "Reset Your HRMS Password"
            message = f"""
Hello {user.first_name or user.username},

You have requested to reset your password for your HRMS account. 
Click the link below to reset your password:

{reset_link}

This link will expire in 24 hours for security reasons.
If you didn't request this, please ignore this email.

Best regards,
HRMS Team
            """

            email_message = EmailMessage(subject, message, to=[email])

            try:
                email_message.send()
                return redirect("reset_password_sent")
            except Exception as e:
                messages.error(request, "Error sending email. Please try again later.")
        else:
            messages.error(request, "No account found with this email address.")

    return render(request, "accounts/forgot_password.html")


def reset_password(request, uidb64, token):
    try:
        uid = force_str(urlsafe_base64_decode(uidb64))
        user = User.objects.get(pk=uid)
    except (TypeError, ValueError, OverflowError, User.DoesNotExist):
        user = None

    if user and default_token_generator.check_token(user, token):
        if request.method == "POST":
            password1 = request.POST.get("password1")
            password2 = request.POST.get("password2")

            if password1 and password2:
                if password1 == password2:
                    if len(password1) >= 8:
                        user.set_password(password1)
                        user.save()
                        messages.success(request, "Password reset successful!")
                        return redirect("reset_password_complete")
                    else:
                        messages.error(
                            request, "Password must be at least 8 characters long."
                        )
                else:
                    messages.error(request, "Passwords do not match.")
            else:
                messages.error(request, "Please fill in both password fields.")

        return render(request, "accounts/reset_password.html", {"valid_link": True})
    else:
        messages.error(request, "Invalid or expired reset link.")
        return render(request, "accounts/reset_password.html", {"valid_link": False})


def reset_password_sent(request):
    return render(request, "accounts/reset_password_sent.html")


def reset_password_complete(request):
    return render(request, "accounts/reset_password_complete.html")


@login_required(login_url="login")
def manage_account(request):
    user = request.user

    if request.method == "POST":
        # Get form data
        first_name = request.POST.get("first_name", "")
        last_name = request.POST.get("last_name", "")
        email = request.POST.get("email", "")
        username = request.POST.get("username", "")
        current_password = request.POST.get("current_password", "")
        new_password = request.POST.get("new_password", "")
        confirm_password = request.POST.get("confirm_password", "")

        # Check if email already exists for another user
        if email != user.email and User.objects.filter(email=email).exists():
            messages.error(request, "Email already exists for another user.")
            return render(request, "accounts/manage_account.html", {"user": user})

        # Check if username already exists for another user
        if (
            username != user.username
            and User.objects.filter(username=username).exists()
        ):
            messages.error(
                request, "Username/Contact number already exists for another user."
            )
            return render(request, "accounts/manage_account.html", {"user": user})

        # Update basic information
        user.first_name = first_name
        user.last_name = last_name
        user.email = email
        user.username = username

        # Handle password change
        if new_password:
            # Verify current password
            if not user.check_password(current_password):
                messages.error(request, "Current password is incorrect.")
                return render(request, "accounts/manage_account.html", {"user": user})

            # Check new password confirmation
            if new_password != confirm_password:
                messages.error(request, "New passwords do not match.")
                return render(request, "accounts/manage_account.html", {"user": user})

            # Check password length
            if len(new_password) < 8:
                messages.error(
                    request, "New password must be at least 8 characters long."
                )
                return render(request, "accounts/manage_account.html", {"user": user})

            # Set new password
            user.set_password(new_password)
            messages.success(
                request, "Password updated successfully! Please login again."
            )

        # Save user changes
        try:
            user.save()
            if new_password:
                # If password was changed, logout and redirect to login
                auth_logout(request)
                messages.info(
                    request,
                    "Password changed successfully. Please login with your new password.",
                )
                return redirect("login")
            else:
                messages.success(request, "Account information updated successfully!")
        except Exception as e:
            messages.error(request, f"Error updating account: {str(e)}")

    context = {"user": user}
    return render(request, "accounts/manage_account.html", context)


# Registration Request Management Views
@login_required(login_url="login")
def reg_user_list(request):
    """List all registration requests for admin approval"""
    if not request.user.is_staff and not request.user.is_superuser:
        messages.error(request, "Access denied!")
        return redirect("home")

    reg_requests = EmpTemp.objects.all().order_by("-created_at")
    return render(
        request, "accounts/reg_user_list.html", {"reg_requests": reg_requests}
    )


@login_required(login_url="login")
def reg_user_approve(request, id):
    """Approve a registration request and create user account"""
    if not request.user.is_staff and not request.user.is_superuser:
        messages.error(request, "Access denied!")
        return redirect("home")

    try:
        reg_request = get_object_or_404(EmpTemp, id=id)

        if reg_request.status != "PENDING":
            messages.error(request, "Registration request already processed!")
            return redirect("reg_user_list")

        # Check if Django User already exists (created during registration)
        try:
            django_user = User.objects.get(username=reg_request.contact)
        except User.DoesNotExist:
            # If somehow User doesn't exist, create it
            name_parts = reg_request.full_name.split(" ", 1)
            first_name = name_parts[0]
            last_name = name_parts[1] if len(name_parts) > 1 else ""

            django_user = User.objects.create_user(
                username=reg_request.contact,
                email=reg_request.email,
                password="temp123",
                first_name=first_name,
                last_name=last_name,
                is_active=False,
            )

        # ACTIVATE the user account so they can now log in
        django_user.is_active = True
        django_user.save()

        # Create Users entry for legacy compatibility (this enables full sidebar access)
        if not Users.objects.filter(contact=reg_request.contact).exists():
            Users.objects.create(
                full_name=reg_request.full_name,
                email=reg_request.email,
                password=reg_request.password,  # Keep the MD5 hash
                contact=reg_request.contact,
                type=2,
            )

        # Update status to approved
        reg_request.status = "APPROVED"
        reg_request.save()

        # Add to 'customer' group so they have basic access
        try:
            django_user.groups.add(Group.objects.get(name="customer"))
        except Group.DoesNotExist:
            pass

        messages.success(
            request,
            f"Registration approved for {reg_request.full_name}. They can now log in.",
        )
    except Exception as e:
        messages.error(request, f"Error approving registration: {str(e)}")

    return redirect("reg_user_list")


@login_required(login_url="login")
def reg_user_reject(request, id):
    """Reject a registration request"""
    if not request.user.is_staff and not request.user.is_superuser:
        messages.error(request, "Access denied!")
        return redirect("home")

    try:
        reg_request = get_object_or_404(EmpTemp, id=id)

        if reg_request.status != "PENDING":
            messages.error(request, "Registration request already processed!")
            return redirect("reg_user_list")

        reg_request.status = "REJECTED"
        reg_request.save()

        messages.success(request, f"Registration rejected for {reg_request.full_name}")
    except Exception as e:
        messages.error(request, f"Error rejecting registration: {str(e)}")

    return redirect("reg_user_list")


# ==================== LOCATION TRACKING ====================
import json
import math


@login_required(login_url="login")
def save_location_update(request):
    """
    API endpoint to receive a single location update from the frontend.
    Accepts POST with JSON body: {latitude, longitude, is_checkin_point}
    Returns JSON {status: 'ok'}.
    """
    if request.method != "POST":
        return JsonResponse({"status": "error", "message": "POST required"}, status=405)

    try:
        data = json.loads(request.body)
        latitude = float(data.get("latitude", 0))
        longitude = float(data.get("longitude", 0))
        is_checkin_point = bool(data.get("is_checkin_point", False))
    except (ValueError, KeyError, json.JSONDecodeError):
        return JsonResponse({"status": "error", "message": "Invalid data"}, status=400)

    # Resolve employee id from current user
    emp_id = ""
    full_name = ""
    try:
        emp = EmpMaster.objects.get(contact=request.user.username)
        emp_id = emp.emp_id
        full_name = emp.full_name or ""
        from .attendance_utils import gps_is_on

        if not gps_is_on(emp):
            return JsonResponse(
                {
                    "status": "error",
                    "message": "GPS tracking is not enabled for your employee profile.",
                },
                status=403,
            )
    except EmpMaster.DoesNotExist:
        pass

    from .models import EmployeeLocationTracking
    from datetime import date

    EmployeeLocationTracking.objects.create(
        user_id=request.user.id,
        emp_id=emp_id,
        full_name=full_name,
        latitude=latitude,
        longitude=longitude,
        session_date=date.today(),
        is_checkin_point=is_checkin_point,
    )

    return JsonResponse({"status": "ok"})


@login_required(login_url="login")
def reverse_geocode_view(request):
    """Return readable address for latitude/longitude (used by location tables)."""
    lat = request.GET.get("lat", "")
    lng = request.GET.get("lng", "")
    from .geocode_utils import reverse_geocode

    return JsonResponse({"address": reverse_geocode(lat, lng)})


@login_required(login_url="login")
def hrms_settings(request):
    """Admin settings: company branding, logo, payslip footer."""
    import os

    from django.conf import settings as django_settings

    from .company_settings import get_company_settings, save_company_settings, get_logo_url

    if not _is_hrms_staff_user(request.user):
        messages.error(request, "Access denied!")
        return redirect("home")

    company = get_company_settings()

    if request.method == "POST":
        payload = {
            "company_name": request.POST.get("company_name", "").strip(),
            "company_legal_name": request.POST.get("company_legal_name", "").strip(),
            "company_tagline": request.POST.get("company_tagline", "").strip(),
            "company_address": request.POST.get("company_address", "").strip(),
            "company_website": request.POST.get("company_website", "").strip(),
            "company_email": request.POST.get("company_email", "").strip(),
            "company_phone": request.POST.get("company_phone", "").strip(),
            "company_gstin": request.POST.get("company_gstin", "").strip(),
            "payslip_footer": request.POST.get("payslip_footer", "").strip(),
        }

        logo_file = request.FILES.get("company_logo")
        if logo_file:
            ext = os.path.splitext(logo_file.name)[1].lower()
            if ext not in (".jpg", ".jpeg", ".png", ".webp", ".gif"):
                messages.error(request, "Logo must be an image file (JPG, PNG, WEBP, GIF).")
                return redirect("hrms_settings")
            dest_dir = os.path.join(django_settings.MEDIA_ROOT, "company")
            os.makedirs(dest_dir, exist_ok=True)
            filename = f"logo{ext}"
            dest_path = os.path.join(dest_dir, filename)
            with open(dest_path, "wb") as handle:
                for chunk in logo_file.chunks():
                    handle.write(chunk)
            payload["logo_media"] = f"company/{filename}"

        save_company_settings(payload)
        messages.success(
            request,
            "Settings saved. Payslips and reports will use the updated company details.",
        )
        return redirect("hrms_settings")

    return render(
        request,
        "accounts/hrms_settings.html",
        {
            "company": company,
            "company_logo_url": get_logo_url(company),
        },
    )


@login_required(login_url="login")
def employee_location_list(request):
    """Super admin / HR staff: list attendance records with location data."""
    if not _is_hrms_staff_user(request.user):
        messages.error(request, "Access denied!")
        return redirect("home")

    from datetime import date as date_cls, timedelta

    date_from = request.GET.get("date_from", "").strip()
    date_to = request.GET.get("date_to", "").strip()
    qs = AttendanceMaster.objects.all().order_by("-att_date", "-id")

    if not date_from and not date_to:
        cutoff = date_cls.today() - timedelta(days=30)
        qs = qs.filter(att_date__gte=cutoff)
    else:
        if date_from:
            qs = qs.filter(att_date__gte=date_from)
        if date_to:
            qs = qs.filter(att_date__lte=date_to)

    records = [
        r
        for r in qs[:200]
        if (r.latitude and r.latitude not in ("0", "0.0"))
        or (r.out_lati and r.out_lati not in ("0", "0.0"))
    ]

    context = {
        "records": records,
        "date_from": date_from,
        "date_to": date_to,
    }
    return render(request, "accounts/employee_location_list.html", context)


@login_required(login_url="login")
def employee_location_map(request, emp_id, session_date):
    """
    Admin/staff-only page to view an employee's movement map for a given session date.
    emp_id      – employee's emp_id string
    session_date – YYYY-MM-DD string
    """
    if not _is_hrms_staff_user(request.user):
        messages.error(request, "Access denied!")
        return redirect("home")

    from .models import EmployeeLocationTracking

    locations = EmployeeLocationTracking.objects.filter(
        emp_id=emp_id, session_date=session_date
    ).order_by("timestamp")

    # Build a JSON-safe list for the template
    location_points = [
        {
            "lat": float(loc.latitude),
            "lng": float(loc.longitude),
            "timestamp": loc.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
            "is_checkin": loc.is_checkin_point,
        }
        for loc in locations
    ]

    from .geocode_utils import enrich_location_points

    location_points = enrich_location_points(location_points)

    # Try to resolve employee name
    try:
        emp = EmpMaster.objects.get(emp_id=emp_id)
        emp_name = emp.full_name or emp_id
    except EmpMaster.DoesNotExist:
        emp_name = emp_id

    context = {
        "emp_id": emp_id,
        "emp_name": emp_name,
        "session_date": session_date,
        "location_points_json": json.dumps(location_points),
        "location_count": len(location_points),
    }
    return render(request, "accounts/employee_location_map.html", context)


# ==================== VISITOR / CLIENT MANAGEMENT ====================


@login_required(login_url="login")
def visitor_add(request):
    """
    Any logged-in employee can add a client-visit record.
    The logged-in user is auto-attached; employees cannot change who added the record.
    """
    import base64
    import uuid
    from django.core.files.base import ContentFile
    from .models import ClientVisitor
    from datetime import date

    # Resolve linked employee (if any)
    own_emp = None
    try:
        own_emp = EmpMaster.objects.get(contact=request.user.username)
    except EmpMaster.DoesNotExist:
        pass

    if request.method == "POST":
        client_name = request.POST.get("client_name", "").strip()
        phone = request.POST.get("phone", "").strip()
        location = request.POST.get("location", "").strip()
        notes = request.POST.get("notes", "").strip()
        visit_date = request.POST.get("visit_date", "") or str(date.today())
        photo_data = request.POST.get("photo_data", "").strip()

        if not client_name:
            messages.error(request, "Client Name is required.")
            return redirect("visitor_add")

        visitor = ClientVisitor(
            user=request.user,
            emp_id=own_emp.emp_id if own_emp else "",
            emp_name=(
                own_emp.full_name
                if own_emp
                else request.user.get_full_name() or request.user.username
            ),
            client_name=client_name,
            phone=phone,
            location=location,
            notes=notes,
            visit_date=visit_date,
        )
        visitor.save()

        # Save base64 camera photo if provided
        if photo_data and photo_data.startswith("data:image/"):
            try:
                header, imgstr = photo_data.split(";base64,", 1)
                ext = header.split("/")[-1].lower()
                if ext not in ("jpeg", "jpg", "png", "webp"):
                    ext = "jpeg"
                filename = f"visitor_{uuid.uuid4().hex}.{ext}"
                visitor.photo.save(
                    filename, ContentFile(base64.b64decode(imgstr)), save=True
                )
            except Exception:
                pass  # Photo is optional; ignore decode errors

        messages.success(request, f"Client '{client_name}' added successfully.")
        return redirect("visitor_list")

    context = {
        "today": date.today().strftime("%Y-%m-%d"),
        "own_emp": own_emp,
    }
    return render(request, "accounts/visitor_add.html", context)


@login_required(login_url="login")
def visitor_list(request):
    """
    Employees see only their own records.
    Admin / staff see all records with search + employee filter.
    """
    from .models import ClientVisitor

    is_admin = request.user.is_staff or request.user.is_superuser
    search = request.GET.get("q", "").strip()
    emp_filter = request.GET.get(
        "emp_filter", ""
    ).strip()  # admin-only filter by emp_name

    if is_admin:
        qs = ClientVisitor.objects.all()
        if emp_filter:
            qs = qs.filter(emp_name=emp_filter)
        if search:
            qs = (
                qs.filter(client_name__icontains=search)
                | qs.filter(emp_name__icontains=search)
                | qs.filter(phone__icontains=search)
            )
        # Distinct employee names for the filter dropdown
        emp_choices = (
            ClientVisitor.objects.values_list("emp_name", flat=True)
            .exclude(emp_name__isnull=True)
            .exclude(emp_name="")
            .distinct()
            .order_by("emp_name")
        )
    else:
        qs = ClientVisitor.objects.filter(user=request.user)
        if search:
            qs = qs.filter(client_name__icontains=search) | qs.filter(
                phone__icontains=search
            )
        emp_choices = []

    context = {
        "visitors": qs.order_by("-created_at"),
        "is_admin": is_admin,
        "search": search,
        "emp_filter": emp_filter,
        "emp_choices": emp_choices,
    }
    return render(request, "accounts/visitor_list.html", context)


@login_required(login_url="login")
def visitor_view(request, id):
    """Read-only detail view for a visitor record."""
    from .models import ClientVisitor

    visitor = get_object_or_404(ClientVisitor, id=id)
    is_admin = request.user.is_staff or request.user.is_superuser

    if not is_admin and visitor.user != request.user:
        messages.error(request, "Access denied.")
        return redirect("visitor_list")

    return render(
        request,
        "accounts/visitor_view.html",
        {"visitor": visitor, "is_admin": is_admin},
    )


@login_required(login_url="login")
def visitor_edit(request, id):
    """
    Edit an existing visitor record.
    Employees can only edit their own. Admins can edit any.
    """
    import base64
    import uuid
    from django.core.files.base import ContentFile
    from .models import ClientVisitor
    from datetime import date

    visitor = get_object_or_404(ClientVisitor, id=id)
    is_admin = request.user.is_staff or request.user.is_superuser

    if not is_admin and visitor.user != request.user:
        messages.error(request, "You are not allowed to edit this record.")
        return redirect("visitor_list")

    if request.method == "POST":
        client_name = request.POST.get("client_name", "").strip()
        phone = request.POST.get("phone", "").strip()
        location = request.POST.get("location", "").strip()
        notes = request.POST.get("notes", "").strip()
        visit_date = request.POST.get("visit_date", "").strip() or str(date.today())
        photo_data = request.POST.get("photo_data", "").strip()

        if not client_name:
            messages.error(request, "Client Name is required.")
            return redirect("visitor_edit", id=id)

        visitor.client_name = client_name
        visitor.phone = phone
        visitor.location = location
        visitor.notes = notes
        visitor.visit_date = visit_date
        visitor.save()

        # Save new camera photo if captured
        if photo_data and photo_data.startswith("data:image/"):
            try:
                header, imgstr = photo_data.split(";base64,", 1)
                ext = header.split("/")[-1].lower()
                if ext not in ("jpeg", "jpg", "png", "webp"):
                    ext = "jpeg"
                filename = f"visitor_{uuid.uuid4().hex}.{ext}"
                # Delete old photo file before saving new one
                if visitor.photo:
                    visitor.photo.delete(save=False)
                visitor.photo.save(
                    filename, ContentFile(base64.b64decode(imgstr)), save=True
                )
            except Exception:
                pass  # Photo is optional; ignore decode errors

        messages.success(request, f"Visitor record for '{client_name}' updated.")
        return redirect("visitor_list")

    context = {
        "visitor": visitor,
        "today": date.today().strftime("%Y-%m-%d"),
    }
    return render(request, "accounts/visitor_edit.html", context)


@login_required(login_url="login")
def visitor_delete(request, id):
    """
    Employees can only delete their own records.
    Admins can delete any record.
    """
    from .models import ClientVisitor

    visitor = get_object_or_404(ClientVisitor, id=id)
    is_admin = request.user.is_staff or request.user.is_superuser

    if not is_admin and visitor.user != request.user:
        messages.error(request, "You are not allowed to delete this record.")
        return redirect("visitor_list")

    client_name = visitor.client_name
    visitor.delete()
    messages.success(request, f"Visitor record for '{client_name}' deleted.")
    return redirect("visitor_list")
