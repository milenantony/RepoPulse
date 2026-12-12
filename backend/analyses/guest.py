import json
from queue import Empty, Queue
from threading import BoundedSemaphore, Event, Thread

from django.http import JsonResponse, StreamingHttpResponse
from django.middleware.csrf import get_token
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods
from rest_framework import serializers

from repositories.models import Repository

from .models import AnalysisJob
from .serializers import AnalysisJobSerializer
from .tasks import run_workflow


guest_slots = BoundedSemaphore(2)


@never_cache
@csrf_protect
@require_http_methods(["GET", "POST"])
def guest_analysis(request):
    if request.method == "GET":
        return JsonResponse({"csrfToken": get_token(request)})
    try:
        data = json.loads(request.body)
    except (UnicodeDecodeError, ValueError):
        return JsonResponse({"detail": "Send valid analysis data."}, status=400)
    serializer = AnalysisJobSerializer(data=data)
    try:
        serializer.is_valid(raise_exception=True)
    except serializers.ValidationError:
        return JsonResponse(serializer.errors, status=400)

    _, owner, name = serializer.validated_data["repository_url"].rsplit("/", 2)
    job = AnalysisJob(repository=Repository(owner=owner, name=name),
                      mode=serializer.validated_data.get("mode", AnalysisJob.Mode.STANDARD))
    response = StreamingHttpResponse(guest_events(job), content_type="application/x-ndjson; charset=utf-8")
    response["X-Accel-Buffering"] = "no"
    return response


def guest_events(job):
    def line(event):
        return json.dumps(event, ensure_ascii=False) + "\n"

    if not guest_slots.acquire(blocking=False):
        yield line({"type": "result", "status": "failed", "error": "Guest analyses are busy. Try again shortly."})
        return
    stopped = Event()
    events = Queue()

    def progress(stage, percent):
        if not stopped.is_set():
            events.put({"type": "progress", "stage": stage, "progress": percent})

    def worker():
        try:
            run_workflow(job, stage_writer=progress)
            if not stopped.is_set():
                events.put({"type": "result", "status": job.status, "report": job.report, "error": job.error})
        except Exception:
            events.put({"type": "result", "status": "failed", "error": "The guest analysis could not finish."})
        finally:
            guest_slots.release()

    thread = Thread(target=worker, name="repopulse-guest", daemon=True)
    try:
        thread.start()
    except RuntimeError:
        guest_slots.release()
        yield line({"type": "result", "status": "failed", "error": "The guest analysis could not start."})
        return
    try:
        yield line({"type": "progress", "stage": "starting", "progress": 0})
        while True:
            try:
                event = events.get(timeout=8)
            except Empty:
                yield line({"type": "heartbeat"})
                continue
            yield line(event)
            if event["type"] == "result":
                return
    finally:
        stopped.set()
