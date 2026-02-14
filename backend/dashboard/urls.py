from django.urls import path

from .views import admin_dashboard, librarian_dashboard, student_dashboard

app_name = "dashboard"

urlpatterns = [
    path("student/", student_dashboard, name="student-dashboard"),
    path("librarian/", librarian_dashboard, name="librarian-dashboard"),
    path("admin/", admin_dashboard, name="admin-dashboard"),
]
