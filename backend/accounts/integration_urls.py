from django.urls import path

from .integration_views import (
    book_detail_view,
    books_collection_view,
    student_detail_view,
    student_fines_view,
    student_notes_view,
)

urlpatterns = [
    path("books/", books_collection_view),
    path("books/<str:book_ref>/", book_detail_view),
    path("students/<str:student_number>/", student_detail_view),
    path("students/<str:student_number>/fines/", student_fines_view),
    path("students/<str:student_number>/notes/", student_notes_view),
]
