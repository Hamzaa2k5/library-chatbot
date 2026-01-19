from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.response import Response
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView
from django.contrib.auth.models import User
from .serializers import LoginSerializer, UserProfileSerializer, UserMeSerializer
from .models import Profile


class LoginView(TokenObtainPairView):
    """
    POST /api/auth/login
    Login endpoint that returns access and refresh tokens
    """
    serializer_class = LoginSerializer
    permission_classes = [AllowAny]


class RefreshTokenView(TokenRefreshView):
    """
    POST /api/auth/refresh
    Refresh endpoint that returns a new access token
    """
    permission_classes = [AllowAny]


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def me_view(request):
    """
    GET /api/me
    Returns the current authenticated user's information
    If user has a profile, includes the role from Profile
    If no profile exists, returns role as "UNKNOWN"
    """
    user = request.user
    
    try:
        # Try to get the user's profile
        profile = Profile.objects.get(user=user)
        serializer = UserProfileSerializer(profile)
        return Response(serializer.data, status=status.HTTP_200_OK)
    except Profile.DoesNotExist:
        # If no profile exists, return user data with role as "UNKNOWN"
        serializer = UserMeSerializer(user)
        return Response(serializer.data, status=status.HTTP_200_OK)
