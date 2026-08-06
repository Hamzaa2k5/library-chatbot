from django.urls import path

from .integration_views import (
    book_detail_view,
    event_registrations_view,
    books_collection_view,
    events_news_feed_view,
    student_detail_view,
    student_fines_view,
    student_notes_view,
    student_loans_view,
    student_history_view,
    transactions_return_view,
    fine_patch_view,
    system_settings_view,
    users_create_view,
)

urlpatterns = [
    path("events-news/", events_news_feed_view),
    path("events-registrations/", event_registrations_view),

    path("books/", books_collection_view),
    path("books/<str:book_ref>/", book_detail_view),

    path("students/<str:student_number>/", student_detail_view),
    path("students/<str:student_number>/fines/", student_fines_view),
    path("students/<str:student_number>/notes/", student_notes_view),

    path("students/<str:student_number>/loans/", student_loans_view),
    path("students/<str:student_number>/history/", student_history_view),

    path("transactions/return/", transactions_return_view),
    path("fines/<int:fine_id>/", fine_patch_view),

    path("users/", users_create_view),
    path("settings/", system_settings_view),
]
