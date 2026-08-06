from django.urls import path

from .views import ChatSessionHistoryView, ChatView, PredictIntentView


urlpatterns = [
    path("predict-intent/", PredictIntentView.as_view(), name="ml-predict-intent"),
    path("chat/", ChatView.as_view(), name="ml-chat"),
    path("sessions/<uuid:session_id>/history/", ChatSessionHistoryView.as_view(), name="ml-chat-history"),
]

