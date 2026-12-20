# windows-setup.ps1 - automated one-shot setup for the HR assistant prototype on
# Windows (PLATFORM-STANDARDS; Persian guide: docs/GETTING-STARTED-fa.md).
#
# PS 5.1 SAFE: ASCII-only content (no em-dashes), no here-strings, CRLF endings,
# UTF-8 BOM. Keep it that way - see docs/decisions/ADR-0003-repo-tooling.md notes.
#
# Usage (Git Bash or PowerShell):
#   powershell -ExecutionPolicy Bypass -File scripts/windows-setup.ps1
# Flags:
#   -SkipDockerCheck   continue even when the Docker engine is not reachable
#   -SkipTests         skip the pytest suite at the end

param(
    [switch]$SkipDockerCheck,
    [switch]$SkipTests
)

$ErrorActionPreference = 'Continue'
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
Write-Host "== HR assistant setup (repo: $Root) ==" -ForegroundColor Cyan

function Test-Cmd($name) {
    return [bool](Get-Command $name -ErrorAction SilentlyContinue)
}

# --- 1. prerequisites ---------------------------------------------------------
Write-Host "`n[1/7] checking prerequisites" -ForegroundColor Yellow
$missing = @()
foreach ($cmd in @('uv', 'node', 'npm', 'git')) {
    if (Test-Cmd $cmd) { Write-Host "  ok      : $cmd" } else { $missing += $cmd }
}
if (-not (Test-Cmd 'docker')) { Write-Host "  MISSING : docker (Docker Desktop)" -ForegroundColor Red; $missing += 'docker-desktop' }
if (-not (Test-Cmd 'make'))   { Write-Host "  MISSING : make (GNU make)" -ForegroundColor Red; $missing += 'make' }

if ($missing.Count -gt 0) {
    if (Test-Cmd 'choco') {
        $join = $missing -join ', '
        Write-Host "  installing missing tools via Chocolatey: $join" -ForegroundColor Yellow
        Write-Host "  (docker-desktop needs an ADMIN window - install it manually, see the guide)" -ForegroundColor Yellow
        $light = $missing | Where-Object { $_ -notin @('docker-desktop') }
        if ($light.Count -gt 0) { choco install $light -y --no-progress }
    } else {
        Write-Host "  Chocolatey not found - install manually: uv https://docs.astral.sh/uv, Node 20+, Docker Desktop, make (see docs/GETTING-STARTED-fa.md)" -ForegroundColor Red
    }
}

# --- 2. .env --------------------------------------------------------------------
Write-Host "`n[2/7] environment file" -ForegroundColor Yellow
if (-not (Test-Path "$Root\.env")) {
    Copy-Item "$Root\.env.example" "$Root\.env"
    Write-Host "  created .env from .env.example" -ForegroundColor Green
    Write-Host "  >> OPEN .env AND FILL the LLM section (LLM_PROVIDER / OPENAI_COMPAT_* or ANTHROPIC_*)" -ForegroundColor Yellow
} else {
    Write-Host "  .env exists - left untouched"
}

# --- 3. dependencies ------------------------------------------------------------
Write-Host "`n[3/7] backend (uv sync) + frontend (npm install)" -ForegroundColor Yellow
uv sync --project backend --all-extras
Push-Location frontend
npm install
Pop-Location

