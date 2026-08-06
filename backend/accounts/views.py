import json
import secrets
from pathlib import Path

from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView
from django.contrib.auth.models import User
from django.core.signing import BadSignature, SignatureExpired, TimestampSigner
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from catalog.models import AuditLog
from .throttles import AuthLoginRateThrottle, AuthRefreshRateThrottle, AuthRegisterRateThrottle
from .serializers import (
    AdminUserSerializer,
    BorrowBlockSerializer,
    BorrowBlockWriteSerializer,
    LoginSerializer,
    RegisterSerializer,
    RoleUpdateSerializer,
    UserMeSerializer,
    UserProfileSerializer,
)
from .models import BorrowBlock, Profile
from .sso_adapter import SSOAdapter

AVATAR_MAX_BYTES = 3 * 1024 * 1024
AVATAR_ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp"}


def _as_bool(value):
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


class LoginView(TokenObtainPairView):
    """
    POST /api/auth/login
    Login endpoint that returns access and refresh tokens
    """
    serializer_class = LoginSerializer
    permission_classes = [AllowAny]
    throttle_classes = [AuthLoginRateThrottle]

    def post(self, request, *args, **kwargs):
        username = request.data.get("username", "")
        
        try:
            response = super().post(request, *args, **kwargs)
            
            # Log successful login
            user = User.objects.filter(username=username).first()
            if user:
                AuditLog.objects.create(
                    actor=user,
                    action=AuditLog.Action.CREATE,
                    target_model="UserSession",
                    target_pk=str(user.id),
                    reason="User login",
                )
            
            return response
        except Exception:
            # Log failed login attempt (without exposing sensitive info)
            AuditLog.objects.create(
                actor=None,
                action=AuditLog.Action.CREATE,
                target_model="UserSession",
                target_pk="unknown",
                reason=f"Failed login attempt for username: {username}",
            )
            raise


class RefreshTokenView(TokenRefreshView):
    """
    POST /api/auth/refresh
    Refresh endpoint that returns a new access token
    """
    permission_classes = [AllowAny]
    throttle_classes = [AuthRefreshRateThrottle]


class LogoutView(APIView):
    """
    POST /api/auth/logout
    Blacklists refresh token to revoke future refresh usage.
    """
    permission_classes = [IsAuthenticated]
    throttle_classes = [AuthRefreshRateThrottle]

    @extend_schema(
        request=OpenApiTypes.OBJECT,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request):
        refresh = (request.data.get("refresh") or "").strip()
        if not refresh:
            return Response({"detail": "refresh token is required"}, status=status.HTTP_400_BAD_REQUEST)
        try:
            token = RefreshToken(refresh)
            token.blacklist()
        except TokenError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"detail": "Logged out"}, status=status.HTTP_200_OK)


class RegisterView(APIView):
    """
    POST /api/auth/register
    Creates a user with a default Student profile.
    """
    permission_classes = [AllowAny]
    throttle_classes = [AuthRegisterRateThrottle]
    serializer_class = RegisterSerializer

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


