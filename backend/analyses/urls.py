from django.urls import path

from .views import (
    AnalysisDetailView, AnalysisListCreateView, AnalysisResultsView,
    AnalysisReportView, AnalysisRetryView, AnalysisStatusView,
    AnalysisDiffView, AnalysisEvidenceView, AnalysisHistoryView, AnalysisReadinessView,
    AnalysisChecklistView, AnalysisTrendsView,
    AnalysisRepositoryDeleteView,
)

urlpatterns = [
    path("", AnalysisListCreateView.as_view(), name="analysis-list"),
    path("repository/", AnalysisRepositoryDeleteView.as_view(), name="analysis-repository-delete"),
    path("<uuid:pk>/", AnalysisDetailView.as_view(), name="analysis-detail"),
    path("<uuid:pk>/status/", AnalysisStatusView.as_view(), name="analysis-status"),
    path("<uuid:pk>/results/", AnalysisResultsView.as_view(), name="analysis-results"),
    path("<uuid:pk>/retry/", AnalysisRetryView.as_view(), name="analysis-retry"),
    path("<uuid:pk>/report/", AnalysisReportView.as_view(), name="analysis-report"),
    path("<uuid:pk>/readiness/", AnalysisReadinessView.as_view(), name="analysis-readiness"),
    path("<uuid:pk>/evidence/", AnalysisEvidenceView.as_view(), name="analysis-evidence"),
    path("<uuid:pk>/history/", AnalysisHistoryView.as_view(), name="analysis-history"),
    path("<uuid:pk>/diff/", AnalysisDiffView.as_view(), name="analysis-diff"),
    path("<uuid:pk>/checklist/", AnalysisChecklistView.as_view(), name="analysis-checklist"),
    path("<uuid:pk>/trends/", AnalysisTrendsView.as_view(), name="analysis-trends"),
]
