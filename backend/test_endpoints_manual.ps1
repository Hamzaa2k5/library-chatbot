# Manual Testing Guide for LEXI JWT Endpoints
# Run this after starting the Django server: python manage.py runserver
# This script tests all 5 JWT endpoints from TESTING_GUIDE.md

# Configuration
$BASE_URL = "http://127.0.0.1:8000"
$API_BASE = "$BASE_URL/api"

# Test user credentials (from .env or database)
$USERNAME = "testuser"
$PASSWORD = "testpass123"

Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  LEXI - JWT ENDPOINT TESTING GUIDE - Manual" -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host ""
Write-Host "Base URL: $BASE_URL" -ForegroundColor Yellow
Write-Host "Server Status: Testing connection..." -ForegroundColor Yellow

# Test if server is running
try {
    $health = Invoke-RestMethod -Uri "$API_BASE/health/" -Method Get -ErrorAction Stop
    Write-Host "OK: Server is running and responding" -ForegroundColor Green
} catch {
    Write-Host "ERROR: Server is not running. Start it with: python manage.py runserver" -ForegroundColor Red
    Write-Host "Then run this script again." -ForegroundColor Red
    exit 1
}

Write-Host ""
Write-Host "------------------------------------------------------------" -ForegroundColor Cyan
Write-Host "TEST 1: POST /api/auth/login/ - Obtain JWT tokens" -ForegroundColor Cyan
Write-Host "------------------------------------------------------------" -ForegroundColor Cyan
Write-Host ""
Write-Host "Sending credentials: username=$USERNAME, password=$PASSWORD" -ForegroundColor Yellow

try {
    $loginResponse = Invoke-RestMethod -Uri "$API_BASE/auth/login/" `
        -Method Post `
        -Headers @{"Content-Type" = "application/json"} `
        -Body (@{
            username = $USERNAME
            password = $PASSWORD
        } | ConvertTo-Json) `
        -ErrorAction Stop

    $ACCESS_TOKEN = $loginResponse.access
    $REFRESH_TOKEN = $loginResponse.refresh

    Write-Host "OK: TEST 1 passed (200 OK)" -ForegroundColor Green
    Write-Host "Tokens received:" -ForegroundColor Cyan
    $accessPreview = if ($ACCESS_TOKEN) { $ACCESS_TOKEN.Substring(0, [Math]::Min(30, $ACCESS_TOKEN.Length)) } else { "" }
    $refreshPreview = if ($REFRESH_TOKEN) { $REFRESH_TOKEN.Substring(0, [Math]::Min(30, $REFRESH_TOKEN.Length)) } else { "" }
    Write-Host ("  Access Token preview: {0}..." -f $accessPreview) -ForegroundColor Cyan
    Write-Host ("  Refresh Token preview: {0}..." -f $refreshPreview) -ForegroundColor Cyan
    Write-Host ""
} catch {
    Write-Host "ERROR: TEST 1 failed" -ForegroundColor Red
    Write-Host "Error: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host ""
    exit 1
}

Write-Host "------------------------------------------------------------" -ForegroundColor Cyan
Write-Host "TEST 2: GET /api/me/ - Authenticated user with valid token" -ForegroundColor Cyan
Write-Host "------------------------------------------------------------" -ForegroundColor Cyan
Write-Host ""
Write-Host "Sending request with Authorization header..." -ForegroundColor Yellow

