from django.db import migrations, models


def add_late_fee_auto_column(apps, schema_editor):
    connection = schema_editor.connection
    table = "emp_master"
    existing = {
        col.name
        for col in connection.introspection.get_table_description(
            connection.cursor(), table
        )
    }
    if "late_fee_auto" not in existing:
        with connection.cursor() as cursor:
            cursor.execute(
                "ALTER TABLE emp_master ADD COLUMN late_fee_auto VARCHAR(10) DEFAULT 'OFF'"
            )


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0016_payslip_master"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.AddField(
                    model_name="empmaster",
                    name="late_fee_auto",
                    field=models.CharField(
                        blank=True, default="OFF", max_length=10, null=True
                    ),
                ),
            ],
            database_operations=[
                migrations.RunPython(
                    add_late_fee_auto_column, migrations.RunPython.noop
                ),
            ],
        ),
    ]
