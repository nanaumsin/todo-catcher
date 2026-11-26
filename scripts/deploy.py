"""Deploy the new image with docker compose, verify /health, roll back on failure.

Runs on the self-hosted GitHub Actions runner (Windows, macOS or Linux).
Only the standard library is used so it works with any Python 3.9+.

Environment:
  IMAGE             new image, e.g. user/todo-catcher:<sha>   (required)
  EXPECTED_VERSION  commit sha that /health must report        (required)
  HEALTH_URL        default http://127.0.0.1:8000/health
  WAIT_SECONDS      default 90
  FACTCHAT_API_KEY  passed through to the container by compose.yml
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.request

PROJECT = "todo-catcher"
CONTAINER = f"{PROJECT}-web-1"


def health_ok(payload: dict, expected_version: str) -> bool:
    return payload.get("status") == "ok" and payload.get("version") == expected_version


def run(cmd: list[str], env: dict | None = None, check: bool = True) -> subprocess.CompletedProcess:
    print("+", " ".join(cmd), flush=True)
    return subprocess.run(cmd, env=env, check=check, text=True, capture_output=True)


def current_image() -> str:
    result = run(["docker", "inspect", "--format", "{{.Config.Image}}", CONTAINER], check=False)
    return result.stdout.strip() if result.returncode == 0 else ""


def compose_up(image: str) -> None:
    env = dict(os.environ, IMAGE=image)
    result = run(["docker", "compose", "-p", PROJECT, "-f", "compose.yml", "up", "-d", "--no-build", "web"], env=env, check=False)
    print(result.stdout, result.stderr, flush=True)
    if result.returncode != 0:
        raise RuntimeError("docker compose up failed")


def wait_for_health(url: str, expected: str, seconds: int) -> bool:
    deadline = time.time() + seconds
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=3) as resp:
                payload = json.loads(resp.read().decode())
            print("health:", payload, flush=True)
            if health_ok(payload, expected):
                return True
        except Exception as exc:  # server still starting
            print("health not ready:", type(exc).__name__, flush=True)
        time.sleep(3)
    return False


def main() -> int:
    image = os.environ["IMAGE"]
    expected = os.environ["EXPECTED_VERSION"]
    url = os.environ.get("HEALTH_URL", "http://127.0.0.1:8000/health")
    wait = int(os.environ.get("WAIT_SECONDS", "90"))

    previous = current_image()
    print("previous image:", previous or "(none)", flush=True)

    run(["docker", "pull", image])
    try:
        compose_up(image)
        if wait_for_health(url, expected, wait):
            print("deploy ok:", image, flush=True)
            return 0
    except RuntimeError as exc:
        print("deploy error:", exc, flush=True)

    print("deploy FAILED, rolling back", flush=True)
    if previous:
        compose_up(previous)
        print("rolled back to", previous, flush=True)
    return 1


if __name__ == "__main__":
    sys.exit(main())
