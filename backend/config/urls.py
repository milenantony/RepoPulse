"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.contrib.auth.views import LoginView, LogoutView
from django.urls import path,include
from analyses.guest import guest_analysis
from .views import analysis_entry, health, register, workspace, workspace_result, workspace_session

urlpatterns = [
    path("", workspace, name="workspace"),
    path("analyze/", analysis_entry, name="analysis-entry"),
    path("workspace/", workspace, name="workspace-next"),
    path("workspace/results/<uuid:analysis_id>/", workspace_result, name="workspace-result"),
    path("sign-in/", LoginView.as_view(template_name="account.html", next_page="/"), name="workspace-login"),
    path("register/", register, name="workspace-register"),
    path("sign-out/", LogoutView.as_view(next_page="/"), name="workspace-logout"),
    path("admin/", admin.site.urls),
    path("api/health/", health, name="health"),
    path("api/workspace-session/", workspace_session, name="workspace-session"),
    path("api/guest-analysis/", guest_analysis, name="guest-analysis"),
    path("api/analyses/", include("analyses.urls")),
    path("api-auth/", include("rest_framework.urls")),
]
