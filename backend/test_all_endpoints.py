#!/usr/bin/env python3
"""
Complete test suite for JWT authentication endpoints
"""
import json
import urllib.request
import urllib.error
import time

BASE_URL = "http://127.0.0.1:8000/api/auth"

def test_login():
    """Test POST /api/auth/login/"""
    print("\n" + "="*70)
    print("TEST 1: POST /api/auth/login/")
    print("="*70)
    
    login_data = {"username": "testuser", "password": "testpass123"}
    login_json = json.dumps(login_data).encode('utf-8')
    
    try:
        req = urllib.request.Request(
            f"{BASE_URL}/login/",
            data=login_json,
            headers={"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(req, timeout=5) as response:
            status = response.status
            content = response.read().decode('utf-8')
            data = json.loads(content)
            
            print(f"\nStatus Code: {status} OK")
            print(f"\nResponse:")
            print(json.dumps(data, indent=2))
            
            return data.get('access'), data.get('refresh')
    except Exception as e:
        print(f"\nERROR: {e}")
        return None, None

def test_me(access_token):
    """Test GET /api/me/"""
    print("\n" + "="*70)
    print("TEST 2: GET /api/me/")
    print("="*70)
    
    if not access_token:
        print("\nERROR: No access token available (login test failed)")
        return False
    
    try:
        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json"
        }
        req = urllib.request.Request(
            "http://127.0.0.1:8000/api/me/",
            headers=headers
        )
        with urllib.request.urlopen(req, timeout=5) as response:
            status = response.status
            content = response.read().decode('utf-8')
            data = json.loads(content)
            
            print(f"\nStatus Code: {status} OK")
            print(f"\nResponse:")
            print(json.dumps(data, indent=2))
            return True
    except Exception as e:
        print(f"\nERROR: {e}")
        return False

def test_refresh(refresh_token):
    """Test POST /api/auth/refresh/"""
    print("\n" + "="*70)
    print("TEST 3: POST /api/auth/refresh/")
    print("="*70)
    
    if not refresh_token:
        print("\nERROR: No refresh token available (login test failed)")
        return False
    
    refresh_data = {"refresh": refresh_token}
    refresh_json = json.dumps(refresh_data).encode('utf-8')
    
    try:
        req = urllib.request.Request(
            f"{BASE_URL}/refresh/",
            data=refresh_json,
            headers={"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(req, timeout=5) as response:
            status = response.status
            content = response.read().decode('utf-8')
            data = json.loads(content)
            
            print(f"\nStatus Code: {status} OK")
            print(f"\nResponse:")
            print(json.dumps(data, indent=2))
            return True
    except Exception as e:
        print(f"\nERROR: {e}")
        return False

if __name__ == "__main__":
    print("\n\n")
    print("*" * 70)
    print("JWT AUTHENTICATION ENDPOINT TESTS")
    print("*" * 70)
    
    # Run tests
    access, refresh = test_login()
    test_result_2 = test_me(access)
    test_result_3 = test_refresh(refresh)
    
    # Summary
    print("\n" + "="*70)
    print("TEST SUMMARY")
    print("="*70)
    print(f"Login (POST /api/auth/login/):     {'PASS' if access else 'FAIL'}")
    print(f"Me (GET /api/me/):                  {'PASS' if test_result_2 else 'FAIL'}")
    print(f"Refresh (POST /api/auth/refresh/): {'PASS' if test_result_3 else 'FAIL'}")
    print("="*70 + "\n")
