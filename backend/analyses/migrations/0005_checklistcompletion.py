from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [("analyses", "0004_analysisjob_attempt")]

    operations = [
        migrations.CreateModel(
            name="ChecklistCompletion",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("item", models.CharField(max_length=40)),
                ("analysis", models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE, related_name="checklist_completions",
                    to="analyses.analysisjob",
                )),
            ],
            options={
                "constraints": [
                    models.UniqueConstraint(
                        fields=("analysis", "item"), name="unique_analysis_checklist_item",
                    ),
                ],
            },
        ),
    ]
