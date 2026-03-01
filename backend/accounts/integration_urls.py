from django.urls import path

from .integration_views import (
    book_detail_view,
    books_collection_view,
    student_detail_view,
    student_fines_view,
    student_notes_view,
    system_settings_view,
    users_create_view,
)

urlpatterns = [
    path("books/", books_collection_view),
    path("books/<str:book_ref>/", book_detail_view),
    path("students/<str:student_number>/", student_detail_view),
    path("students/<str:student_number>/fines/", student_fines_view),
    path("students/<str:student_number>/notes/", student_notes_view),
    path("users/", users_create_view),
    path("settings/", system_settings_view),
]
