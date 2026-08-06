param(
    [string]$EnvFile = "deploy/.env.prod",
    [switch]$UseMailpit,
    [switch]$SkipTeardown
)

$ErrorActionPreference = "Stop"

$repoRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..")
Set-Location $repoRoot

$python = Join-Path $repoRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    $python = "python"
}

if (-not (Test-Path $EnvFile)) {
    throw "Env file not found: $EnvFile"
}

$composeArgs = @("--env-file", $EnvFile, "-f", "deploy/docker-compose.prod.yml")
if ($UseMailpit) {
    $composeArgs = @("--profile", "mailpit") + $composeArgs
}

Write-Host "[drill] validating production env file"
& $python "backend/scripts/validate_prod_env.py" --env-file $EnvFile

Write-Host "[drill] starting db/backend/jobs"
docker compose @composeArgs up -d --build db backend jobs

Write-Host "[drill] running migrations"
docker compose @composeArgs exec -T backend python manage.py migrate

Write-Host "[drill] creating backup"
docker compose @composeArgs exec -T backend python scripts/db_backup.py --output-dir /app/backups

$backupFile = (docker compose @composeArgs exec -T backend sh -lc "ls -1t /app/backups/lexi_backup_*.dump | head -n 1").Trim()
if (-not $backupFile) {
    throw "Backup artifact not found in /app/backups"
}
Write-Host "[drill] latest backup: $backupFile"

Write-Host "[drill] restoring backup"
docker compose @composeArgs exec -T backend python scripts/db_restore.py --file $backupFile --clean

Write-Host "[drill] post-restore smoke"
docker compose @composeArgs exec -T backend python test_api_smoke.py

if (-not $SkipTeardown) {
    Write-Host "[drill] tearing down stack"
    docker compose @composeArgs down
}

Write-Host "[drill] completed successfully"