class SSOLoginURLView(APIView):
    """
    GET /api/auth/sso/login-url
    Returns provider authorize URL + signed state for frontend redirect.
    """
    permission_classes = [AllowAny]
    throttle_classes = [AuthLoginRateThrottle]

    _state_signer = TimestampSigner(salt="sso-state")

    @extend_schema(
        responses={200: OpenApiTypes.OBJECT, 502: OpenApiTypes.OBJECT, 503: OpenApiTypes.OBJECT}
    )
    def get(self, request):
        adapter = SSOAdapter()
        if not adapter.is_configured:
            return Response(
                {"detail": "SSO is not configured on this environment."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        nonce = secrets.token_urlsafe(16)
        payload = {"nonce": nonce}
        state = self._state_signer.sign(json.dumps(payload))
        try:
            authorize_url = adapter.build_authorize_url(state=state, nonce=nonce)
        except Exception as exc:
            return Response({"detail": f"Unable to build SSO URL: {exc}"}, status=status.HTTP_502_BAD_GATEWAY)

        return Response(
            {
                "authorize_url": authorize_url,
                "state": state,
                "expires_in_seconds": 600,
            },
            status=status.HTTP_200_OK,
        )


class SSOCallbackView(APIView):
    """
    POST /api/auth/sso/callback
    Exchanges auth code for provider token(s), maps user, and returns local JWT tokens.
    """
    permission_classes = [AllowAny]
    throttle_classes = [AuthLoginRateThrottle]

    _state_signer = TimestampSigner(salt="sso-state")

    @extend_schema(
        request=RegisterSerializer,
        responses={201: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    @extend_schema(
        request=OpenApiTypes.OBJECT,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT, 502: OpenApiTypes.OBJECT},
    )
    def post(self, request):
        code = (request.data.get("code") or "").strip()
        state = (request.data.get("state") or "").strip()
        if not code or not state:
            return Response(
                {"detail": "Both code and state are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            raw_payload = self._state_signer.unsign(state, max_age=600)
            state_payload = json.loads(raw_payload)
            expected_nonce = state_payload.get("nonce")
        except (BadSignature, SignatureExpired, json.JSONDecodeError):
            return Response({"detail": "Invalid or expired SSO state."}, status=status.HTTP_400_BAD_REQUEST)

        adapter = SSOAdapter()
        if not adapter.is_configured:
            return Response(
                {"detail": "SSO is not configured on this environment."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        try:
            token_payload = adapter.exchange_code_for_tokens(code)
            id_token = token_payload.get("id_token")
            access_token = token_payload.get("access_token")
            if id_token:
                claims = adapter.validate_token(id_token)
            elif access_token:
                claims = adapter.get_user_info(access_token)
            else:
                return Response(
                    {"detail": "Provider response did not include id_token or access_token."},
                    status=status.HTTP_502_BAD_GATEWAY,
                )

            if expected_nonce and claims.get("nonce") and claims.get("nonce") != expected_nonce:
                return Response({"detail": "SSO nonce mismatch."}, status=status.HTTP_400_BAD_REQUEST)

            profile = adapter.create_or_update_user(claims)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as exc:
            return Response({"detail": f"SSO callback failed: {exc}"}, status=status.HTTP_502_BAD_GATEWAY)

        refresh = RefreshToken.for_user(profile.user)
        role = profile.role if hasattr(profile, "role") else "UNKNOWN"
        return Response(
            {
                "access": str(refresh.access_token),
                "refresh": str(refresh),
                "user": {
                    "id": profile.user.id,
                    "username": profile.user.username,
                    "email": profile.user.email,
                    "first_name": profile.user.first_name,
                    "last_name": profile.user.last_name,
                    "role": role,
                },
            },
            status=status.HTTP_200_OK,
        )


@extend_schema(request=OpenApiTypes.OBJECT, responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT})
@api_view(['GET', 'PATCH'])
@permission_classes([IsAuthenticated])
def me_view(request):
    """
    GET /api/me
    PATCH /api/me
    GET returns the current authenticated user's information.
    PATCH updates first_name, last_name, email and avatar for the authenticated user.
    """
    user = request.user
    profile = Profile.objects.filter(user=user).first()

    if request.method == "PATCH":
        payload = request.data if hasattr(request, "data") else {}
        first_name = payload.get("first_name") if hasattr(payload, "get") else None
        last_name = payload.get("last_name") if hasattr(payload, "get") else None
        email = payload.get("email") if hasattr(payload, "get") else None
        remove_avatar = _as_bool(payload.get("remove_avatar")) if hasattr(payload, "get") else False
        avatar_file = request.FILES.get("avatar_file") if hasattr(request, "FILES") else None

        if avatar_file is not None and remove_avatar:
            return Response(
                {"detail": "Provide either avatar_file or remove_avatar, not both."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        update_fields = []
        if first_name is not None:
            user.first_name = str(first_name).strip()
            update_fields.append("first_name")
        if last_name is not None:
            user.last_name = str(last_name).strip()
            update_fields.append("last_name")
        if email is not None:
            cleaned_email = str(email).strip().lower()
            if cleaned_email and User.objects.filter(email__iexact=cleaned_email).exclude(pk=user.pk).exists():
                return Response(
                    {"detail": "Email is already in use by another account."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            user.email = cleaned_email
            update_fields.append("email")

        if update_fields:
            user.save(update_fields=update_fields)

        if avatar_file is not None or remove_avatar:
            if profile is None:
                profile = Profile.objects.create(user=user)
            if remove_avatar:
                if profile.avatar_file:
                    profile.avatar_file.delete(save=False)
                    profile.avatar_file = None
                    profile.save(update_fields=["avatar_file"])
            else:
                content_type = str(getattr(avatar_file, "content_type", "")).lower()
                extension = Path(str(getattr(avatar_file, "name", ""))).suffix.lower()
                file_size = int(getattr(avatar_file, "size", 0) or 0)

                if content_type and not content_type.startswith("image/"):
                    return Response(
                        {"detail": "Avatar must be an image file."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                if extension and extension not in AVATAR_ALLOWED_EXTENSIONS:
                    return Response(
                        {"detail": "Avatar file type is not supported."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                if file_size > AVATAR_MAX_BYTES:
                    return Response(
                        {"detail": "Avatar file must be 3MB or smaller."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

                old_name = profile.avatar_file.name if profile.avatar_file else ""
                profile.avatar_file = avatar_file
                profile.save(update_fields=["avatar_file"])
                if old_name and old_name != profile.avatar_file.name:
                    try:
                        profile.avatar_file.storage.delete(old_name)
                    except Exception:
                        pass
    
    if profile is not None:
        serializer = UserProfileSerializer(profile, context={"request": request})
        return Response(serializer.data, status=status.HTTP_200_OK)

    # If no profile exists, return user data with role as "UNKNOWN"
    serializer = UserMeSerializer(user, context={"request": request})
    return Response(serializer.data, status=status.HTTP_200_OK)


@extend_schema(responses={200: OpenApiTypes.OBJECT})
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def admin_users_list_view(request):
    if not (request.user.is_staff or request.user.is_superuser):
        return Response({"detail": "Forbidden"}, status=status.HTTP_403_FORBIDDEN)

    qs = User.objects.all().select_related("profile").order_by("id")
    q = (request.query_params.get("q") or "").strip()
    role = (request.query_params.get("role") or "").strip().upper()

    if q:
        qs = qs.filter(
            Q(username__icontains=q)
            | Q(email__icontains=q)
            | Q(first_name__icontains=q)
            | Q(last_name__icontains=q)
        )
    if role in [Profile.Role.STUDENT, Profile.Role.LIBRARIAN, Profile.Role.ADMIN]:
        qs = qs.filter(profile__role=role)

    serializer = AdminUserSerializer(qs, many=True)
    return Response(serializer.data, status=status.HTTP_200_OK)


@extend_schema(request=RoleUpdateSerializer, responses={200: OpenApiTypes.OBJECT})
@api_view(["PATCH"])
@permission_classes([IsAuthenticated])
def admin_user_role_update_view(request, user_id):
    if not (request.user.is_staff or request.user.is_superuser):
        return Response({"detail": "Forbidden"}, status=status.HTTP_403_FORBIDDEN)

    target = get_object_or_404(User, id=user_id)
    profile, _ = Profile.objects.get_or_create(user=target)
    before_role = profile.role

    serializer = RoleUpdateSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)

    profile.role = serializer.validated_data["role"]
    profile.save(update_fields=["role"])

    AuditLog.objects.create(
        actor=request.user,
        action=AuditLog.Action.UPDATE,
        target_model="Profile",
        target_pk=str(profile.id),
        before={"role": before_role},
        after={"role": profile.role},
        reason="Admin role update",
    )
    return Response({"user_id": target.id, "role": profile.role}, status=status.HTTP_200_OK)


@extend_schema(request=OpenApiTypes.OBJECT, responses={200: OpenApiTypes.OBJECT, 201: OpenApiTypes.OBJECT})
@api_view(["GET", "POST", "DELETE"])
@permission_classes([IsAuthenticated])
def admin_user_borrow_block_view(request, user_id):
    if not (request.user.is_staff or request.user.is_superuser):
        return Response({"detail": "Forbidden"}, status=status.HTTP_403_FORBIDDEN)

    target = get_object_or_404(User, id=user_id)
    active = BorrowBlock.objects.filter(user=target, cleared_at__isnull=True).order_by("-created_at").first()
    now = timezone.now()
    if active and active.ends_at and active.ends_at <= now:
        active.cleared_at = now
        active.cleared_by = request.user
        active.cleared_reason = "Auto-cleared (expired)"
        active.save(update_fields=["cleared_at", "cleared_by", "cleared_reason"])
        active = None

    if request.method == "GET":
        if not active:
            return Response({"is_blocked": False, "block": None}, status=status.HTTP_200_OK)
        return Response(
            {"is_blocked": True, "block": BorrowBlockSerializer(active).data},
            status=status.HTTP_200_OK,
        )

    if request.method == "POST":
        serializer = BorrowBlockWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if active:
            return Response({"detail": "Active borrow block already exists"}, status=status.HTTP_409_CONFLICT)

        block = BorrowBlock.objects.create(
            user=target,
            reason=serializer.validated_data["reason"],
            ends_at=serializer.validated_data.get("ends_at"),
            set_by=request.user,
        )
        AuditLog.objects.create(
            actor=request.user,
            action=AuditLog.Action.CREATE,
            target_model="BorrowBlock",
            target_pk=str(block.id),
            before=None,
            after={"user_id": target.id, "reason": block.reason, "ends_at": block.ends_at.isoformat() if block.ends_at else None},
            reason="Admin set borrow block",
        )
        return Response(BorrowBlockSerializer(block).data, status=status.HTTP_201_CREATED)

    if not active:
        return Response({"detail": "No active borrow block"}, status=status.HTTP_404_NOT_FOUND)

    clear_reason = (request.data.get("reason") or "Cleared by admin").strip()
    active.cleared_at = timezone.now()
    active.cleared_by = request.user
    active.cleared_reason = clear_reason
    active.save(update_fields=["cleared_at", "cleared_by", "cleared_reason"])
    AuditLog.objects.create(
        actor=request.user,
        action=AuditLog.Action.UPDATE,
        target_model="BorrowBlock",
        target_pk=str(active.id),
        before={"cleared_at": None, "cleared_reason": ""},
        after={"cleared_at": active.cleared_at.isoformat(), "cleared_reason": active.cleared_reason},
        reason="Admin cleared borrow block",
    )
    return Response({"detail": "Borrow block cleared"}, status=status.HTTP_200_OK)
