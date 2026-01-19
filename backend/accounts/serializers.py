from rest_framework import serializers
from django.contrib.auth.models import User
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from .models import Profile


class LoginSerializer(TokenObtainPairSerializer):
    """Custom login serializer that extends TokenObtainPairSerializer"""
    
    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        # Add user information to the token
        token['username'] = user.username
        token['email'] = user.email
        return token


class UserProfileSerializer(serializers.Serializer):
    """Serializer for /api/me endpoint"""
    id = serializers.IntegerField(source='user.id')
    username = serializers.CharField(source='user.username')
    email = serializers.CharField(source='user.email')
    first_name = serializers.CharField(source='user.first_name')
    last_name = serializers.CharField(source='user.last_name')
    role = serializers.CharField()

    def to_representation(self, instance):
        """Convert Profile instance to dictionary"""
        return {
            'id': instance.user.id,
            'username': instance.user.username,
            'email': instance.user.email,
            'first_name': instance.user.first_name,
            'last_name': instance.user.last_name,
            'role': instance.role,
        }


class UserMeSerializer(serializers.Serializer):
    """Serializer for /api/me endpoint when user has no profile"""
    id = serializers.IntegerField()
    username = serializers.CharField()
    email = serializers.CharField()
    first_name = serializers.CharField()
    last_name = serializers.CharField()
    role = serializers.CharField(default="UNKNOWN")

    def to_representation(self, instance):
        """Convert User instance to dictionary with default role"""
        return {
            'id': instance.id,
            'username': instance.username,
            'email': instance.email,
            'first_name': instance.first_name,
            'last_name': instance.last_name,
            'role': 'UNKNOWN',
        }