# --- 4. docker images (mirror fallback for sanctioned regions) -------------------
Write-Host "`n[4/7] docker images" -ForegroundColor Yellow
$images = @(
    'pgvector/pgvector:0.8.7-pg18-trixie',
    'python:3.12-slim',
    'node:22-alpine',
    'nginx:alpine'
)
$dockerOk = $false
try {
    docker version *> $null
    if ($LASTEXITCODE -eq 0) { $dockerOk = $true }
} catch { }
if (-not $dockerOk -and (Test-Path 'C:\Program Files\Docker\Docker\Docker Desktop.exe')) {
    Write-Host "  Docker engine down - starting Docker Desktop automatically..." -ForegroundColor Yellow
    Start-Process 'C:\Program Files\Docker\Docker\Docker Desktop.exe'
    for ($i = 0; $i -lt 40; $i++) {
        Start-Sleep -Seconds 6
        docker version *> $null
        if ($LASTEXITCODE -eq 0) { $dockerOk = $true; Write-Host "  engine up after ~$([math]::Round($i * 6))s"; break }
    }
    if (-not $dockerOk) { Write-Host "  engine still down after 240s" -ForegroundColor Red }
}
if (-not $dockerOk -and -not $SkipDockerCheck) {
    Write-Host "  Docker engine not reachable - start Docker Desktop and re-run this script." -ForegroundColor Red
    Write-Host "  (the rest of the setup - deps, tests, frontend - is still usable without docker)" -ForegroundColor Yellow
}
if ($dockerOk) {
    foreach ($img in $images) {
        $exists = docker images -q $img
        if ($exists) { Write-Host "  cached: $img"; continue }
        Write-Host "  pulling ${img} - direct first, then mirror fallback"
        docker pull $img *> $null
        if ($LASTEXITCODE -ne 0) {
            docker pull "docker.arvancloud.ir/$img" *> $null
            if ($LASTEXITCODE -eq 0) { docker tag "docker.arvancloud.ir/$img" $img }
            else {
                docker pull "docker.1ms.run/$img" *> $null
                if ($LASTEXITCODE -eq 0) { docker tag "docker.1ms.run/$img" $img }
                else { Write-Host "  FAILED to pull ${img} - check network and mirrors" -ForegroundColor Red }
            }
        }
    }
}

# --- 5. stack up ------------------------------------------------------------------
if ($dockerOk) {
    Write-Host "`n[5/7] docker compose up --build -d --wait" -ForegroundColor Yellow
    docker compose -f infra/docker-compose.yml up -d --build --wait
    if ($LASTEXITCODE -ne 0) {
        Write-Host "  COMPOSE FAILED - last log lines:" -ForegroundColor Red
        docker compose -f infra/docker-compose.yml logs --tail 15 api frontend postgres
        exit 1
    }
    docker compose -f infra/docker-compose.yml ps
    Write-Host "  verifying endpoints..." -ForegroundColor Yellow
    $apiOk = $false
    try {
        $health = Invoke-WebRequest -Uri 'http://localhost:8000/health' -UseBasicParsing -TimeoutSec 8
        $apiOk = ($health.StatusCode -eq 200)
    } catch { }
    $feOk = $false
    try {
        $fe = Invoke-WebRequest -Uri 'http://localhost:5173/' -UseBasicParsing -TimeoutSec 8
        $feOk = ($fe.StatusCode -eq 200)
    } catch { }
    if ($apiOk -and $feOk) {
        Write-Host "  VERIFIED: api :8000 healthy AND frontend :5173 serving" -ForegroundColor Green
    } else {
        Write-Host "  PROBLEM: api ok=$apiOk  frontend ok=$feOk" -ForegroundColor Red
        Write-Host "  diagnostics:" -ForegroundColor Yellow
        docker compose -f infra/docker-compose.yml ps
        docker compose -f infra/docker-compose.yml logs --tail 20 frontend api
        exit 1
    }
}

# --- 6. data ----------------------------------------------------------------------
Write-Host "`n[6/7] migrations + synthetic data + demo people" -ForegroundColor Yellow
uv run --project backend alembic -c backend/alembic.ini upgrade head
uv run --project backend python -m data.synthetic.generate
uv run --project backend python -m hr_assistant.platform.db.seed

# --- 7. tests ----------------------------------------------------------------------
if (-not $SkipTests) {
    Write-Host "`n[7/7] test suite" -ForegroundColor Yellow
    # the integration tests use their own database (hr_test) - create it first
    uv run --project backend python scripts/ensure_db.py
    Push-Location backend
    uv run pytest
    uv run pytest ../data/tests
    Pop-Location
}

Write-Host "`n== SETUP COMPLETE ==" -ForegroundColor Cyan
Write-Host "next steps:"
Write-Host "  - open the frontend : http://localhost:5173  (the demo accounts are listed on the login page)"
Write-Host "  - api docs          : http://localhost:8000/docs"
Write-Host "  - health            : http://localhost:8000/health"
Write-Host "  - F1 and F2 demo    : uv run --project backend python eval/demo_f1.py"
Write-Host "  - stop the stack    : make down"
