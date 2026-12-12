from uuid import UUID

from django.http import HttpResponse
from django.db import transaction
from django.db.models import F, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.negotiation import BaseContentNegotiation
from rest_framework.pagination import LimitOffsetPagination
from rest_framework.renderers import JSONRenderer
from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .contributions import CHECKLIST_ACTIONS, contribution_checklist
from .models import AnalysisJob
from .pdf_report import render_pdf
from .reporting import HTML_REPORT_CSP, build_report, readiness_report, recommendation_source, render_report
from .serializers import AnalysisJobSerializer
from .snapshots import DIFF_SECTIONS, compare_snapshots, evidence_rows, section_available, trend_points
from .tasks import queue_after_commit


TERMINAL_STATUSES = (AnalysisJob.Status.COMPLETED, AnalysisJob.Status.PARTIAL)


class OwnedAnalyses:
    permission_classes = [IsAuthenticated]
    serializer_class = AnalysisJobSerializer

    def get_queryset(self):
        return AnalysisJob.objects.filter(
            requester=self.request.user
        ).select_related("repository")


class AnalysisListCreateView(OwnedAnalyses, generics.ListCreateAPIView):
    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)
        serializer.instance.refresh_from_db()
        return Response(serializer.data, status=status.HTTP_202_ACCEPTED)

    def perform_create(self, serializer):
        job = serializer.save(requester=self.request.user, status=AnalysisJob.Status.QUEUED, stage="queued")
        queue_after_commit(job.pk)


class AnalysisDetailView(OwnedAnalyses, generics.RetrieveAPIView):
    pass


class AnalysisRepositoryDeleteView(OwnedAnalyses, generics.GenericAPIView):
    @transaction.atomic
    def delete(self, request, *args, **kwargs):
        if not isinstance(request.data, dict):
            return Response({"detail": "Supply a repository URL and its saved analysis IDs."}, status=400)
        serializer = self.get_serializer(data={"repository_url": request.data.get("repository_url")})
        serializer.is_valid(raise_exception=True)
        ids = request.data.get("analysis_ids")
        if not isinstance(ids, list) or not ids or any(not isinstance(value, str) for value in ids):
            return Response({"detail": "Supply the saved analysis IDs you confirmed."}, status=400)

        _, owner, name = serializer.validated_data["repository_url"].rsplit("/", 2)
        repository_jobs = self.get_queryset().filter(repository__owner=owner, repository__name=name)
        jobs = list(repository_jobs.select_for_update(of=("self",)).order_by("pk").values_list("pk", "status"))
        if not jobs:
            return Response({"detail": "No saved analyses were found for this repository."}, status=404)
        if {str(pk) for pk, _ in jobs} != set(ids):
            return Response({"detail": "The saved runs changed. Refresh and review them before deleting."}, status=409)
        if any(stage in {AnalysisJob.Status.QUEUED, AnalysisJob.Status.RUNNING} for _, stage in jobs):
            return Response({"detail": "Wait for the active runs to finish before deleting this repository."}, status=409)

        repository_jobs.filter(pk__in=[pk for pk, _ in jobs]).delete()
        return Response(status=204)


class AnalysisStatusView(OwnedAnalyses, generics.RetrieveAPIView):
    def retrieve(self, request, *args, **kwargs):
        job = self.get_object()
        return Response({
            "id": job.pk, "status": job.status, "stage": job.stage, "progress": job.progress,
            "error": job.error, "updated_at": job.updated_at,
        })


class AnalysisResultsView(OwnedAnalyses, generics.RetrieveAPIView):
    def retrieve(self, request, *args, **kwargs):
        job = self.get_object()
        return Response({"snapshot": job.snapshot, "metrics": job.metrics, "findings": job.findings})


class AnalysisReadinessView(OwnedAnalyses, generics.RetrieveAPIView):
    def retrieve(self, request, *args, **kwargs):
        job = self.get_object()
        if job.status not in TERMINAL_STATUSES or not job.snapshot:
            return Response({"detail": "Contribution readiness is unavailable."}, status=409)
        return Response(readiness_report(job))


class AnalysisEvidenceView(OwnedAnalyses, generics.RetrieveAPIView):
    def retrieve(self, request, *args, **kwargs):
        job = self.get_object()
        if not job.snapshot:
            return Response({"detail": "Evidence is unavailable."}, status=409)
        section = request.query_params.get("section")
        if section is not None and section not in DIFF_SECTIONS:
            return Response({"detail": "Unknown evidence section."}, status=400)
        sections = (section,) if section else DIFF_SECTIONS
        evidence_id = request.query_params.get("id")
        if evidence_id is not None:
            for name in sections:
                for row in evidence_rows(job.snapshot, name):
                    if row["id"] == evidence_id:
                        return Response({"section": name, "record": row})
            return Response({"detail": "Evidence record not found."}, status=404)
        return Response({
            "as_of": job.snapshot.get("collected_at"),
            "sections": {
                name: {
                    "coverage": job.snapshot.get("coverage", {}).get(
                        name, {"available": section_available(job.snapshot, name)}
                    ),
                    "records": evidence_rows(job.snapshot, name),
                }
                for name in sections
            },
        })


