# BIT Setup Script for Windows 11
param(
    [switch]$SkipPlaywright
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

Write-Host "=== BIT Desktop Assistant Setup ===" -ForegroundColor Cyan

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Host "[1/4] Creating Python virtual environment (.venv)..." -ForegroundColor Yellow
    python -m venv .venv
} else {
    Write-Host "[1/4] Virtual environment already exists." -ForegroundColor Green
}

$VenvPython = Join-Path $ProjectRoot ".venv\Scripts\python.exe"

Write-Host "[2/4] Installing Python dependencies..." -ForegroundColor Yellow
& $VenvPython -m pip install --upgrade pip
& $VenvPython -m pip install -r requirements.txt

if (-not $SkipPlaywright) {
    Write-Host "[3/4] Installing Playwright Chromium browser..." -ForegroundColor Yellow
    & $VenvPython -m playwright install chromium
} else {
    Write-Host "[3/4] Skipping Playwright browser install." -ForegroundColor Gray
}

if (-not (Test-Path ".env")) {
    Write-Host "[4/4] Creating .env from .env.example..." -ForegroundColor Yellow
    Copy-Item ".env.example" ".env"
    Write-Host "Please edit .env to add your OPENAI_API_KEY (optional) or adjust Ollama/voice settings." -ForegroundColor Cyan
} else {
    Write-Host "[4/4] .env file already exists." -ForegroundColor Green
}

Write-Host "Setup complete! Launch BIT with: .\scripts\launch.ps1" -ForegroundColor Green
