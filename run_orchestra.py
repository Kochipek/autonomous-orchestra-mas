#!/usr/bin/env python3
"""
Cross-platform (Windows / macOS / Linux) Autonomous Classical Orchestra Launcher ([JCM-05]).

Automatically detects Java/JDK on ANY operating system:
  - If Java + javac are installed (default): downloads JaCaMo 1.3.1 if needed, compiles CArtAgO/Jason
    Java sources, and launches BOTH FastAPI (WebSocket/Audio/LLM server) and real JaCaMo 1.3.1 JVM.
  - Pass --require-jacamo for strict academic/publication demos (refuses silent Python MAS fallback).
  - Pass --python-only to launch FastAPI standalone Python MAS without JVM.
  - Pass --compile-only to download JaCaMo 1.3.1 and verify Java compilation without starting servers.
"""
from __future__ import annotations

import argparse
import os
import shutil
import signal
import subprocess
import sys
import time
import urllib.request
import zipfile
from pathlib import Path
from typing import List, Optional

ROOT_DIR = Path(__file__).resolve().parent
JACAMO_DIR = ROOT_DIR / "jacamo"
RUNTIME_DIR = ROOT_DIR / ".jacamo_runtime"
JACAMO_BIN = RUNTIME_DIR / "bin" / "jacamo"
BUILD_DIR = JACAMO_DIR / "build" / "classes"
JACAMO_URL = "https://github.com/jacamo-lang/jacamo/releases/download/v1.3.1/jacamo-bin-1.3.1.zip"


def ensure_jacamo_runtime() -> Path:
    if JACAMO_BIN.exists():
        return JACAMO_BIN

    print("[JaCaMo] Downloading JaCaMo 1.3.1 runtime...", flush=True)
    RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
    zip_path = RUNTIME_DIR / "jacamo-bin-1.3.1.zip"
    urllib.request.urlretrieve(JACAMO_URL, zip_path)
    with zipfile.ZipFile(zip_path, "r") as zf:
        zf.extractall(RUNTIME_DIR)
    if os.name != "nt" and JACAMO_BIN.exists():
        JACAMO_BIN.chmod(0o755)
    print(f"[JaCaMo] Runtime ready at {JACAMO_BIN}", flush=True)
    return JACAMO_BIN


def compile_jacamo_sources(jacamo_jar: Path) -> None:
    BUILD_DIR.mkdir(parents=True, exist_ok=True)
    java_files: List[str] = [
        str(p)
        for p in sorted((JACAMO_DIR / "src" / "env" / "orchestra" / "env").glob("*.java"))
        + sorted((JACAMO_DIR / "src" / "env" / "orchestra").glob("*.java"))
    ]
    if not java_files:
        raise RuntimeError("No Java source files found under jacamo/src/env/orchestra/")

    print(f"[JaCaMo] Compiling {len(java_files)} Java source file(s)...", flush=True)
    cmd = ["javac", "-encoding", "UTF-8", "-proc:none", "-cp", str(jacamo_jar), "-d", str(BUILD_DIR), *java_files]
    subprocess.run(cmd, check=True)
    print("[JaCaMo] Java compilation succeeded.", flush=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="Launch Autonomous Classical Orchestra (JaCaMo JVM + FastAPI)")
    parser.add_argument("--host", default="127.0.0.1", help="FastAPI bind host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8000, help="FastAPI bind port (default: 8000)")
    parser.add_argument("--reload", action="store_true", help="Enable uvicorn --reload for development")
    parser.add_argument(
        "--require-jacamo",
        action="store_true",
        help="Fail fast if Java/JaCaMo JVM cannot start (prevents silent fallback to Python MAS).",
    )
    parser.add_argument(
        "--python-only",
        action="store_true",
        help="Start FastAPI in standalone Python MAS mode without launching JaCaMo JVM.",
    )
    parser.add_argument(
        "--compile-only",
        action="store_true",
        help="Download JaCaMo 1.3.1 if needed, compile Java artifacts/internal actions, then exit.",
    )
    args = parser.parse_args()

    java_exe = shutil.which("java")
    javac_exe = shutil.which("javac")
    has_jdk = bool(java_exe and javac_exe)

    if args.compile_only:
        if not has_jdk:
            print("[ERROR] java and javac must be on PATH to compile JaCaMo sources.", file=sys.stderr)
            return 1
        jar = ensure_jacamo_runtime()
        compile_jacamo_sources(jar)
        return 0

    use_jacamo = (not args.python_only) and has_jdk
    if args.require_jacamo and not use_jacamo:
        print(
            "[ERROR] --require-jacamo enabled, but JDK (java/javac) was not found on PATH.",
            file=sys.stderr,
        )
        return 1

    jacamo_jar: Optional[Path] = None
    if use_jacamo:
        try:
            jacamo_jar = ensure_jacamo_runtime()
            compile_jacamo_sources(jacamo_jar)
        except Exception as exc:
            if args.require_jacamo:
                print(f"[ERROR] Failed preparing JaCaMo 1.3.1 JVM: {exc}", file=sys.stderr)
                return 1
            print(f"[WARN] JaCaMo preparation failed ({exc}); falling back to Python MAS mode.", flush=True)
            use_jacamo = False

    env = os.environ.copy()
    if args.require_jacamo:
        env["ORCHESTRA_REQUIRE_JACAMO"] = "1"

    uvicorn_cmd = [
        sys.executable,
        "-m",
        "uvicorn",
        "prototype.backend.main:app",
        "--host",
        args.host,
        "--port",
        str(args.port),
    ]
    if args.reload:
        uvicorn_cmd.append("--reload")

    procs: List[subprocess.Popen[bytes]] = []
    try:
        print(f"[Server] Starting FastAPI on http://{args.host}:{args.port} ...", flush=True)
        server_proc = subprocess.Popen(uvicorn_cmd, cwd=str(ROOT_DIR), env=env)
        procs.append(server_proc)

        if use_jacamo and jacamo_jar is not None:
            time.sleep(1.2)
            cp = f"{BUILD_DIR}{os.pathsep}{jacamo_jar}"
            jacamo_cmd = [
                "java",
                "-Djava.awt.headless=true",
                "-cp",
                cp,
                "jacamo.infra.JaCaMoLauncher",
                "orchestra.jcm",
                "--log-conf",
                "logging.properties",
            ]
            print("[JaCaMo] Starting real JaCaMo 1.3.1 JVM (Jason + CArtAgO + Moise+)...", flush=True)
            jacamo_proc = subprocess.Popen(jacamo_cmd, cwd=str(JACAMO_DIR), env=env)
            procs.append(jacamo_proc)
        else:
            print("[Mode] Running in standalone Python MAS mode.", flush=True)

        print(f"[Ready] Open http://{args.host}:{args.port} in your browser. Press Ctrl+C to stop.", flush=True)
        while True:
            for p in procs:
                code = p.poll()
                if code is not None:
                    print(f"[Exit] Subprocess exited with code {code}; shutting down.", flush=True)
                    return code
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("\n[Stop] Shutting down orchestra processes...", flush=True)
        return 0
    finally:
        for p in reversed(procs):
            if p.poll() is None:
                try:
                    p.terminate()
                    p.wait(timeout=3)
                except Exception:
                    if os.name == "nt":
                        subprocess.run(
                            ["taskkill", "/F", "/T", "/PID", str(p.pid)],
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                        )
                    else:
                        p.kill()


if __name__ == "__main__":
    raise SystemExit(main())
