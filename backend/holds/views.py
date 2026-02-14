from django.shortcuts import get_object_or_404
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAdminUser, IsAuthenticated
from rest_framework.response import Response

from catalog.models import Book
from .models import Hold
from .serializers import (
    HoldCreateSerializer,
    HoldQueueSerializer,
    HoldSerializer,
    HoldStaffActionSerializer,
)
from .services import cancel_hold, mark_hold_uncollectable, place_hold, skip_hold


class HoldViewSet(
    mixins.CreateModelMixin, mixins.DestroyModelMixin, mixins.ListModelMixin, viewsets.GenericViewSet
):
    queryset = Hold.objects.select_related("book", "user")

    def get_permissions(self):
        if self.action in ["queue", "list", "skip", "uncollectable"]:
            return [IsAuthenticated(), IsAdminUser()]
        return [IsAuthenticated()]

    def get_serializer_class(self):
        if self.action == "queue":
            return HoldQueueSerializer
        if self.action in ["skip", "uncollectable"]:
            return HoldStaffActionSerializer
        return HoldSerializer

    def create(self, request, *args, **kwargs):
        serializer = HoldCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        book = get_object_or_404(Book, id=serializer.validated_data["book_id"])
        try:
            hold = place_hold(request.user, book)
        except ValueError as exc:
            if str(exc) == "duplicate_hold":
                return Response(
                    {"error": "duplicate_hold"}, status=status.HTTP_409_CONFLICT
                )
            if str(exc) == "copies_available":
                return Response(
                    {"error": "copies_available", "detail": "Hold not allowed: copies are currently available."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            return Response({"error": "invalid_request"}, status=status.HTTP_400_BAD_REQUEST)
        output = HoldSerializer(hold)
        return Response(output.data, status=status.HTTP_201_CREATED)

    def destroy(self, request, *args, **kwargs):
        hold = self.get_object()
        try:
            cancel_hold(request.user, hold, allow_staff=True)
        except PermissionError:
            return Response({"error": "forbidden"}, status=status.HTTP_403_FORBIDDEN)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=False, methods=["get"], url_path="mine")
    def mine(self, request):
        holds = (
            Hold.objects.filter(user=request.user)
            .select_related("book")
            .order_by("-created_at")
        )
        serializer = HoldSerializer(holds, many=True)
        return Response(serializer.data)

    @action(detail=False, methods=["get"], url_path=r"books/(?P<book_id>[^/.]+)/queue")
    def queue(self, request, book_id=None):
        book = get_object_or_404(Book, id=book_id)
        holds = (
            Hold.objects.filter(book=book)
            .select_related("book", "user")
            .order_by("created_at", "id")
        )
        serializer = HoldQueueSerializer(holds, many=True)
        return Response(serializer.data)

    @action(detail=True, methods=["post"], url_path="skip")
    def skip(self, request, pk=None):
        hold = self.get_object()
        serializer = HoldStaffActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            updated = skip_hold(hold, request.user, serializer.validated_data["reason"])
        except PermissionError:
            return Response({"error": "forbidden"}, status=status.HTTP_403_FORBIDDEN)
        except ValueError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        output = HoldQueueSerializer(updated)
        return Response(output.data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"], url_path="uncollectable")
    def uncollectable(self, request, pk=None):
        hold = self.get_object()
        serializer = HoldStaffActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            updated = mark_hold_uncollectable(
                hold, request.user, serializer.validated_data["reason"]
            )
        except PermissionError:
            return Response({"error": "forbidden"}, status=status.HTTP_403_FORBIDDEN)
        except ValueError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        output = HoldQueueSerializer(updated)
        return Response(output.data, status=status.HTTP_200_OK)
