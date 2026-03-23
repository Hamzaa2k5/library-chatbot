from rest_framework import serializers
from django.contrib.auth.models import User
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from .models import BorrowBlock, Profile


class LoginSerializer(TokenObtainPairSerializer):
    """Custom login serializer that extends TokenObtainPairSerializer"""
    
    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        # Add user information to the token
        token['username'] = user.username
        token['email'] = user.email
        return token
    
    def validate(self, attrs):
        """
        Accept username or email in the username field.
        Frontend login inputs allow either identity type.
        """
        attrs = attrs.copy()
        identity = attrs.get(self.username_field)
        if isinstance(identity, str) and "@" in identity:
            user = User.objects.filter(email__iexact=identity.strip()).only("username").first()
            if user:
                attrs[self.username_field] = user.username

        data = super().validate(attrs)
        return data


class UserProfileSerializer(serializers.ModelSerializer):
    """Serializer for /api/me endpoint - serializes Profile with user info"""
    id = serializers.SerializerMethodField()
    username = serializers.SerializerMethodField()
    email = serializers.SerializerMethodField()
    first_name = serializers.SerializerMethodField()
    last_name = serializers.SerializerMethodField()
    avatar_url = serializers.SerializerMethodField()

    class Meta:
        model = Profile
        fields = ['id', 'username', 'email', 'first_name', 'last_name', 'role', 'avatar_url']

    def get_id(self, obj):
        return obj.user.id

    def get_username(self, obj):
        return obj.user.username

    def get_email(self, obj):
        return obj.user.email

    def get_first_name(self, obj):
        return obj.user.first_name

    def get_last_name(self, obj):
        return obj.user.last_name

    def get_avatar_url(self, obj):
        avatar = getattr(obj, "avatar_file", None)
        if not avatar:
            return ""
        try:
            return avatar.url
        except Exception:
            return ""


class UserMeSerializer(serializers.ModelSerializer):
    """Serializer for /api/me endpoint when user has no profile"""
    role = serializers.SerializerMethodField()
    avatar_url = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ['id', 'username', 'email', 'first_name', 'last_name', 'role', 'avatar_url']

    def get_role(self, obj):
        return 'UNKNOWN'

    def get_avatar_url(self, obj):
        try:
            profile = obj.profile
        except Profile.DoesNotExist:
            profile = None
        avatar = getattr(profile, "avatar_file", None) if profile else None
        if avatar:
            try:
                return avatar.url
            except Exception:
                return ""
        return ""


class RegisterSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    email = serializers.EmailField(required=False, allow_blank=True)
    password = serializers.CharField(write_only=True, min_length=6)
    first_name = serializers.CharField(required=False, allow_blank=True)
    last_name = serializers.CharField(required=False, allow_blank=True)

    def validate_username(self, value):
        if User.objects.filter(username=value).exists():
            raise serializers.ValidationError("Username already exists.")
        return value

    def validate_email(self, value):
        if value and User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("Email already exists.")
        return value


class AdminUserSerializer(serializers.ModelSerializer):
    role = serializers.SerializerMethodField()
    is_staff = serializers.BooleanField(read_only=True)
    is_superuser = serializers.BooleanField(read_only=True)

    class Meta:
        model = User
        fields = ["id", "username", "email", "first_name", "last_name", "is_staff", "is_superuser", "role"]

    def get_role(self, obj):
        if hasattr(obj, "profile"):
            return obj.profile.role
        return "UNKNOWN"


class RoleUpdateSerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=Profile.Role.choices)


class BorrowBlockWriteSerializer(serializers.Serializer):
    reason = serializers.CharField()
    ends_at = serializers.DateTimeField(required=False, allow_null=True)


class BorrowBlockSerializer(serializers.ModelSerializer):
    user_id = serializers.IntegerField(source="user.id", read_only=True)
    set_by_id = serializers.IntegerField(source="set_by.id", read_only=True)
    cleared_by_id = serializers.IntegerField(source="cleared_by.id", read_only=True)
    is_active = serializers.SerializerMethodField()

    class Meta:
        model = BorrowBlock
        fields = [
            "id",
            "user_id",
            "reason",
            "set_by_id",
            "starts_at",
            "ends_at",
            "cleared_at",
            "cleared_by_id",
            "cleared_reason",
            "is_active",
        ]

    def get_is_active(self, obj):
        return obj.is_active()