class AnalysisChecklistView(OwnedAnalyses, generics.GenericAPIView):
    def get(self, request, *args, **kwargs):
        job = self.get_object()
        if job.status not in TERMINAL_STATUSES or not job.snapshot:
            return Response({"detail": "Contribution checklist is unavailable."}, status=409)
        return Response(contribution_checklist(job))

    def put(self, request, *args, **kwargs):
        job = self.get_object()
        if job.status not in TERMINAL_STATUSES or not job.snapshot:
            return Response({"detail": "Contribution checklist is unavailable."}, status=409)
        item = request.data.get("item") if isinstance(request.data, dict) else None
        completed = request.data.get("completed") if isinstance(request.data, dict) else None
        if not isinstance(item, str) or item not in CHECKLIST_ACTIONS or type(completed) is not bool:
            return Response({"detail": "Supply a checklist item and a Boolean completed value."}, status=400)
        if completed:
            job.checklist_completions.get_or_create(item=item)
        else:
            job.checklist_completions.filter(item=item).delete()
        return Response({"item": item, "completed": completed})


class AnalysisTrendsView(OwnedAnalyses, generics.RetrieveAPIView):
    def retrieve(self, request, *args, **kwargs):
        job = self.get_object()
        latest = list(
            self.get_queryset().filter(repository_id=job.repository_id, status__in=TERMINAL_STATUSES)
            .exclude(metrics={}).order_by("-metrics__as_of", "-created_at", "-id")[:30]
        )
        return Response({"repository": job.repository.url, "points": trend_points(reversed(latest))})


class HistoryPagination(LimitOffsetPagination):
    default_limit = 20
    max_limit = 100


class AnalysisHistoryView(OwnedAnalyses, generics.ListAPIView):
    pagination_class = HistoryPagination

    def list(self, request, *args, **kwargs):
        job = self.get_object()
        jobs = self.get_queryset().filter(repository_id=job.repository_id)
        return self.get_paginated_response(self.get_serializer(self.paginate_queryset(jobs), many=True).data)


class AnalysisDiffView(OwnedAnalyses, generics.RetrieveAPIView):
    def retrieve(self, request, *args, **kwargs):
        job = self.get_object()
        if job.status not in TERMINAL_STATUSES or not job.snapshot:
            return Response({"detail": "A terminal analysis with a snapshot is required."}, status=409)
        candidates = self.get_queryset().filter(repository_id=job.repository_id).filter(
            Q(created_at__lt=job.created_at) | Q(created_at=job.created_at, pk__lt=job.pk)
        )
        requested = request.query_params.get("base")
        if requested is not None:
            try:
                base_id = UUID(requested)
            except ValueError:
                return Response({"detail": "The base must be an analysis UUID."}, status=400)
            base = get_object_or_404(candidates, pk=base_id)
        else:
            base = candidates.filter(status__in=TERMINAL_STATUSES).exclude(snapshot={}).first()
        if base is None or base.status not in TERMINAL_STATUSES or not base.snapshot:
            return Response({"detail": "An earlier terminal snapshot is required."}, status=409)
        return Response({
            "base": {"id": base.pk, "as_of": base.snapshot.get("collected_at"), "mode": base.mode},
            "target": {"id": job.pk, "as_of": job.snapshot.get("collected_at"), "mode": job.mode},
            "sections": compare_snapshots(base.snapshot, job.snapshot),
        })


class AnalysisRetryView(OwnedAnalyses, generics.GenericAPIView):
    def post(self, request, *args, **kwargs):
        job = self.get_object()
        changed = self.get_queryset().filter(
            pk=job.pk,
            attempt=job.attempt,
            status__in=[AnalysisJob.Status.PENDING, AnalysisJob.Status.FAILED, AnalysisJob.Status.PARTIAL],
        ).update(
            status=AnalysisJob.Status.QUEUED, stage="queued", error="",
            attempt=F("attempt") + 1, updated_at=timezone.now(),
        )
        if not changed:
            return Response({"detail": "This analysis cannot be retried now."}, status=status.HTTP_409_CONFLICT)
        queue_after_commit(job.pk, job.attempt + 1)
        job.refresh_from_db()
        return Response(self.get_serializer(job).data, status=status.HTTP_202_ACCEPTED)


class ReportNegotiation(BaseContentNegotiation):
    def select_renderer(self, request, renderers, format_suffix=None):
        # The output query parameter selects the representation. Errors use JSON.
        return renderers[0], renderers[0].media_type


class ReportJSONRenderer(JSONRenderer):
    def get_indent(self, accepted_media_type, renderer_context):
        return super().get_indent(accepted_media_type, renderer_context) or 2


class AnalysisReportView(OwnedAnalyses, generics.RetrieveAPIView):
    content_negotiation_class = ReportNegotiation
    renderer_classes = [ReportJSONRenderer]

    def retrieve(self, request, *args, **kwargs):
        job = self.get_object()
        output = request.query_params.get("output", "json")
        mime_types = {"md": "text/markdown", "html": "text/html", "pdf": "application/pdf"}
        if output not in {"json", *mime_types}:
            return Response({"detail": "Supported report outputs are json, md, html and pdf."}, status=400)
        if job.status not in TERMINAL_STATUSES or not job.metrics:
            return Response({"detail": "A report is unavailable for this analysis."}, status=409)
        report = job.report or build_report(job, "legacy")
        if "contribution_readiness" not in report:
            report = {**report, "contribution_readiness": readiness_report(job)}
        if "recommendation_source" not in report:
            report = {**report, "recommendation_source": recommendation_source(report.get("source"))}
        if output == "json":
            response = Response(report)
            response["Cache-Control"] = "private, no-store"
            return response
        if output == "pdf":
            response = HttpResponse(render_pdf(report), content_type=mime_types[output])
            response["Content-Disposition"] = f'attachment; filename="repopulse-{job.pk}.pdf"'
            response["Cache-Control"] = "private, no-store"
            return response
        response = HttpResponse(render_report(report, output), content_type=f"{mime_types[output]}; charset=utf-8")
        response["Cache-Control"] = "private, no-store"
        if output == "html":
            response["Content-Security-Policy"] = HTML_REPORT_CSP
        return response
