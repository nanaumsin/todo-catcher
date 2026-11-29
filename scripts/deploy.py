"""Deploy the new image with docker compose, verify /health, roll back on failure.

Runs on the self-hosted GitHub Actions runner (Windows, macOS or Linux).
Only the standard library is used so it works with any Python 3.9+.

Environment:
  IMAGE             new image, e.g. user/todo-catcher:<sha>   (required)
  EXPECTED_VERSION  commit sha that /health must report        (required)
  HEALTH_URL        default http://127.0.0.1:8088/health
  WAIT_SECONDS      default 90
  LLM_API_KEY       passed through to the container by compose.yml
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.request

PROJECT = "todo-catcher"  # same as `name:` in compose.yml


def health_ok(payload: dict, expected_version: str) -> bool:
    return payload.get("status") == "ok" and payload.get("version") == expected_version


def rollback_plan(previous: str, new: str) -> str:
    """'restore' the previous image, or 'stop' when there is nothing different to go back to."""
    return "restore" if previous and previous != new else "stop"


def run(cmd: list[str], env: dict | None = None, check: bool = True) -> subprocess.CompletedProcess:
    print("+", " ".join(cmd), flush=True)
    result = subprocess.run(cmd, env=env, text=True, capture_output=True)
    for stream in (result.stdout, result.stderr):  # always show docker's own error message
        if stream.strip():
            print(stream.rstrip(), flush=True)
    if check and result.returncode != 0:
        raise RuntimeError(f"command failed ({result.returncode}): {' '.join(cmd[:3])}")
    return result


def compose(*args: str, image: str | None = None, check: bool = True) -> subprocess.CompletedProcess:
    env = dict(os.environ, IMAGE=image) if image else None
    return run(["docker", "compose", "-p", PROJECT, "-f", "compose.yml", *args], env=env, check=check)


def current_image() -> str:
    ids = compose("ps", "-q", "web", check=False).stdout.split()
    if not ids:
        return ""
    result = run(["docker", "inspect", "--format", "{{.Config.Image}}", ids[0]], check=False)
    return result.stdout.strip() if result.returncode == 0 else ""


def compose_up(image: str) -> None:
    compose("up", "-d", "--no-build", "web", image=image)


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
    url = os.environ.get("HEALTH_URL", "http://127.0.0.1:8088/health")
    wait = int(os.environ.get("WAIT_SECONDS", "90"))

    previous = current_image()
    print("previous image:", previous or "(none)", flush=True)

    try:
        run(["docker", "pull", image])
        compose_up(image)
        if wait_for_health(url, expected, wait):
            print("deploy ok:", image, flush=True)
            return 0
    except Exception as exc:
        print("deploy error:", exc, flush=True)

    print("deploy FAILED", flush=True)
    try:
        if rollback_plan(previous, image) == "restore":
            compose_up(previous)
            print("rolled back to", previous, flush=True)
        else:
            compose("stop", "web", check=False)  # never leave a broken new version serving
            print("no different previous image: stopped the new container", flush=True)
    except Exception as exc:
        print("rollback error:", exc, flush=True)
    return 1


if __name__ == "__main__":
    sys.exit(main())
