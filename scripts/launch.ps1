# BIT Launch Script for Windows 11
param(
    [switch]$NoVoice,
    [switch]$DebugLog
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

$VenvPython = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $VenvPython)) {
    Write-Host "Virtual environment not found. Running setup first..." -ForegroundColor Yellow
    & (Join-Path $PSScriptRoot "setup.ps1")
}

$ArgsList = @("-m", "bit.main")
if ($NoVoice) { $ArgsList += "--no-voice" }
if ($DebugLog) { $ArgsList += "--debug" }

Write-Host "Launching BIT..." -ForegroundColor Cyan
& $VenvPython @ArgsList
