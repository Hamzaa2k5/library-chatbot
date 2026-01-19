#!/usr/bin/env python
"""
Test JWT authentication endpoints using urllib
"""
import urllib.request
import urllib.parse
import json

BASE_URL = "http://localhost:8000/api/auth"

print("=" * 60)
print("Testing JWT Authentication Endpoints")
print("=" * 60)

# Test 1: Login
print("\n[TEST 1] POST /api/auth/login/")
print("-" * 60)
login_data = {
    "username": "testuser",
    "password": "testpass123"
}
login_json = json.dumps(login_data).encode('utf-8')
req = urllib.request.Request(
    f"{BASE_URL}/login/",
    data=login_json,
    headers={"Content-Type": "application/json"}
)

try:
    with urllib.request.urlopen(req) as response:
        status = response.status
        data = json.loads(response.read().decode('utf-8'))
        print(f"Status: {status}")
        print(f"Response: {json.dumps(data, indent=2)}")
        
        access_token = data.get('access')
        refresh_token = data.get('refresh')
        
        # Test 2: Get /api/me with access token
        print("\n[TEST 2] GET /api/me/")
        print("-" * 60)
        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json"
        }
        req = urllib.request.Request(
            "http://localhost:8000/api/me/",
            headers=headers
        )
        with urllib.request.urlopen(req) as response:
            status = response.status
            me_data = json.loads(response.read().decode('utf-8'))
            print(f"Status: {status}")
            print(f"Response: {json.dumps(me_data, indent=2)}")
        
        # Test 3: Refresh token
        print("\n[TEST 3] POST /api/auth/refresh/")
        print("-" * 60)
        refresh_data = {
            "refresh": refresh_token
        }
        refresh_json = json.dumps(refresh_data).encode('utf-8')
        req = urllib.request.Request(
            f"{BASE_URL}/refresh/",
            data=refresh_json,
            headers={"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(req) as response:
            status = response.status
            refresh_resp = json.loads(response.read().decode('utf-8'))
            print(f"Status: {status}")
            print(f"Response: {json.dumps(refresh_resp, indent=2)}")
        
        print("\n" + "=" * 60)
        print("All tests PASSED!")
        print("=" * 60)
        
except Exception as e:
    print(f"Error: {e}")
    import traceback
    traceback.print_exc()
