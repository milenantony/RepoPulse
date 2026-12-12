import logging
from contextlib import contextmanager
from uuid import UUID

from celery import shared_task
from django.db import connection, transaction
from django.utils import timezone

from .models import AnalysisJob

logger = logging.getLogger(__name__)


def enqueue_analysis(job_id, attempt):
    try:
        run_analysis.apply_async(args=[str(job_id), attempt], retry=False)
    except Exception:
        AnalysisJob.objects.filter(pk=job_id, attempt=attempt, status=AnalysisJob.Status.QUEUED).update(
            status=AnalysisJob.Status.FAILED,
            stage="broker_unavailable",
            error="The analysis queue is unavailable. Retry once it is running.",
            updated_at=timezone.now(),
        )


@contextmanager
def analysis_lock(job_id):
    # A PostgreSQL session lock is released when a worker process disconnects.
    if connection.vendor != "postgresql":
        yield True
        return
    lock_key = int.from_bytes(UUID(str(job_id)).bytes[:8], "big", signed=True)
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_try_advisory_lock(%s)", [lock_key])
        acquired = cursor.fetchone()[0]
    try:
        yield acquired
    finally:
        if acquired:
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_advisory_unlock(%s)", [lock_key])


@shared_task(bind=True, ignore_result=True, acks_late=True, reject_on_worker_lost=True, max_retries=None)
def run_analysis(self, job_id, attempt=0, resume=False):
    redelivered = resume or (self.request.delivery_info or {}).get("redelivered", False)
    with analysis_lock(job_id) as acquired:
        if acquired:
            execute_analysis(job_id, attempt, redelivered)
        else:
            # Another delivery can still be releasing the lock after changing job status.
            raise self.retry(countdown=5, args=(job_id, attempt), kwargs={"resume": redelivered})


def execute_analysis(job_id, attempt, redelivered):
    eligible = [AnalysisJob.Status.QUEUED]
    if redelivered and connection.vendor == "postgresql":
        eligible.append(AnalysisJob.Status.RUNNING)
    claimed = AnalysisJob.objects.filter(pk=job_id, attempt=attempt, status__in=eligible).update(
        status=AnalysisJob.Status.RUNNING,
        stage="starting",
        report={},
        error="",
        updated_at=timezone.now(),
    )
    if not claimed:
        return
    job = AnalysisJob.objects.select_related("repository").get(pk=job_id)
    run_workflow(job)
    job.save(update_fields=["status", "stage", "progress", "error", "updated_at"])


def run_workflow(job, stage_writer=None):
    from .github_mcp import CollectionError
    from .provider_errors import is_rate_limited

    try:
        from .workflow import AnalysisFlow

        AnalysisFlow(job, stage_writer=stage_writer).kickoff()
    except CollectionError as error:
        job.error = str(error)
    except Exception as error:
        logger.warning("Analysis %s stopped in %s (%s).", job.pk, job.stage, type(error).__name__)
        if is_rate_limited(error):
            job.error = "GitHub rate limit reached. Retry after the limit resets."
        else:
            job.error = ("The analysis stopped before finishing. Retry to resume saved stages."
                         if stage_writer is None else "The analysis stopped before finishing. Start a new guest run to try again.")

    if not job.metrics:
        job.status = AnalysisJob.Status.FAILED
    elif job.error or any(not item["available"] for item in job.snapshot["coverage"].values()):
        job.status = AnalysisJob.Status.PARTIAL
    else:
        job.status = AnalysisJob.Status.COMPLETED
    job.stage = job.status
    if job.metrics:
        job.progress = 100


def queue_after_commit(job_id, attempt=0):
    transaction.on_commit(lambda: enqueue_analysis(job_id, attempt))
