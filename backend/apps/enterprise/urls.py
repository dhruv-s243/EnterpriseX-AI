from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    BusinessConfigViewSet,
    CompanyViewSet,
    DepartmentViewSet,
    PlantViewSet,
)

router = DefaultRouter()
router.register(r"companies", CompanyViewSet, basename="company")
router.register(r"plants", PlantViewSet, basename="plant")
router.register(r"departments", DepartmentViewSet, basename="department")
router.register(r"configs", BusinessConfigViewSet, basename="business-config")

urlpatterns = [
    path("enterprise/", include(router.urls)),
]
