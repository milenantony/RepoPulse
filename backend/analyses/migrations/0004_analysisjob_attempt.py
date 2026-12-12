from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("analyses", "0003_analysisjob_report")]

    operations = [
        migrations.AddField(
            model_name="analysisjob",
            name="attempt",
            field=models.PositiveIntegerField(default=0),
        ),
    ]
