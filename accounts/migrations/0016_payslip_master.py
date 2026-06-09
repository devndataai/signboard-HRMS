from django.db import migrations, models


def create_payslip_master_table(apps, schema_editor):
    connection = schema_editor.connection
    if "payslip_master" in connection.introspection.table_names():
        return
    with connection.cursor() as cursor:
        cursor.execute(
            """
            CREATE TABLE payslip_master (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                emp_id VARCHAR(255) NOT NULL,
                full_name VARCHAR(255),
                month INTEGER NOT NULL,
                year INTEGER NOT NULL,
                total_days INTEGER DEFAULT 0,
                days_paid INTEGER DEFAULT 0,
                lop_days INTEGER DEFAULT 0,
                basic_salary DECIMAL(12, 2) DEFAULT 0,
                gross_salary DECIMAL(12, 2) DEFAULT 0,
                total_deductions DECIMAL(12, 2) DEFAULT 0,
                net_salary DECIMAL(12, 2) DEFAULT 0,
                salary_rows_json TEXT,
                status VARCHAR(20) DEFAULT 'saved',
                created_date DATETIME,
                updated_date DATETIME,
                UNIQUE (emp_id, month, year)
            )
            """
        )


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0015_emp_gps_default_on"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.CreateModel(
                    name="PayslipMaster",
                    fields=[
                        ("id", models.AutoField(primary_key=True, serialize=False)),
                        ("emp_id", models.CharField(max_length=255)),
                        (
                            "full_name",
                            models.CharField(blank=True, max_length=255, null=True),
                        ),
                        ("month", models.IntegerField()),
                        ("year", models.IntegerField()),
                        ("total_days", models.IntegerField(default=0)),
                        ("days_paid", models.IntegerField(default=0)),
                        ("lop_days", models.IntegerField(default=0)),
                        (
                            "basic_salary",
                            models.DecimalField(
                                blank=True,
                                decimal_places=2,
                                default=0,
                                max_digits=12,
                                null=True,
                            ),
                        ),
                        (
                            "gross_salary",
                            models.DecimalField(
                                blank=True,
                                decimal_places=2,
                                default=0,
                                max_digits=12,
                                null=True,
                            ),
                        ),
                        (
                            "total_deductions",
                            models.DecimalField(
                                blank=True,
                                decimal_places=2,
                                default=0,
                                max_digits=12,
                                null=True,
                            ),
                        ),
                        (
                            "net_salary",
                            models.DecimalField(
                                blank=True,
                                decimal_places=2,
                                default=0,
                                max_digits=12,
                                null=True,
                            ),
                        ),
                        ("salary_rows_json", models.TextField(blank=True, null=True)),
                        (
                            "status",
                            models.CharField(
                                blank=True, default="saved", max_length=20, null=True
                            ),
                        ),
                        (
                            "created_date",
                            models.DateTimeField(auto_now_add=True, null=True),
                        ),
                        (
                            "updated_date",
                            models.DateTimeField(auto_now=True, null=True),
                        ),
                    ],
                    options={
                        "db_table": "payslip_master",
                        "managed": False,
                        "unique_together": {("emp_id", "month", "year")},
                    },
                ),
            ],
            database_operations=[
                migrations.RunPython(create_payslip_master_table, migrations.RunPython.noop),
            ],
        ),
    ]
