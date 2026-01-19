#!/usr/bin/env python
"""
Test script for JWT authentication endpoints
"""
import django
import os
import sys

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()

from django.contrib.auth.models import User
from accounts.models import Profile
import json

# Create test user if not exists
if not User.objects.filter(username='testuser').exists():
    user = User.objects.create_user(username='testuser', email='test@example.com', password='testpass123')
    Profile.objects.create(user=user, role='STUDENT')
    print("[OK] Test user created successfully")
else:
    print("[OK] Test user already exists")

# Test that the profile was created correctly
user = User.objects.get(username='testuser')
profile = Profile.objects.get(user=user)
print(f"[OK] Profile exists: username={user.username}, role={profile.role}")

print("\n[OK] All setup tests passed!")
print("\nYou can now test the endpoints:")
print("  1. POST /api/auth/login/ with credentials")
print("  2. POST /api/auth/refresh/ with refresh token")
print("  3. GET /api/me/ with access token in Authorization header")
