from django.urls import path

from .views import borrow_view, my_loans_view

app_name = "circulation"

urlpatterns = [
    path("borrow/", borrow_view, name="borrow"),
    path("me/", my_loans_view, name="my-loans"),
]
