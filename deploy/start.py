"""Run Next.js publicly and keep FastAPI on the container's loopback interface."""

import os
import signal
import subprocess
import sys
from pathlib import Path
from threading import Event

ROOT = Path(__file__).resolve().parents[1]
BACKEND_PORT = "8000"


def main():
    stopping = Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stopping.set())

    port = os.environ.get("PORT", "10000")
    if port == BACKEND_PORT:
        raise SystemExit("PORT=8000 is reserved for FastAPI")
    origin = os.environ.get("APP_ORIGIN") or os.environ.get("RENDER_EXTERNAL_URL")
    frontend_env = {**os.environ, "TWIGGY_API_URL": "http://127.0.0.1:8000"}
    if origin:
        frontend_env["APP_ORIGIN"] = origin.rstrip("/")
        frontend_env.setdefault("MCP_PUBLIC_URL", frontend_env["APP_ORIGIN"] + "/mcp")

    children = []
    try:
        children.append(
            subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "uvicorn",
                    "app.main:app",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    BACKEND_PORT,
                    "--no-access-log",
                ],
                cwd=ROOT / "backend",
                env={**os.environ, "MCP_SERVER_URL": "http://127.0.0.1:8000/mcp"},
            )
        )
        children.append(
            subprocess.Popen(
                [
                    "node",
                    "node_modules/next/dist/bin/next",
                    "start",
                    "--hostname",
                    "0.0.0.0",
                    "--port",
                    port,
                ],
                cwd=ROOT / "frontend",
                env=frontend_env,
            )
        )
        while not stopping.wait(0.25):
            for child in children:
                if child.poll() is not None:
                    return child.returncode or 1
        return 0
    finally:
        for child in children:
            if child.poll() is None:
                child.terminate()
        for child in children:
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()


if __name__ == "__main__":
    sys.exit(main())
