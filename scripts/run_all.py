#!/usr/bin/env python3
"""
run_all.py - Complete Standalone Pipeline Runner (Zack D. Films 3D Style)

Executes:
1. generate_script.py (Gemini 2.5 Flash or rotating visceral 3D pool)
2. generate_visuals.py (Real 3D renders via online Flux/Gemini + edge-tts Andrew)
3. assemble_video.py (Clean EQ voice mastering + Faster-Whisper + Impact Karaoke Pop-in)
"""

import sys
import subprocess
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent

def get_python_executable() -> str:
    """Uses the isolated .venv python if present."""
    venv_py = SCRIPT_DIR / ".venv" / "Scripts" / "python.exe"
    if venv_py.exists():
        return str(venv_py)
    venv_py_unix = SCRIPT_DIR / ".venv" / "bin" / "python"
    if venv_py_unix.exists():
        return str(venv_py_unix)
    return sys.executable

PYTHON_BIN = get_python_executable()

def run_step(script_name: str, args: list = None):
    cmd = [PYTHON_BIN, str(SCRIPT_DIR / script_name)] + (args or [])
    print(f"\n>>> A EXECUTAR: {script_name} {' '.join(args or [])}")
    res = subprocess.run(cmd)
    if res.returncode != 0:
        print(f"\n[ERRO FATAL] O passo {script_name} falhou com o codigo {res.returncode}.")
        sys.exit(res.returncode)

def main():
    print("==================================================")
    print("   ARRANQUE DO PIPELINE AUTOMATICO YOUTUBE        ")
    print("==================================================")

    run_step("generate_script.py")
    run_step("generate_visuals.py")
    run_step("assemble_video.py")

    print("\n==================================================")
    print("   PIPELINE CONCLUIDO COM SUCESSO!                ")
    print("   Ficheiro final: yt-auto-sandbox/media/final_output.mp4")
    print("==================================================")

if __name__ == "__main__":
    main()
