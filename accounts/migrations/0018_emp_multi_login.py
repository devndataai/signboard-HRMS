from django.db import migrations, models


def add_multi_login_column(apps, schema_editor):
    connection = schema_editor.connection
    table = "emp_master"
    existing = {
        col.name
        for col in connection.introspection.get_table_description(
            connection.cursor(), table
        )
    }
    if "multi_login" not in existing:
        with connection.cursor() as cursor:
            cursor.execute(
                "ALTER TABLE emp_master ADD COLUMN multi_login VARCHAR(10) DEFAULT 'OFF'"
            )


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0017_emp_late_fee_auto"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.AddField(
                    model_name="empmaster",
                    name="multi_login",
                    field=models.CharField(
                        blank=True, default="OFF", max_length=10, null=True
                    ),
                ),
            ],
            database_operations=[
                migrations.RunPython(add_multi_login_column, migrations.RunPython.noop),
            ],
        ),
    ]
