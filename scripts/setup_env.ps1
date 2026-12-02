# Setup local Python virtual environment inside ./yt-auto-sandbox/scripts/.venv
# Windows PowerShell version

$ErrorActionPreference = "Stop"

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $scriptDir

Write-Host "==> Verificando instalacao do Python..." -ForegroundColor Cyan
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Write-Error "Python nao encontrado no PATH do sistema. Instala o Python 3.10+ primeiro."
    exit 1
}

$venvPath = Join-Path $scriptDir ".venv"
if (-not (Test-Path $venvPath)) {
    Write-Host "==> Criando ambiente virtual isolado em $venvPath..." -ForegroundColor Green
    python -m venv $venvPath
} else {
    Write-Host "==> Ambiente virtual ja existente em $venvPath." -ForegroundColor Yellow
}

$venvPython = Join-Path $venvPath "Scripts\python.exe"
$venvPip = Join-Path $venvPath "Scripts\pip.exe"

Write-Host "==> Atualizando pip..." -ForegroundColor Green
& $venvPython -m pip install --upgrade pip

Write-Host "==> Instalando dependencias de scripts/requirements.txt..." -ForegroundColor Green
& $venvPip install -r (Join-Path $scriptDir "requirements.txt")

Write-Host "==> Setup do ambiente virtual concluido com sucesso!" -ForegroundColor Green
Write-Host "Para ativar o venv manualmente: & .\scripts\.venv\Scripts\Activate.ps1" -ForegroundColor Cyan
