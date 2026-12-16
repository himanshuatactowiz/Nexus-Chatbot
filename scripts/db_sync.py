"""Backup and restore MongoDB collections using MONGODB_URI and MONGODB_DB_NAME from .env."""

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys

import bson

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.core.config import settings
from app.database.connection import MongoDatabase

DEFAULT_BACKUP_DIR = ROOT_DIR / "data" / "db_backup"
BATCH_SIZE = 1000


def _get_admin_mongo() -> MongoDatabase:
    """Create a MongoDatabase using MONGODB_ADMIN_URI (never loaded by the app)."""
    admin_uri = os.getenv("MONGODB_ADMIN_URI", "").strip()
    if admin_uri:
        return MongoDatabase(uri=admin_uri, db_name=settings.mongodb_db_name)
    print(
        "Warning: MONGODB_ADMIN_URI is not set; falling back to MONGODB_URI.",
        file=sys.stderr,
    )
    return MongoDatabase()


def backup(backup_dir: Path) -> None:
    """Dump all non-system collections from the configured MongoDB database to BSON files."""
    mongo = _get_admin_mongo()
    try:
        db = mongo.get_database()
        collections = sorted(
            name for name in db.list_collection_names() if not name.startswith("system.")
        )
        backup_dir.mkdir(parents=True, exist_ok=True)

        summary: dict[str, int] = {}
        print(f"Backing up database '{mongo.db_name}' to {backup_dir} ...")

        for name in collections:
            out_file = backup_dir / f"{name}.bson"
            count = 0
            with out_file.open("wb") as fh:
                for doc in db[name].find():
                    fh.write(bson.encode(doc))
                    count += 1
            summary[name] = count
            print(f"  - {name}: {count} document(s)")

        meta = {
            "db_name": mongo.db_name,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "collections": summary,
        }
        (backup_dir / "metadata.json").write_text(
            json.dumps(meta, indent=2), encoding="utf-8"
        )
        print(f"Backup complete ({len(collections)} collections).")
    finally:
        mongo.close()


def restore(backup_dir: Path, drop_existing: bool = True) -> None:
    """Restore BSON collection dumps into the MongoDB database configured in .env."""
    if not backup_dir.exists():
        raise FileNotFoundError(f"Backup directory not found: {backup_dir}")

    bson_files = sorted(backup_dir.glob("*.bson"))
    if not bson_files:
        raise FileNotFoundError(f"No .bson files found in: {backup_dir}")

    mongo = _get_admin_mongo()
    try:
        db = mongo.get_database()
        print(f"Restoring {len(bson_files)} collection(s) into '{mongo.db_name}' ...")

        for bson_file in bson_files:
            name = bson_file.stem
            if drop_existing:
                db[name].drop()

            batch: list[dict] = []
            total = 0
            with bson_file.open("rb") as fh:
                for doc in bson.decode_file_iter(fh):
                    batch.append(doc)
                    if len(batch) >= BATCH_SIZE:
                        db[name].insert_many(batch)
                        total += len(batch)
                        batch.clear()
                if batch:
                    db[name].insert_many(batch)
                    total += len(batch)

            print(f"  - {name}: {total} document(s) restored")

        print("Restore complete.")
    finally:
        mongo.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="MongoDB backup and restore utility.")
    parser.add_argument("action", choices=["backup", "restore"], help="Operation to run.")
    parser.add_argument(
        "--dir",
        type=Path,
        default=DEFAULT_BACKUP_DIR,
        help=f"Backup directory (default: {DEFAULT_BACKUP_DIR})",
    )
    parser.add_argument(
        "--no-drop",
        action="store_true",
        help="Do not drop existing collections before restoring.",
    )
    args = parser.parse_args()

    if not settings.mongodb_uri:
        print("Error: MONGODB_URI is not set in .env.", file=sys.stderr)
        sys.exit(1)

    if args.action == "backup":
        backup(args.dir)
    else:
        restore(args.dir, drop_existing=not args.no_drop)


if __name__ == "__main__":
    main()
