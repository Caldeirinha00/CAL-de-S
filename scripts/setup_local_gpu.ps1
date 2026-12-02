# setup_local_gpu.ps1 - Instalação de Dependências de Vídeo Local para NVIDIA RTX 5060 (8GB Blackwell)
# Corre este script com o cabo de energia ligado.

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "  CONFIGURAÇÃO GPU LOCAL (NVIDIA RTX 5060 - 8GB VRAM)     " -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan

$VENV_PYTHON = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
$VENV_PIP = Join-Path $PSScriptRoot ".venv\Scripts\pip.exe"

if (-not (Test-Path $VENV_PYTHON)) {
    Write-Host "[ERRO] Ambiente virtual .venv não encontrado em $PSScriptRoot" -ForegroundColor Red
    exit 1
}

Write-Host "`n1. A verificar aceleração NVIDIA CUDA..." -ForegroundColor Yellow
& nvidia-smi

Write-Host "`n2. A instalar PyTorch com suporte CUDA 13.0 (arquitetura Blackwell RTX 5060)..." -ForegroundColor Yellow
& $VENV_PIP install torch torchvision --index-url https://download.pytorch.org/whl/cu130

Write-Host "`n3. A instalar Diffusers, Transformers e bibliotecas para Wan2.1 & LTX-Video..." -ForegroundColor Yellow
& $VENV_PIP install diffusers transformers accelerate sentencepiece protobuf ftfy imageio imageio-ffmpeg hf_transfer

Write-Host "`n4. A testar o gerador local..." -ForegroundColor Yellow
& $VENV_PYTHON (Join-Path $PSScriptRoot "local_video_generator.py")

Write-Host "`n==========================================================" -ForegroundColor Green
Write-Host "  TUDO PRONTO! Para ativar a RTX 5060 no pipeline:        " -ForegroundColor Green
Write-Host "  1. Abre o ficheiro .env                                 " -ForegroundColor Green
Write-Host "  2. Altera LOCAL_VIDEO_ENABLED=true                      " -ForegroundColor Green
Write-Host "==========================================================" -ForegroundColor Green
