# LEXI Backend Testing Guide

## Overview
This guide explains how to comprehensively test the LEXI library management backend to ensure everything is working correctly.

---

## Test 1: Component & Model Testing

### What This Tests
- ✅ Database integrity and migrations
- ✅ All model creation and relationships
- ✅ Serializers and data transformation
- ✅ API endpoint configuration
- ✅ Model statistics and counts

### How to Run
```powershell
cd backend
.\venv\Scripts\python.exe test_all_components.py
```

### Expected Output
```
🎉 ALL TESTS PASSED - BACKEND IS WORKING CORRECTLY! 🎉

✅ Your backend is ready for:
   • JWT authentication endpoints
   • User profile management
   • Book catalog operations
   • Loan tracking
   • Hold management
   • Fine calculations
```

### What Success Looks Like
- ✅ All 11 tests pass (100% success rate)
- ✅ All models create successfully
- ✅ All serializers work correctly
- ✅ All endpoints are configured

---

## Test 2: Manual Endpoint Testing (Live Server)

### Prerequisites
1. Start the Django server in one terminal:
   ```powershell
   cd backend
   .\venv\Scripts\python.exe manage.py runserver
   ```

2. The server should output:
   ```
   Starting development server at http://127.0.0.1:8000/
   Quit the server with CONTROL-C.
   ```

### Running the Tests
In another terminal, run:
```powershell
cd backend
.\test_endpoints_manual.ps1
```

### What Gets Tested
This script validates all 5 JWT endpoints from the testing guide:

| Test | Endpoint | Expected | Check |
|------|----------|----------|-------|
| TEST 1 | POST /api/auth/login/ | 200 OK + tokens | Login credentials → JWT tokens |
| TEST 2 | GET /api/me/ (valid token) | 200 OK + user data | Valid token → User profile |
| TEST 3 | POST /api/auth/refresh/ | 200 OK + new token | Refresh token → New access token |
| TEST 4 | GET /api/me/ (invalid token) | 401 Unauthorized | Invalid token → Rejected |
| TEST 5 | GET /api/me/ (no token) | 401 Unauthorized | No header → Rejected |

### Expected Output
```
✅ TEST 1 PASSED - Authorization header received
✅ TEST 2 PASSED - Valid token accepted
✅ TEST 3 PASSED - Token refresh successful
✅ TEST 4 PASSED - Invalid token rejected (401)
✅ TEST 5 PASSED - Missing token rejected (401)

✅ If all tests above show PASSED with green checkmarks,
   then the JWT authentication system is working correctly!
```

### Test Credentials
Default test user is created with:
- **Username:** testuser
- **Password:** testpass123

You can also create additional test users using Django admin:
```powershell
.\venv\Scripts\python.exe manage.py createsuperuser
```

---

## Test 3: Manual API Testing with cURL (Alternative)

If you prefer testing with `curl`, you can use these commands:

### 1. Get Tokens
```powershell
curl -X POST http://127.0.0.1:8000/api/auth/login/ `
  -H "Content-Type: application/json" `
  -d '{"username":"testuser","password":"testpass123"}'
```

Expected response:
```json
{
  "access": "eyJ0eXAiOiJKV1QiLCJhbGc...",
  "refresh": "eyJ0eXAiOiJKV1QiLCJhbGc..."
}
```

### 2. Get User Profile
```powershell
$token = "YOUR_ACCESS_TOKEN_HERE"
curl -X GET http://127.0.0.1:8000/api/me/ `
  -H "Authorization: Bearer $token" `
  -H "Content-Type: application/json"
```

Expected response:
```json
{
  "id": 1,
  "username": "testuser",
  "email": "test@example.com",
  "role": "STUDENT"
}
```

### 3. Refresh Token
```powershell
$refresh = "YOUR_REFRESH_TOKEN_HERE"
curl -X POST http://127.0.0.1:8000/api/auth/refresh/ `
  -H "Content-Type: application/json" `
  -d "{\"refresh\":\"$refresh\"}"
```

### 4. Test 401 Errors
```powershell
# With invalid token
curl -X GET http://127.0.0.1:8000/api/me/ `
  -H "Authorization: Bearer invalid.token.here"

