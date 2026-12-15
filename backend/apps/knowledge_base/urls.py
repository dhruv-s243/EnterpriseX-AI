from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import DocumentViewSet, KnowledgeEvaluateView, KnowledgeSearchView

router = DefaultRouter()
router.register(r"documents", DocumentViewSet, basename="knowledge-document")

urlpatterns = [
    path("knowledge/search/", KnowledgeSearchView.as_view(), name="knowledge-search"),
    path("knowledge/evaluate/", KnowledgeEvaluateView.as_view(), name="knowledge-evaluate"),
    path("knowledge/", include(router.urls)),
]
