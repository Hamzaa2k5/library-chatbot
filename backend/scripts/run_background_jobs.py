import os
import subprocess
import sys
import time
from pathlib import Path


def run_command(python, backend_dir, args):
    cmd = [python, "manage.py"] + args
    print(f"[jobs] {' '.join(cmd)}")
    subprocess.run(cmd, cwd=str(backend_dir), check=True)


def main():
    interval_seconds = int(os.getenv("HOLD_JOBS_INTERVAL_SECONDS", "300"))
    backend_dir = Path(__file__).resolve().parents[1]
    python = sys.executable

    print(f"[jobs] starting loop, interval={interval_seconds}s")
    while True:
        run_command(python, backend_dir, ["expire_holds"])
        run_command(python, backend_dir, ["dispatch_hold_notifications"])
        time.sleep(interval_seconds)


if __name__ == "__main__":
    main()