# Without token
curl -X GET http://127.0.0.1:8000/api/me/
```

Both should return 401 Unauthorized.

---

## Test 4: Browser-Based API Documentation

### Access Swagger UI
1. Start the server:
   ```powershell
   .\venv\Scripts\python.exe manage.py runserver
   ```

2. Open browser and navigate to:
   ```
   http://127.0.0.1:8000/api/docs/
   ```

3. All endpoints will be documented with interactive testing interface

### What You'll See
- ✅ All available endpoints listed
- ✅ Request/response schemas
- ✅ Try-it-out functionality
- ✅ Authentication support

---

## Complete Testing Workflow

### Step 1: Run Component Tests (No Server Required)
```powershell
cd backend
.\venv\Scripts\python.exe test_all_components.py
```
✅ Verify all tests pass

### Step 2: Start the Server
```powershell
cd backend
.\venv\Scripts\python.exe manage.py runserver
```
Wait for: `Starting development server at http://127.0.0.1:8000/`

### Step 3: Run Manual Endpoint Tests (New Terminal)
```powershell
cd backend
.\test_endpoints_manual.ps1
```
✅ Verify all 5 JWT tests pass

### Step 4: Verify in Swagger UI
```
Open: http://127.0.0.1:8000/api/docs/
```
✅ Explore all endpoints and test manually

### Step 5: Check Health Endpoint
```
Open: http://127.0.0.1:8000/api/health/
```
Should return:
```json
{
  "status": "healthy"
}
```

---

## Troubleshooting

### Issue: "No module named 'accounts'"
**Solution:** Make sure you're running from the `backend/` directory and venv is activated

### Issue: "Database tables don't exist"
**Solution:** Run migrations:
```powershell
.\venv\Scripts\python.exe manage.py migrate
```

### Issue: "Connection refused" on manual tests
**Solution:** Ensure Django server is running in another terminal window

### Issue: "401 Unauthorized on all endpoints"
**Possible causes:**
- Wrong token format (should be `Bearer TOKEN`)
- Token has expired (generated tokens valid for 15 min by default)
- Missing Authorization header

### Issue: Tests pass but endpoints fail
**Solution:** Check ALLOWED_HOSTS in settings.py - should include "127.0.0.1" and "localhost"

---

## Summary: What's Being Tested

| Component | Test File | Status |
|-----------|-----------|--------|
| Models (7 types) | `test_all_components.py` | ✅ AUTOMATED |
| Serializers (2 types) | `test_all_components.py` | ✅ AUTOMATED |
| Database Integrity | `test_all_components.py` | ✅ AUTOMATED |
| JWT Login | `test_endpoints_manual.ps1` | ✅ MANUAL/AUTOMATED |
| JWT Refresh | `test_endpoints_manual.ps1` | ✅ MANUAL/AUTOMATED |
| User Profile | `test_endpoints_manual.ps1` | ✅ MANUAL/AUTOMATED |
| Auth Errors (401) | `test_endpoints_manual.ps1` | ✅ MANUAL/AUTOMATED |
| API Docs | Browser | ✅ MANUAL |
| Health Check | Browser/curl | ✅ MANUAL |

---

## Success Criteria

Your backend is **fully tested and ready** when:

- ✅ `test_all_components.py` → **11/11 tests pass (100%)**
- ✅ `test_endpoints_manual.ps1` → **5/5 JWT tests pass**
- ✅ Browser → **Swagger UI loads at /api/docs/**
- ✅ Browser → **Health endpoint returns 200 OK**
- ✅ All serializers correctly transform data
- ✅ All models create and relate properly
- ✅ JWT tokens generate and validate correctly

---

## Quick Reference Commands

```powershell
# Fresh database
Remove-Item backend/db.sqlite3 -Force
.\venv\Scripts\python.exe manage.py migrate

# Component tests
.\venv\Scripts\python.exe test_all_components.py

# Manual endpoint tests (requires running server)
.\test_endpoints_manual.ps1

# Start server
.\venv\Scripts\python.exe manage.py runserver

# Create test user
.\venv\Scripts\python.exe manage.py createsuperuser

# Run Django shell
.\venv\Scripts\python.exe manage.py shell

# View API docs
# Open browser to: http://127.0.0.1:8000/api/docs/
```

---

## Questions?

If tests fail, check:
1. Are all migrations applied? (`migrate` shows no pending)
2. Is Django 5.2 installed? (`pip list | grep Django`)
3. Is the venv activated? (terminal shows `(venv)`)
4. Is the server running? (try accessing http://127.0.0.1:8000/)
5. Do error messages mention specific models or serializers?

Each test output will tell you exactly what failed and why.
