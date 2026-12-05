"""Launch a scoped local model process, run the bundled batch, then release the device."""
import argparse
import json
from pathlib import Path
import re
import socket
import subprocess
import sys
import time
from datetime import datetime
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener

from read_note import LocalOCR


ROOT = Path(__file__).resolve().parent
CACHE = ROOT / ".runtime"


def server_args(port, cpu):
    backend = "cpu" if cpu else "vulkan"
    binary = next((CACHE / backend).rglob("llama-server.exe"), None)
    model = CACHE / "MiniCPM-OCR-1_0-Q8_0.gguf"
    projector = CACHE / "mmproj-model-f16-4x.gguf"
    if not binary or not model.is_file() or not projector.is_file():
        raise RuntimeError("Run matching setup.ps1 first (-CPU for the CPU build).")
    hardware = ["-ngl", "0", "--no-mmproj-offload"] if cpu else ["-ngl", "99"]
    if not cpu:
        devices = subprocess.run([str(binary), "--list-devices"], capture_output=True, text=True, errors="replace")
        match = re.search(r"(Vulkan\d+): [^\n]*NVIDIA", devices.stdout + devices.stderr, re.I)
        if match:
            hardware += ["--device", match[1]]
    return [str(binary), "--model", str(model), "--mmproj", str(projector),
            "--host", "127.0.0.1", "--port", str(port), "--alias", "minicpm-ocr",
            "--ctx-size", "8192", "--parallel", "1", "--jinja", "--reasoning", "off", *hardware]


def demo(port, cpu, suite="original"):
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    out = ROOT / "runs" / stamp
    out.parent.mkdir(exist_ok=True)
    logfile = out.parent / (stamp + "-model.log")
    proc = None
    try:
        try:
            LocalOCR(port)
        except (URLError, ConnectionError):
            with socket.socket() as probe:
                if probe.connect_ex(("127.0.0.1", port)) == 0:
                    raise RuntimeError("The chosen port is already in use. Choose a different --port.")
            cmd = server_args(port, cpu)
            with logfile.open("w", encoding="utf-8") as log:
                proc = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT,
                                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            http = build_opener(ProxyHandler({}))
            for _ in range(90):
                if proc.poll() is not None:
                    raise RuntimeError(f"Model startup failed. Inspect {logfile.name}.")
                try:
                    with http.open(f"http://127.0.0.1:{port}/health", timeout=1) as response:
                        if json.load(response).get("status") == "ok":
                            break
                except (OSError, ValueError):
                    time.sleep(1)
            else:
                raise RuntimeError(f"Model startup timed out. Inspect {logfile.name}.")
        fixtures = ROOT / "demo" if suite == "original" else ROOT / "demo" / suite
        command = [sys.executable, str(ROOT / "receive.py"), "--photos", str(fixtures/"photos"),
                   "--orders", str(fixtures/"orders.json"), "--out", str(out), "--port", str(port)]
        if suite == "rescans":
            for old, new in (("07.png", "07-retake.jpg"), ("short-original.png", "short-retake.jpg"),
                             ("changed-original.png", "changed-retake.jpg")):
                command.extend(("--rescan", old, new))
        subprocess.run(command, check=True)
        subprocess.run([sys.executable, str(ROOT / "evaluate.py"), str(out), "--fixtures", str(fixtures)], check=True)
        print(f"Open {out / 'report.html'}")
    finally:
        if proc is not None and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--port", type=int, default=18499)
    cli.add_argument("--cpu", action="store_true")
    cli.add_argument("--suite", choices=("original","layouts","rescans"), default="original")
    args = cli.parse_args()
    demo(args.port, args.cpu, args.suite)
