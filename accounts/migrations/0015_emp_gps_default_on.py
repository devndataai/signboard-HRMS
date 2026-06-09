from django.db import migrations, models


def set_gps_on_all_employees(apps, schema_editor):
    with schema_editor.connection.cursor() as cursor:
        cursor.execute(
            """
            UPDATE emp_master
            SET gps_tracking = 'ON'
            WHERE gps_tracking IS NULL
               OR gps_tracking = ''
               OR gps_tracking = 'OFF'
            """
        )


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0014_emp_attendance_options"),
    ]

    operations = [
        migrations.RunPython(set_gps_on_all_employees, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="empmaster",
            name="gps_tracking",
            field=models.CharField(
                blank=True, default="ON", max_length=10, null=True
            ),
        ),
        migrations.AlterField(
            model_name="empmaster",
            name="self_attendance",
            field=models.CharField(
                blank=True, default="OFF", max_length=10, null=True
            ),
        ),
    ]
