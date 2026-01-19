from django.urls import path
from .views import LoginView, RefreshTokenView, me_view

app_name = 'accounts'

urlpatterns = [
    path('login/', LoginView.as_view(), name='login'),
    path('refresh/', RefreshTokenView.as_view(), name='refresh'),
    path('me/', me_view, name='me'),
]
