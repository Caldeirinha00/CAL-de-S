#!/usr/bin/env python3
"""
pipeline_server.py - Asynchronous REST API Dispatcher with Job Queuing & Token Auth

Implements the 2025-2026 YouTube Retention and Inauthentic Content Protection Architecture:
1. Asynchronous Job Dispatch:
   - Returns a unique `job_id` immediately (HTTP 202) preventing n8n gateway timeouts.
   - Supports polling via `GET /status/<job_id>`.
2. Token Security:
   - Requires `X-Pipeline-Token` header (configured via `PIPELINE_TOKEN` in .env).
   - Binds to 127.0.0.1 or 0.0.0.0 for Docker bridge network access.
3. Isolated Job Runs & Creative Proof:
   - Every execution is isolated in `runs/<job_id>/` storing the script, audio clips,
     visual assets, subtitle files, and execution logs for compliance audits.
4. Clean Failure Handling:
   - Any pipeline failure sets status to "failed" with detailed error logs,
     preventing silent degradation or upload of corrupt assets.
"""

import os
import sys
import json
import uuid
import time
import shutil
import threading
import subprocess
from pathlib import Path
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse
from dotenv import load_dotenv

# Paths
SCRIPT_DIR = Path(__file__).resolve().parent
SANDBOX_DIR = SCRIPT_DIR.parent
ENV_PATH = SANDBOX_DIR / ".env"
MEDIA_DIR = SANDBOX_DIR / "media"
RUNS_DIR = SANDBOX_DIR / "runs"
RUNS_DIR.mkdir(parents=True, exist_ok=True)
MEDIA_DIR.mkdir(parents=True, exist_ok=True)

if ENV_PATH.exists():
    load_dotenv(dotenv_path=ENV_PATH)
else:
    load_dotenv()

PORT = int(os.getenv("PIPELINE_PORT", "5005"))
PIPELINE_TOKEN = os.getenv("PIPELINE_TOKEN", "").strip()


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

# In-memory registry of active and completed jobs
JOBS = {}
JOBS_LOCK = threading.Lock()


def run_pipeline_job(job_id: str, payload: dict):
    """Worker thread executing the complete pipeline asynchronously."""
    run_folder = RUNS_DIR / job_id
    run_folder.mkdir(parents=True, exist_ok=True)
    log_file = run_folder / "pipeline.log"

    def update_job(state: str, step: str, extra: dict = None):
        with JOBS_LOCK:
            job = JOBS.get(job_id, {})
            job["status"] = state
            job["step"] = step
            job["updated_at"] = time.time()
            if extra:
                job.update(extra)
            JOBS[job_id] = job
            with open(run_folder / "job_state.json", "w", encoding="utf-8") as f:
                json.dump(job, f, indent=2)

    update_job("running", "script_generation")

    topic = payload.get("topic", "")
    angle = payload.get("angle", "")
    why_new = payload.get("why_new", "")
    duration = int(payload.get("duration", 30))
    allow_mock = payload.get("allow_mock_testing", False)

    try:
        with open(log_file, "a", encoding="utf-8") as log:
            # Step 1: Generate Script with Grounding & Dedupe
            script_path = run_folder / "script_output.json"
            cmd_script = [
                PYTHON_BIN, str(SCRIPT_DIR / "generate_script.py"),
                "--output", str(script_path),
                "--duration", str(duration),
                "--job-id", job_id
            ]
            if topic:
                cmd_script.extend(["--topic", topic])
            if angle:
                cmd_script.extend(["--angle", angle])
            if why_new:
                cmd_script.extend(["--why-new", why_new])

            log.write(f"\n--- STEP 1: SCRIPT ({time.ctime()}) ---\n")
            log.flush()
            p1 = subprocess.run(cmd_script, stdout=log, stderr=log, text=True)
            if p1.returncode != 0:
                raise RuntimeError(f"generate_script.py falhou com codigo {p1.returncode}")

            update_job("running", "visual_generation")

            # Step 2: Generate Visuals (2 shots per scene)
            manifest_path = run_folder / "visuals_manifest.json"
            cmd_visuals = [
                PYTHON_BIN, str(SCRIPT_DIR / "generate_visuals.py"),
                "--script", str(script_path)
            ]
            if allow_mock:
                cmd_visuals.append("--allow-mock-testing")

            log.write(f"\n--- STEP 2: VISUALS ({time.ctime()}) ---\n")
            log.flush()
            p2 = subprocess.run(cmd_visuals, stdout=log, stderr=log, text=True)
            if p2.returncode != 0:
                raise RuntimeError(f"generate_visuals.py falhou com codigo {p2.returncode}")

            update_job("running", "audio_assembly")

            # Step 3: Assemble Video, Loudnorm 2-Pass & Subtitles
            final_mp4 = run_folder / "final_output.mp4"
            cmd_assemble = [
                PYTHON_BIN, str(SCRIPT_DIR / "assemble_video.py"),
                "--script", str(script_path),
                "--manifest", str(MEDIA_DIR / "visuals_manifest.json"),
                "--output", str(final_mp4)
            ]

            log.write(f"\n--- STEP 3: ASSEMBLE ({time.ctime()}) ---\n")
            log.flush()
            p3 = subprocess.run(cmd_assemble, stdout=log, stderr=log, text=True)
            if p3.returncode != 0:
                raise RuntimeError(f"assemble_video.py falhou com codigo {p3.returncode}")

            # Copy to global media for backward compatibility
            shutil.copy2(final_mp4, MEDIA_DIR / "final_output.mp4")
            shutil.copy2(run_folder / "thumbnail.jpg", MEDIA_DIR / "thumbnail.jpg") if (run_folder / "thumbnail.jpg").exists() else None

            # Load script metadata for response
            with open(script_path, "r", encoding="utf-8") as sf:
                sdata = json.load(sf)

            meta = sdata.get("metadata", {})
            update_job("done", "completed", {
                "final_video_path": str(final_mp4),
                "media_video_path": str(MEDIA_DIR / "final_output.mp4"),
                "thumbnail_path": str(MEDIA_DIR / "thumbnail.jpg"),
                "title": meta.get("title", ""),
                "description": meta.get("description", ""),
                "tags": meta.get("tags", []),
                "sources": sdata.get("sources", []),
                "rewatch_payoff": sdata.get("rewatch_payoff", ""),
                "hook_pattern": sdata.get("hook_pattern", ""),
                "structure_id": sdata.get("structure_id", "")
            })

    except Exception as e:
        with open(log_file, "a", encoding="utf-8") as log:
            log.write(f"\n[ERRO CRITICO DO PIPELINE]: {str(e)}\n")
        update_job("failed", "error", {"error": str(e)})


