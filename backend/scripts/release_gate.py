import os
import secrets
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"


def run(cmd, cwd, env=None):
    print(f"[release-gate] run: {' '.join(cmd)}")
    subprocess.run(cmd, cwd=str(cwd), check=True, env=env)


def wait_for_health(url, timeout_seconds=45):
    deadline = time.time() + timeout_seconds
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=3) as response:
                if response.status == 200:
                    return
        except urllib.error.URLError:
            pass
        time.sleep(1)
    raise RuntimeError(f"Service did not become healthy in time: {url}")


def main():
    python = sys.executable

    deploy_env = dict(os.environ)
    deploy_env.setdefault("DJANGO_DEBUG", "False")
    deploy_env.setdefault("DJANGO_SECRET_KEY", secrets.token_urlsafe(64))
    deploy_env.setdefault("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost,testserver")
    deploy_env.setdefault("DJANGO_CORS_ALLOW_ALL_ORIGINS", "True")
    deploy_env.setdefault("DJANGO_REQUIRE_POSTGRES", "False")
    run([python, "manage.py", "check", "--deploy"], BACKEND_DIR, env=deploy_env)

    # Freeze guard: no model changes without checked-in migrations.
    run([python, "manage.py", "makemigrations", "--check", "--dry-run"], BACKEND_DIR)

    # Regression gate.
    run(
        [
            python,
            "manage.py",
            "test",
            "accounts",
            "catalog",
            "circulation",
            "fines",
            "dashboard",
            "holds",
            "health",
            "chatbot",
            "-v",
            "1",
        ],
        BACKEND_DIR,
    )

    # ML gate (pytest-based suite for intent/entity/chat flow regression).
    run(
        [python, "-m", "pytest", "-c", "backend/ml/pytest.ini", "backend/ml/tests", "-q"],
        REPO_ROOT,
    )
    # Chatbot quality benchmark (intent/retrieval/fallback trends + report artifact).
    run([python, "scripts/eval_chatbot_benchmark.py"], BACKEND_DIR)

    # Smoke gate against live app.
    run([python, "manage.py", "migrate"], BACKEND_DIR)
    server = subprocess.Popen(
        [python, "manage.py", "runserver", "127.0.0.1:8000", "--noreload"],
        cwd=str(BACKEND_DIR),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        wait_for_health("http://127.0.0.1:8000/api/health/")
        run([python, "test_api_smoke.py"], BACKEND_DIR)
        run([python, "scripts/uat_chatbot_api.py"], BACKEND_DIR)
    finally:
        if server.poll() is None:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()

    print("[release-gate] all checks passed")


if __name__ == "__main__":
    main()
