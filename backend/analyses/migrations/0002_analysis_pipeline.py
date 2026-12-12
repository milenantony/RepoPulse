from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("analyses", "0001_initial")]
    operations = [
        migrations.AlterField(
            model_name="analysisjob",
            name="status",
            field=models.CharField(
                choices=[
                    ("pending", "Pending"), ("queued", "Queued"),
                    ("running", "Running"), ("completed", "Completed"),
                    ("partial", "Partial"), ("failed", "Failed"),
                ],
                default="pending",
                max_length=20,
            ),
        ),
        *[
            migrations.AddField(
                model_name="analysisjob",
                name=name,
                field=models.JSONField(default=dict, blank=True),
            )
            for name in ("snapshot", "metrics", "findings")
        ],
        migrations.AddField(
            model_name="analysisjob", name="stage",
            field=models.CharField(max_length=40, default="pending"),
        ),
        migrations.AddField(
            model_name="analysisjob", name="progress",
            field=models.PositiveSmallIntegerField(default=0),
        ),
        migrations.AddField(
            model_name="analysisjob", name="error",
            field=models.CharField(max_length=250, blank=True, default=""),
        ),
        migrations.AddField(
            model_name="analysisjob", name="updated_at",
            field=models.DateTimeField(auto_now=True),
        ),
    ]
