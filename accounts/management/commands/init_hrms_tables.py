"""
Create SQLite tables for unmanaged HRMS models (emp_master, users, etc.).

Django migrations for models with managed=False only update migration state;
they do not create physical tables. Run after migrate:

    python manage.py migrate
    python manage.py init_hrms_tables
"""

from django.core.management.base import BaseCommand
from django.db import connection

from accounts import models as accounts_models


UNMANAGED_MODELS = [
    accounts_models.AttendanceMaster,
    accounts_models.AttendanceReq,
    accounts_models.DeptMaster,
    accounts_models.DesigMaster,
    accounts_models.EmpItemMaster,
    accounts_models.PayslipMaster,
    accounts_models.EmpMaster,
    accounts_models.EmpTemp,
    accounts_models.Events,
    accounts_models.HolidayMaster,
    accounts_models.LeaveMaster,
    accounts_models.LeaveRequest,
    accounts_models.LogoMaster,
    accounts_models.SystemSettings,
    accounts_models.TitleMaster,
    accounts_models.Users,
]


class Command(BaseCommand):
    help = "Create missing SQLite tables for unmanaged HRMS models."

    def handle(self, *args, **options):
        existing = set(connection.introspection.table_names())
        created = []
        skipped = []

        with connection.schema_editor() as schema_editor:
            for model in UNMANAGED_MODELS:
                table = model._meta.db_table
                if table in existing:
                    skipped.append(table)
                    continue
                schema_editor.create_model(model)
                created.append(table)
                existing.add(table)

        if created:
            self.stdout.write(
                self.style.SUCCESS(
                    f"Created {len(created)} table(s): {', '.join(created)}"
                )
            )
        if skipped:
            self.stdout.write(
                f"Already present ({len(skipped)}): {', '.join(skipped)}"
            )
        if not created and not skipped:
            self.stdout.write(self.style.WARNING("No tables to create."))
