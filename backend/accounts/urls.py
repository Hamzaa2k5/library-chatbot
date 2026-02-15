from django.urls import path
from .views import LoginView, RefreshTokenView, RegisterView, me_view

app_name = 'accounts'

urlpatterns = [
    # Auth endpoints
    path('login/', LoginView.as_view(), name='login'),
    path('refresh/', RefreshTokenView.as_view(), name='refresh'),
    path('register/', RegisterView.as_view(), name='register'),
    # Me endpoint (can be included at /api/me/ or /api/auth/me/)
    path('me/', me_view, name='me'),
]
