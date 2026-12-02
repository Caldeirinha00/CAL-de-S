#!/usr/bin/env bash
# Setup local Python virtual environment inside ./yt-auto-sandbox/scripts/.venv
# Linux/macOS Bash version

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "==> Verificando instalacao do Python..."
if ! command -v python3 &> /dev/null; then
    echo "Erro: python3 nao encontrado no PATH do sistema. Instala o Python 3.10+ primeiro."
    exit 1
fi

VENV_PATH="$SCRIPT_DIR/.venv"
if [ ! -d "$VENV_PATH" ]; then
    echo "==> Criando ambiente virtual isolado em $VENV_PATH..."
    python3 -m venv "$VENV_PATH"
else
    echo "==> Ambiente virtual ja existente em $VENV_PATH."
fi

VENV_PYTHON="$VENV_PATH/bin/python"
VENV_PIP="$VENV_PATH/bin/pip"

echo "==> Atualizando pip..."
"$VENV_PYTHON" -m pip install --upgrade pip

echo "==> Instalando dependencias de scripts/requirements.txt..."
"$VENV_PIP" install -r "$SCRIPT_DIR/requirements.txt"

echo "==> Setup do ambiente virtual concluido com sucesso!"
echo "Para ativar o venv manualmente: source ./scripts/.venv/bin/activate"
