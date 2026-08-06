"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.conf import settings
from django.conf.urls.static import static
from django.urls import path, include
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from accounts.views import LoginView, LogoutView, RefreshTokenView, RegisterView, SSOCallbackView, SSOLoginURLView, me_view

urlpatterns = [
    path('admin/', admin.site.urls),
    
    # API endpoints
    path('api/health/', include('health.urls')),
    path('api/loans/', include('circulation.urls')),
    
    # Auth endpoints
    path('api/auth/login/', LoginView.as_view(), name='login'),
    path('api/auth/refresh/', RefreshTokenView.as_view(), name='refresh'),
    path('api/auth/logout/', LogoutView.as_view(), name='logout'),
    path('api/auth/register/', RegisterView.as_view(), name='register'),
    path('api/auth/sso/login-url/', SSOLoginURLView.as_view(), name='sso-login-url'),
    path('api/auth/sso/callback/', SSOCallbackView.as_view(), name='sso-callback'),
    path("api/", include("accounts.integration_urls")),
    
    # User endpoint
    path('api/me/', me_view, name='me'),

    # Catalog endpoints
    path('api/v1/catalog/', include('catalog.urls')),
    path("api/v1/admin/", include("accounts.admin_urls")),
    path("api/v1/holds/", include("holds.urls")),
    path('api/v1/dashboard/', include('dashboard.urls')),
    path("api/v1/ml/", include("chatbot.urls")),
    
    # API Documentation (Swagger)
    path('api/schema/', SpectacularAPIView.as_view(), name='schema'),
    path('api/docs/', SpectacularSwaggerView.as_view(url_name='schema'), name='swagger-ui'),
    path("api/fines/", include("fines.urls")),

]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
