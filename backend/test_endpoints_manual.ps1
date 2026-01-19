# Manual Testing Guide for LEXI JWT Endpoints
# Run this after starting the Django server: python manage.py runserver
# This script tests all 5 JWT endpoints from JWT_TESTING_GUIDE.md

# Configuration
$BASE_URL = "http://127.0.0.1:8000"
$API_BASE = "$BASE_URL/api"

# Test user credentials (from .env or database)
$USERNAME = "testuser"
$PASSWORD = "testpass123"

Write-Host "╔════════════════════════════════════════════════════════════╗" -ForegroundColor Cyan
Write-Host "║     LEXI - JWT ENDPOINT TESTING GUIDE (Manual)            ║" -ForegroundColor Cyan
Write-Host "╚════════════════════════════════════════════════════════════╝" -ForegroundColor Cyan
Write-Host ""
Write-Host "Base URL: $BASE_URL" -ForegroundColor Yellow
Write-Host "Server Status: Testing connection..." -ForegroundColor Yellow

# Test if server is running
try {
    $health = Invoke-RestMethod -Uri "$API_BASE/health/" -Method Get -ErrorAction Stop
    Write-Host "✅ Server is RUNNING and responding" -ForegroundColor Green
} catch {
    Write-Host "❌ Server is NOT running. Start it with: python manage.py runserver" -ForegroundColor Red
    Write-Host "Then run this script again." -ForegroundColor Red
    exit 1
}

Write-Host ""
Write-Host "═══════════════════════════════════════════════════════════" -ForegroundColor Cyan
Write-Host "TEST 1: POST /api/auth/login/ - Obtain JWT Tokens" -ForegroundColor Cyan
Write-Host "═══════════════════════════════════════════════════════════" -ForegroundColor Cyan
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
    
    Write-Host "✅ TEST 1 PASSED" -ForegroundColor Green
    Write-Host "Response Status: 200 OK" -ForegroundColor Green
    Write-Host ""
    Write-Host "Tokens received:" -ForegroundColor Cyan
    Write-Host "  Access Token (first 30 chars): $($ACCESS_TOKEN.Substring(0, 30))..." -ForegroundColor Cyan
    Write-Host "  Refresh Token (first 30 chars): $($REFRESH_TOKEN.Substring(0, 30))..." -ForegroundColor Cyan
    Write-Host ""
} catch {
    Write-Host "❌ TEST 1 FAILED" -ForegroundColor Red
    Write-Host "Error: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host ""
    exit 1
}

Write-Host "═══════════════════════════════════════════════════════════" -ForegroundColor Cyan
Write-Host "TEST 2: GET /api/me/ - Get Authenticated User with Valid Token" -ForegroundColor Cyan
Write-Host "═══════════════════════════════════════════════════════════" -ForegroundColor Cyan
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
    
    Write-Host "✅ TEST 2 PASSED" -ForegroundColor Green
    Write-Host "Response Status: 200 OK" -ForegroundColor Green
    Write-Host ""
    Write-Host "User Data received:" -ForegroundColor Cyan
    Write-Host "  User ID: $($meResponse.id)" -ForegroundColor Cyan
    Write-Host "  Username: $($meResponse.username)" -ForegroundColor Cyan
    Write-Host "  Email: $($meResponse.email)" -ForegroundColor Cyan
    Write-Host "  Role: $($meResponse.role)" -ForegroundColor Cyan
    Write-Host ""
} catch {
    Write-Host "❌ TEST 2 FAILED" -ForegroundColor Red
    Write-Host "Error: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host ""
}

Write-Host "═══════════════════════════════════════════════════════════" -ForegroundColor Cyan
Write-Host "TEST 3: POST /api/auth/refresh/ - Get New Access Token" -ForegroundColor Cyan
Write-Host "═══════════════════════════════════════════════════════════" -ForegroundColor Cyan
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
    
    Write-Host "✅ TEST 3 PASSED" -ForegroundColor Green
    Write-Host "Response Status: 200 OK" -ForegroundColor Green
    Write-Host ""
    Write-Host "New Access Token received:" -ForegroundColor Cyan
    Write-Host "  Token (first 30 chars): $($NEW_ACCESS_TOKEN.Substring(0, 30))..." -ForegroundColor Cyan
    Write-Host "  (Different from original: $(if ($NEW_ACCESS_TOKEN -ne $ACCESS_TOKEN) { 'Yes' } else { 'No' }))" -ForegroundColor Cyan
    Write-Host ""
} catch {
    Write-Host "❌ TEST 3 FAILED" -ForegroundColor Red
    Write-Host "Error: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host ""
}

Write-Host "═══════════════════════════════════════════════════════════" -ForegroundColor Cyan
Write-Host "TEST 4: GET /api/me/ - With Invalid Token (Should Return 401)" -ForegroundColor Cyan
Write-Host "═══════════════════════════════════════════════════════════" -ForegroundColor Cyan
Write-Host ""
Write-Host "Sending request with corrupted/invalid token..." -ForegroundColor Yellow

try {
    $invalidTokenResponse = Invoke-RestMethod -Uri "$API_BASE/me/" `
        -Method Get `
        -Headers @{
            "Authorization" = "Bearer invalid.token.here"
            "Content-Type" = "application/json"
        } `
        -ErrorAction Stop
    
    Write-Host "❌ TEST 4 FAILED - Should have returned 401 Unauthorized" -ForegroundColor Red
    Write-Host ""
} catch {
    $statusCode = $_.Exception.Response.StatusCode
    
    if ($statusCode -eq 401) {
        Write-Host "✅ TEST 4 PASSED" -ForegroundColor Green
        Write-Host "Response Status: 401 Unauthorized (Expected)" -ForegroundColor Green
        Write-Host ""
    } else {
        Write-Host "❌ TEST 4 FAILED - Expected 401, got $statusCode" -ForegroundColor Red
        Write-Host ""
    }
}

Write-Host "═══════════════════════════════════════════════════════════" -ForegroundColor Cyan
Write-Host "TEST 5: GET /api/me/ - Without Token (Should Return 401)" -ForegroundColor Cyan
Write-Host "═══════════════════════════════════════════════════════════" -ForegroundColor Cyan
Write-Host ""
Write-Host "Sending request without Authorization header..." -ForegroundColor Yellow

try {
    $noTokenResponse = Invoke-RestMethod -Uri "$API_BASE/me/" `
        -Method Get `
        -Headers @{
            "Content-Type" = "application/json"
        } `
        -ErrorAction Stop
    
    Write-Host "❌ TEST 5 FAILED - Should have returned 401 Unauthorized" -ForegroundColor Red
    Write-Host ""
} catch {
    $statusCode = $_.Exception.Response.StatusCode
    
    if ($statusCode -eq 401) {
        Write-Host "✅ TEST 5 PASSED" -ForegroundColor Green
        Write-Host "Response Status: 401 Unauthorized (Expected)" -ForegroundColor Green
        Write-Host ""
    } else {
        Write-Host "❌ TEST 5 FAILED - Expected 401, got $statusCode" -ForegroundColor Red
        Write-Host ""
    }
}

Write-Host "╔════════════════════════════════════════════════════════════╗" -ForegroundColor Cyan
Write-Host "║                  ALL TESTS COMPLETED                      ║" -ForegroundColor Cyan
Write-Host "╚════════════════════════════════════════════════════════════╝" -ForegroundColor Cyan
Write-Host ""
Write-Host "✅ If all tests above show PASSED with green checkmarks," -ForegroundColor Green
Write-Host "   then the JWT authentication system is working correctly!" -ForegroundColor Green
Write-Host ""
