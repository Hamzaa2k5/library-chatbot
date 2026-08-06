import argparse
import os
import subprocess
from pathlib import Path
from urllib.parse import urlparse


def parse_database_url(url):
    parsed = urlparse(url)
    if parsed.scheme not in {"postgres", "postgresql"}:
        raise ValueError("DATABASE_URL must be a postgresql:// URL")
    return {
        "dbname": parsed.path.lstrip("/"),
        "user": parsed.username or "",
        "password": parsed.password or "",
        "host": parsed.hostname or "",
        "port": str(parsed.port or 5432),
    }


def build_pg_restore_command(cfg, backup_file, clean=False, to_stdout=False):
    cmd = ["pg_restore", "--no-owner"]
    if not to_stdout:
        cmd.extend(
            [
                "-h",
                cfg["host"],
                "-p",
                cfg["port"],
                "-U",
                cfg["user"],
                "-d",
                cfg["dbname"],
            ]
        )
    if clean:
        cmd.append("--clean")
    if to_stdout:
        cmd.extend(["-f", "-"])
    cmd.append(str(backup_file))
    return cmd


def run_filtered_restore(cfg, env, backup_file, clean=False):
    pg_restore_cmd = build_pg_restore_command(cfg, backup_file, clean=clean, to_stdout=True)
    psql_cmd = [
        "psql",
        "-h",
        cfg["host"],
        "-p",
        cfg["port"],
        "-U",
        cfg["user"],
        "-d",
        cfg["dbname"],
        "-v",
        "ON_ERROR_STOP=1",
    ]

    pg_proc = subprocess.Popen(
        pg_restore_cmd,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    psql_proc = subprocess.Popen(
        psql_cmd,
        env=env,
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert pg_proc.stdout is not None
    assert psql_proc.stdin is not None

    for line in pg_proc.stdout:
        if line.strip() == "SET transaction_timeout = 0;":
            continue
        psql_proc.stdin.write(line)
    psql_proc.stdin.close()
    psql_proc.stdin = None

    pg_stderr = pg_proc.stderr.read() if pg_proc.stderr is not None else ""
    pg_rc = pg_proc.wait()
    _, psql_stderr = psql_proc.communicate()

    if pg_rc != 0:
        raise subprocess.CalledProcessError(pg_rc, pg_restore_cmd, stderr=pg_stderr)
    if psql_proc.returncode != 0:
        raise subprocess.CalledProcessError(psql_proc.returncode, psql_cmd, stderr=psql_stderr)


def main():
    parser = argparse.ArgumentParser(description="Restore PostgreSQL backup using pg_restore.")
    parser.add_argument("--file", required=True, help="Path to .dump file")
    parser.add_argument("--clean", action="store_true", help="Drop objects before restore")
    args = parser.parse_args()

    backup_file = Path(args.file)
    if not backup_file.exists():
        raise SystemExit(f"Backup file not found: {backup_file}")

    db_url = os.getenv("DATABASE_URL", "").strip()
    if not db_url:
        raise SystemExit("DATABASE_URL is required")
    cfg = parse_database_url(db_url)

    env = os.environ.copy()
    env["PGPASSWORD"] = cfg["password"]

    cmd = build_pg_restore_command(cfg, backup_file, clean=args.clean, to_stdout=False)
    first_attempt = subprocess.run(cmd, env=env, capture_output=True, text=True)
    if first_attempt.returncode == 0:
        print(f"Restore completed from: {backup_file}")
        return

    err = (first_attempt.stderr or "").strip()
    if "unrecognized configuration parameter \"transaction_timeout\"" in err:
        print(
            "Restore compatibility mode: retrying with filtered SQL stream "
            "(stripping unsupported transaction_timeout setting)."
        )
        run_filtered_restore(cfg, env, backup_file, clean=args.clean)
        print(f"Restore completed from: {backup_file}")
        return

    raise subprocess.CalledProcessError(
        first_attempt.returncode,
        cmd,
        output=first_attempt.stdout,
        stderr=first_attempt.stderr,
    )


if __name__ == "__main__":
    main()