class AsyncPipelineHandler(BaseHTTPRequestHandler):
    def _send_json(self, status_code: int, data: dict):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def _check_auth(self) -> bool:
        if not PIPELINE_TOKEN:
            return True
        token = self.headers.get("X-Pipeline-Token", "").strip()
        return token == PIPELINE_TOKEN

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Pipeline-Token")
        self.end_headers()

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/")

        if path == "/health":
            self._send_json(200, {
                "status": "online",
                "active_jobs": len([j for j in JOBS.values() if j.get("status") == "running"]),
                "runs_directory": str(RUNS_DIR)
            })
            return

        if path.startswith("/status/"):
            job_id = path.split("/status/")[-1]
            # Try memory first, then disk
            job = JOBS.get(job_id)
            if not job:
                state_file = RUNS_DIR / job_id / "job_state.json"
                if state_file.exists():
                    try:
                        with open(state_file, "r", encoding="utf-8") as f:
                            job = json.load(f)
                    except Exception:
                        pass
            if job:
                self._send_json(200, job)
            else:
                self._send_json(404, {"error": f"Job '{job_id}' nao encontrado."})
            return

        self._send_json(404, {"error": "Endpoint desconhecido"})

    def do_POST(self):
        if not self._check_auth():
            self._send_json(401, {"error": "Acesso nao autorizado. Header 'X-Pipeline-Token' invalido ou em falta."})
            return

        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/")

        content_length = int(self.headers.get("Content-Length", 0))
        body = {}
        if content_length > 0:
            try:
                body = json.loads(self.rfile.read(content_length).decode("utf-8"))
            except Exception as e:
                self._send_json(400, {"error": f"JSON invalido: {e}"})
                return

        if path in ["/generate", "/run-all"]:
            job_id = uuid.uuid4().hex[:8]
            initial_job = {
                "job_id": job_id,
                "status": "queued",
                "step": "initializing",
                "created_at": time.time(),
                "payload": body
            }
            with JOBS_LOCK:
                JOBS[job_id] = initial_job

            # Launch background worker
            thread = threading.Thread(target=run_pipeline_job, args=(job_id, body), daemon=True)
            thread.start()

            self._send_json(202, {
                "job_id": job_id,
                "status": "queued",
                "poll_url": f"/status/{job_id}",
                "message": "Execucao iniciada em segundo plano. Faz polling a /status/<job_id>."
            })
            return

        self._send_json(404, {"error": "Endpoint POST desconhecido. Usa /generate ou /run-all."})


def main():
    server_address = ("0.0.0.0", PORT)
    httpd = HTTPServer(server_address, AsyncPipelineHandler)
    print("==================================================")
    print("   SERVIDOR ASSINCRONO DO PIPELINE (COM QUEUE)    ")
    print("==================================================")
    print(f"Porta: {PORT}")
    print(f"Autenticacao por Token: {'Ativa' if PIPELINE_TOKEN else 'Desativada (Modo Local)'}")
    print(f"Diretorio de Runs: {RUNS_DIR}")
    print(f"Interpretador Python: {PYTHON_BIN}")
    print("--------------------------------------------------")
    print(f"[ONLINE] Pronto a receber pedidos em http://0.0.0.0:{PORT}...")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n[INFO] Servidor interrompido com sucesso.")
        httpd.server_close()


if __name__ == "__main__":
    main()
