import uuid

from django.conf import settings
from django.db import models


class AnalysisJob(models.Model):
    class Mode(models.TextChoices):
        QUICK = "quick", "Quick"
        STANDARD = "standard", "Standard"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        QUEUED = "queued", "Queued"
        RUNNING = "running", "Running"
        COMPLETED = "completed", "Completed"
        PARTIAL = "partial", "Partial"
        FAILED = "failed", "Failed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    repository = models.ForeignKey(
        "repositories.Repository",
        on_delete=models.PROTECT,
        related_name="analyses",
    )
    requester = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="analysis_jobs",
    )
    mode = models.CharField(max_length=10, choices=Mode.choices, default=Mode.STANDARD)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    stage = models.CharField(max_length=40, default="pending")
    progress = models.PositiveSmallIntegerField(default=0)
    error = models.CharField(max_length=250, blank=True, default="")
    attempt = models.PositiveIntegerField(default=0)
    snapshot = models.JSONField(default=dict, blank=True)
    metrics = models.JSONField(default=dict, blank=True)
    findings = models.JSONField(default=dict, blank=True)
    report = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]


class ChecklistCompletion(models.Model):
    analysis = models.ForeignKey(AnalysisJob, on_delete=models.CASCADE, related_name="checklist_completions")
    item = models.CharField(max_length=40)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["analysis", "item"], name="unique_analysis_checklist_item"),
        ]
