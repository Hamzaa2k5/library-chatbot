from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    BookCopyViewSet,
    BookViewSet,
    IsbnLookupView,
    NewArrivalsView,
    ScanView,
    SearchView,
    TrendingView,
)

router = DefaultRouter()
router.register("books", BookViewSet, basename="books")
router.register("copies", BookCopyViewSet, basename="copies")

urlpatterns = [
    path("search/", SearchView.as_view(), name="catalog-search"),
    path("feeds/new-arrivals/", NewArrivalsView.as_view(), name="catalog-new-arrivals"),
    path("feeds/trending/", TrendingView.as_view(), name="catalog-trending"),
    path("scan/", ScanView.as_view(), name="catalog-scan"),
    path("isbn-lookup/", IsbnLookupView.as_view(), name="catalog-isbn-lookup"),
    path("", include(router.urls)),
]