try {
    $meResponse = Invoke-RestMethod -Uri "$API_BASE/me/" `
        -Method Get `
        -Headers @{
            "Authorization" = "Bearer $ACCESS_TOKEN"
            "Content-Type" = "application/json"
        } `
        -ErrorAction Stop

    Write-Host "OK: TEST 2 passed (200 OK)" -ForegroundColor Green
    Write-Host "User data received:" -ForegroundColor Cyan
    Write-Host "  User ID: $($meResponse.id)" -ForegroundColor Cyan
    Write-Host "  Username: $($meResponse.username)" -ForegroundColor Cyan
    Write-Host "  Email: $($meResponse.email)" -ForegroundColor Cyan
    Write-Host "  Role: $($meResponse.role)" -ForegroundColor Cyan
    Write-Host ""
} catch {
    Write-Host "ERROR: TEST 2 failed" -ForegroundColor Red
    Write-Host "Error: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host ""
}

Write-Host "------------------------------------------------------------" -ForegroundColor Cyan
Write-Host "TEST 3: POST /api/auth/refresh/ - New access token" -ForegroundColor Cyan
Write-Host "------------------------------------------------------------" -ForegroundColor Cyan
Write-Host ""
Write-Host "Sending refresh token..." -ForegroundColor Yellow

try {
    $refreshResponse = Invoke-RestMethod -Uri "$API_BASE/auth/refresh/" `
        -Method Post `
        -Headers @{"Content-Type" = "application/json"} `
        -Body (@{
            refresh = $REFRESH_TOKEN
        } | ConvertTo-Json) `
        -ErrorAction Stop

    $NEW_ACCESS_TOKEN = $refreshResponse.access

    Write-Host "OK: TEST 3 passed (200 OK)" -ForegroundColor Green
    $newAccessPreview = if ($NEW_ACCESS_TOKEN) { $NEW_ACCESS_TOKEN.Substring(0, [Math]::Min(30, $NEW_ACCESS_TOKEN.Length)) } else { "" }
    $isDifferent = if ($NEW_ACCESS_TOKEN -ne $ACCESS_TOKEN) { "Yes" } else { "No" }
    Write-Host ("  Token preview: {0}..." -f $newAccessPreview) -ForegroundColor Cyan
    Write-Host ("  Different from original: {0}" -f $isDifferent) -ForegroundColor Cyan
    Write-Host ""
} catch {
    Write-Host "ERROR: TEST 3 failed" -ForegroundColor Red
    Write-Host "Error: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host ""
}

Write-Host "------------------------------------------------------------" -ForegroundColor Cyan
Write-Host "TEST 4: GET /api/me/ - Invalid token should return 401" -ForegroundColor Cyan
Write-Host "------------------------------------------------------------" -ForegroundColor Cyan
Write-Host ""
Write-Host "Sending request with invalid token..." -ForegroundColor Yellow

try {
    $invalidTokenResponse = Invoke-RestMethod -Uri "$API_BASE/me/" `
        -Method Get `
        -Headers @{
            "Authorization" = "Bearer invalid.token.here"
            "Content-Type" = "application/json"
        } `
        -ErrorAction Stop

    Write-Host "ERROR: TEST 4 failed - expected 401" -ForegroundColor Red
    Write-Host ""
} catch {
    $statusCode = $_.Exception.Response.StatusCode
    if ($statusCode -eq 401) {
        Write-Host "OK: TEST 4 passed (401 Unauthorized)" -ForegroundColor Green
        Write-Host ""
    } else {
        Write-Host "ERROR: TEST 4 failed - expected 401, got $statusCode" -ForegroundColor Red
        Write-Host ""
    }
}

Write-Host "------------------------------------------------------------" -ForegroundColor Cyan
Write-Host "TEST 5: GET /api/me/ - No token should return 401" -ForegroundColor Cyan
Write-Host "------------------------------------------------------------" -ForegroundColor Cyan
Write-Host ""
Write-Host "Sending request without Authorization header..." -ForegroundColor Yellow

try {
    $noTokenResponse = Invoke-RestMethod -Uri "$API_BASE/me/" `
        -Method Get `
        -Headers @{
            "Content-Type" = "application/json"
        } `
        -ErrorAction Stop

    Write-Host "ERROR: TEST 5 failed - expected 401" -ForegroundColor Red
    Write-Host ""
} catch {
    $statusCode = $_.Exception.Response.StatusCode
    if ($statusCode -eq 401) {
        Write-Host "OK: TEST 5 passed (401 Unauthorized)" -ForegroundColor Green
        Write-Host ""
    } else {
        Write-Host "ERROR: TEST 5 failed - expected 401, got $statusCode" -ForegroundColor Red
        Write-Host ""
    }
}

Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "ALL TESTS COMPLETED" -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host ""
Write-Host "------------------------------------------------------------" -ForegroundColor Cyan
Write-Host "TEST 6: POST /api/auth/logout/ - Revoke refresh token" -ForegroundColor Cyan
Write-Host "------------------------------------------------------------" -ForegroundColor Cyan
Write-Host ""
Write-Host "Sending logout with refresh token..." -ForegroundColor Yellow

try {
    $logoutResponse = Invoke-RestMethod -Uri "$API_BASE/auth/logout/" `
        -Method Post `
        -Headers @{
            "Authorization" = "Bearer $ACCESS_TOKEN"
            "Content-Type" = "application/json"
        } `
        -Body (@{
            refresh = $REFRESH_TOKEN
        } | ConvertTo-Json) `
        -ErrorAction Stop

    Write-Host "OK: TEST 6 passed (200 OK)" -ForegroundColor Green
    Write-Host ""
} catch {
    Write-Host "ERROR: TEST 6 failed" -ForegroundColor Red
    Write-Host "Error: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host ""
}

Write-Host "If all tests above show OK, JWT authentication + logout revocation is working." -ForegroundColor Green
Write-Host ""
