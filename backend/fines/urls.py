from django.urls import path
from .views import fines_list_view, fines_status_view, fine_pay_view, fine_waive_view

urlpatterns = [
    path("", fines_list_view),
    path("status/", fines_status_view),
    path("<int:fine_id>/pay/", fine_pay_view),
    path("<int:fine_id>/waive/", fine_waive_view),
]
