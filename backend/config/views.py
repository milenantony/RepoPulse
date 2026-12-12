from django.http import JsonResponse
from django.contrib.auth import login
from django.contrib.auth.forms import UserCreationForm
from django.shortcuts import get_object_or_404, redirect, render
from django.middleware.csrf import get_token
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_safe

from analyses.models import AnalysisJob


@require_safe
def health(request):
    return JsonResponse({"status": "ok"})


@never_cache
@require_safe
def workspace(request):
    return render(request, "workspace.html")


@never_cache
@require_safe
def analysis_entry(request):
    return redirect("/workspace/" if request.user.is_authenticated else "/guest")


@never_cache
@require_safe
def workspace_result(request, analysis_id):
    if request.user.is_authenticated:
        get_object_or_404(AnalysisJob.objects.only("id"), pk=analysis_id, requester=request.user)
    return render(request, "workspace.html", {"result_id": analysis_id})


@never_cache
@require_safe
def workspace_session(request):
    if not request.user.is_authenticated:
        return JsonResponse({"authenticated": False})
    return JsonResponse({"authenticated": True, "csrfToken": get_token(request)})


@never_cache
@require_http_methods(["GET", "POST"])
def register(request):
    destination = request.POST.get("next", request.GET.get("next", ""))
    if not destination.startswith("/") or not url_has_allowed_host_and_scheme(
        destination, allowed_hosts={request.get_host()}, require_https=request.is_secure(),
    ):
        destination = "/workspace/"
    if request.user.is_authenticated:
        return redirect(destination)
    form = UserCreationForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        login(request, form.save())
        return redirect(destination)
    return render(request, "account.html", {"form": form, "register": True, "next": destination})
