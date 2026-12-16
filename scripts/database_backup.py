"""PostgreSQL and media backup helper. Requires matching PostgreSQL client tools.
The restore target must differ from the configured application database.
"""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
from dotenv import load_dotenv
ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env", override=False, interpolate=False)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["backup", "restore"])
    parser.add_argument("--file", required=True, type=Path)
    parser.add_argument("--database", help="Separate existing empty restore database")
    parser.add_argument("--confirm-restore", action="store_true")
    parser.add_argument("--media", action="store_true", help="Also archive configured media during backup")
    args = parser.parse_args()
    source = os.environ.get("INVENTORY_DB_NAME", "smart_inventory")
    database = args.database or source
    if args.action == "restore" and (not args.confirm_restore or not args.database or database == source):
        parser.error("Restore requires --confirm-restore and --database naming a separate empty database.")
    env = os.environ.copy()
    env["PGPASSWORD"] = env.get("INVENTORY_DB_PASSWORD", "")
    common = ["-h", env.get("INVENTORY_DB_HOST", "127.0.0.1"), "-p", env.get("INVENTORY_DB_PORT", "5432"),
              "-U", env.get("INVENTORY_DB_USER", "inventory_app"), "-d", database]
    if args.action == "backup":
        if args.file.exists():
            parser.error("Choose a new backup filename to preserve the existing backup.")
        args.file.parent.mkdir(parents=True, exist_ok=True)
        command = ["pg_dump", *common, "-Fc", "-f", str(args.file)]
    else:
        if not args.file.is_file(): parser.error("Backup file is missing.")
        command = ["pg_restore", *common, "--exit-on-error", "--single-transaction", "--no-owner", "--no-acl", str(args.file)]
    if not shutil.which(command[0]): parser.error("Install matching PostgreSQL client tools and add them to PATH.")
    result = subprocess.run(command, env=env, capture_output=True)
    if result.returncode:
        raise SystemExit("Database operation failed. Check host, credentials, permissions and target database; provider output is withheld to keep credentials private.")
    if args.action == "backup" and args.media:
        media = Path(env.get("INVENTORY_MEDIA_ROOT", ROOT / "media"))
        if not media.is_absolute(): media = ROOT / media
        if media.exists(): shutil.make_archive(str(args.file) + ".media", "zip", media)
        else: print("Database backed up; no media directory was present.")
    print("Completed", args.action, args.file)

if __name__ == "__main__": main()
