from django.db import migrations, models


def add_emp_columns(apps, schema_editor):
    connection = schema_editor.connection
    table = "emp_master"
    columns = [
        ("gps_tracking", "VARCHAR(10) DEFAULT 'OFF'"),
        ("allowed_ip", "VARCHAR(100) DEFAULT ''"),
        ("self_attendance", "VARCHAR(10) DEFAULT 'OFF'"),
    ]
    existing = {
        col.name
        for col in connection.introspection.get_table_description(
            connection.cursor(), table
        )
    }
    with connection.cursor() as cursor:
        for name, definition in columns:
            if name not in existing:
                cursor.execute(
                    f"ALTER TABLE {table} ADD COLUMN {name} {definition}"
                )


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0013_auto_20260326_1216"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.AddField(
                    model_name="empmaster",
                    name="gps_tracking",
                    field=models.CharField(
                        blank=True, default="OFF", max_length=10, null=True
                    ),
                ),
                migrations.AddField(
                    model_name="empmaster",
                    name="allowed_ip",
                    field=models.CharField(
                        blank=True, default="", max_length=100, null=True
                    ),
                ),
                migrations.AddField(
                    model_name="empmaster",
                    name="self_attendance",
                    field=models.CharField(
                        blank=True, default="OFF", max_length=10, null=True
                    ),
                ),
            ],
            database_operations=[
                migrations.RunPython(add_emp_columns, migrations.RunPython.noop),
            ],
        ),
    ]
