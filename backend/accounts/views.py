from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView
from django.contrib.auth.models import User
from .serializers import LoginSerializer, UserProfileSerializer, UserMeSerializer, RegisterSerializer
from .models import Profile
from .throttles import LoginThrottle


class LoginView(TokenObtainPairView):
    """
    POST /api/auth/login
    Login endpoint that returns access and refresh tokens
    """
    serializer_class = LoginSerializer
    permission_classes = [AllowAny]
    throttle_classes = [LoginThrottle]


class RefreshTokenView(TokenRefreshView):
    """
    POST /api/auth/refresh
    Refresh endpoint that returns a new access token
    """
    permission_classes = [AllowAny]


class RegisterView(APIView):
    """
    POST /api/auth/register
    Creates a user with a default Student profile.
    """
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        user = User.objects.create_user(
            username=data["username"],
            email=data.get("email", ""),
            password=data["password"],
            first_name=data.get("first_name", ""),
            last_name=data.get("last_name", ""),
        )
        Profile.objects.get_or_create(user=user)

        return Response(
            {
                "id": user.id,
                "username": user.username,
                "email": user.email,
                "first_name": user.first_name,
                "last_name": user.last_name,
                "role": user.profile.role if hasattr(user, "profile") else "UNKNOWN",
            },
            status=status.HTTP_201_CREATED,
        )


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
