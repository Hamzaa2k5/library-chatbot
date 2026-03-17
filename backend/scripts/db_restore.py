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

    cmd = [
        "pg_restore",
        "-h",
        cfg["host"],
        "-p",
        cfg["port"],
        "-U",
        cfg["user"],
        "-d",
        cfg["dbname"],
        "--no-owner",
    ]
    if args.clean:
        cmd.append("--clean")
    cmd.append(str(backup_file))

    subprocess.run(cmd, env=env, check=True)
    print(f"Restore completed from: {backup_file}")


if __name__ == "__main__":
    main()
