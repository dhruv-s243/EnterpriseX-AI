from django.contrib import admin
from django.db import DatabaseError, connection
from django.urls import include, path
from drf_spectacular.utils import extend_schema
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView


class HealthCheckView(APIView):
    """Lightweight health check confirming Django and database connectivity."""

    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(responses={200: dict, 503: dict})
    def get(self, request):
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
                cursor.fetchone()
            db_status = "connected"
            http_status = status.HTTP_200_OK
        except DatabaseError:
            db_status = "unavailable"
            http_status = status.HTTP_503_SERVICE_UNAVAILABLE

        return Response(
            {
                "status": "ok" if db_status == "connected" else "degraded",
                "service": "EnterpriseX AI Backend",
                "database": db_status,
                "engine": connection.vendor,
            },
            status=http_status,
        )


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/health/", HealthCheckView.as_view(), name="health-check"),
    path("api/v1/schema/", SpectacularAPIView.as_view(), name="schema"),
    path(
        "api/v1/docs/",
        SpectacularSwaggerView.as_view(url_name="schema"),
        name="swagger-ui",
    ),
    path("api/v1/", include("apps.accounts.urls")),
    path("api/v1/", include("apps.enterprise.urls")),
    path("api/v1/", include("apps.audit_logs.urls")),
    path("api/v1/", include("apps.sap_integration.urls")),
    path("api/v1/", include("apps.knowledge_base.urls")),
    path("api/v1/", include("apps.ai_agents.urls")),
    path("api/v1/", include("apps.analytics.urls")),
    path("api/v1/", include("apps.predictive_maintenance.urls")),
    path("api/v1/", include("apps.automation.urls")),
]
