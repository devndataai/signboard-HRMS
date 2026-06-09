from .company_settings import get_company_settings, get_logo_url
from .models import Users, EmpMaster


def user_approval_status(request):
    user_approved = False
    user_is_employee = False

    if request.user.is_authenticated:
        if request.user.is_staff or request.user.is_superuser:
            user_approved = True
            user_is_employee = True
        else:
            # Approved if exists in legacy Users table
            try:
                Users.objects.get(contact=request.user.username)
                user_approved = True
            except Users.DoesNotExist:
                user_approved = False

            # Employee if: (a) in django 'employee' group  OR  (b) contact exists in EmpMaster
            if request.user.groups.filter(name="employee").exists():
                user_is_employee = True
            else:
                try:
                    EmpMaster.objects.get(contact=request.user.username)
                    user_is_employee = True
                except EmpMaster.DoesNotExist:
                    user_is_employee = False

    hrms_emp_gps_tracking = "ON"
    hrms_emp_allowed_ip = ""
    hrms_emp_self_attendance = "OFF"
    hrms_current_emp = None

    if request.user.is_authenticated:
        try:
            emp = EmpMaster.objects.get(contact=request.user.username)
            hrms_current_emp = emp
            hrms_emp_gps_tracking = (emp.gps_tracking or "ON").upper()
            hrms_emp_allowed_ip = emp.allowed_ip or ""
            hrms_emp_self_attendance = (emp.self_attendance or "OFF").upper()
        except EmpMaster.DoesNotExist:
            pass

    company = get_company_settings()

    return {
        "user_approved": user_approved,
        "user_is_employee": user_is_employee,
        "hrms_emp_gps_tracking": hrms_emp_gps_tracking,
        "hrms_emp_allowed_ip": hrms_emp_allowed_ip,
        "hrms_emp_self_attendance": hrms_emp_self_attendance,
        "hrms_current_emp": hrms_current_emp,
        "company_name": company.get("company_name", ""),
        "company_legal_name": company.get("company_legal_name", ""),
        "company_tagline": company.get("company_tagline", ""),
        "company_address": company.get("company_address", ""),
        "company_website": company.get("company_website", ""),
        "company_email": company.get("company_email", ""),
        "company_phone": company.get("company_phone", ""),
        "company_gstin": company.get("company_gstin", ""),
        "company_logo": company.get("logo_static", "img/indataai-logo.png"),
        "company_logo_url": get_logo_url(company),
        "payslip_footer_note": company.get(
            "payslip_footer",
            "This is a computer generated payslip and does not require signature",
        ),
    }
