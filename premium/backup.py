"""Private, atomic snapshots. Never calls an OLT or reads SSH credentials."""
import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import unquote, urlsplit

from . import settings
from .db import Database
from .inventory import Inventory

NAME = re.compile(r"backup-\d{8}T\d{12}Z")
COMMON = {"inventory.json", "settings.json", "templates.json", "plans.py"}


def digest(path):
    result = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            result.update(chunk)
    return result.hexdigest()


def _manifest(folder, *, cached=False):
    marker = folder / "manifest.json"
    if (folder.is_symlink() or marker.is_symlink() or not marker.is_file()
            or marker.stat().st_size > 32768):
        raise ValueError("Manifesto ausente ou inválido.")
    manifest = json.loads(marker.read_text())
    if (not isinstance(manifest, dict) or type(manifest.get("postgres")) is not bool
            or not isinstance(manifest.get("files"), dict)
            or not isinstance(manifest.get("at"), str)
            or not datetime.fromisoformat(manifest["at"]).tzinfo):
        raise ValueError("Manifesto incompleto.")
    expected = COMMON | {"database.dump" if manifest["postgres"] else "database.sqlite3"}
    if set(manifest["files"]) != expected:
        raise ValueError("Conjunto de arquivos incompleto.")
    for name, entry in manifest["files"].items():
        path = folder / name
        # Timestamps can change during a transfer. Only the inexpensive UI
        # cache depends on them. Restore and rotation check actual content.
        if (not isinstance(entry, dict) or not isinstance(entry.get("sha256"), str)
                or not re.fullmatch("[0-9a-f]{64}", entry["sha256"])
                or not path.is_file() or path.is_symlink() or path.stat().st_size != entry.get("size")
                or (cached and path.stat().st_mtime_ns != entry.get("mtime_ns"))):
            raise ValueError("Arquivo ausente ou alterado.")
    return manifest


def verify(folder):
    manifest = _manifest(folder)
    for name, entry in manifest["files"].items():
        if digest(folder / name) != entry["sha256"]:
            raise ValueError("Falha na verificação SHA-256.")
    if manifest["postgres"]:
        subprocess.run(["pg_restore", "--list", str(folder / "database.dump")],
                       check=True, stdout=subprocess.DEVNULL, timeout=120)
    else:
        conn = sqlite3.connect((folder / "database.sqlite3").resolve().as_uri() + "?mode=ro", uri=True)
        try:
            if conn.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise ValueError("Banco inconsistente.")
            if conn.execute("PRAGMA foreign_key_check").fetchone():
                raise ValueError("Integridade referencial inválida.")
        finally:
            conn.close()
    return manifest


def _dirs(root):
    return sorted((d for d in root.glob("backup-*") if NAME.fullmatch(d.name)
                   and d.is_dir() and not d.is_symlink()), reverse=True)


def listings(root):
    # Cache only the verification at creation. A later size/mtime change
    # invalidates it without re-reading large dumps on every dashboard refresh.
    rows = []
    for folder in _dirs(root):
        try:
            item = _manifest(folder, cached=True)
            rows.append(dict(name=folder.name, at=item["at"], verified=True, postgres=item["postgres"],
                             size=sum(v["size"] for v in item["files"].values())))
        except (OSError, ValueError, TypeError, KeyError):
            rows.append(dict(name=folder.name, at=None, verified=False, size=0))
    return rows


def _dump(db, folder):
    if db.postgres:
        url = urlsplit(db.url)
        if url.hostname != "db" or url.path != "/premium" or url.username != "premium":
            raise ValueError("Destino de backup não previsto.")
        with tempfile.NamedTemporaryFile(mode="w") as stream:
            escaped = unquote(url.password).replace("\\", "\\\\").replace(":", "\\:")
            stream.write(f"db:5432:premium:premium:{escaped}\n")
            stream.flush()
            subprocess.run(["pg_dump", "--no-password", "-h", "db", "-U", "premium", "-d", "premium",
                            "-Fc", "--no-owner", "--no-acl", "--exclude-table-data=public.sessions",
                            "--exclude-table-data=public.attempts", "--exclude-table-data=public.reservations",
                            "-f", str(folder / "database.dump")],
                           env={"PATH": os.environ["PATH"], "PGPASSFILE": stream.name},
                           check=True, timeout=1800)
    else:
        destination = sqlite3.connect(folder / "database.sqlite3")
        try:
            with db.transaction() as tx:
                tx.connection.backup(destination)
            with destination:
                for table in ("sessions", "attempts", "reservations"):
                    destination.execute("DELETE FROM " + table)
            destination.execute("VACUUM")
        finally:
            destination.close()


def create(db, root=settings.BACKUPS, keep=7):
    if not 1 <= keep <= 90:
        raise ValueError("Rotação inválida.")
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    now = datetime.now(timezone.utc)
    final = root / now.strftime("backup-%Y%m%dT%H%M%S%fZ")
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        folder = Path(tmp)
        _dump(db, folder)
        inventory = Inventory(db)
        olts = inventory.olts()
        export = {o["id"]: inventory.snapshot(o["id"]) for o in olts}
        (folder / "inventory.json").write_text(json.dumps(export, ensure_ascii=False))
        (folder / "settings.json").write_text(json.dumps(dict(olts=olts, read_only=True)))
        shutil.copyfile(settings.ROOT / "templates.json", folder / "templates.json")
        shutil.copyfile(settings.ROOT / "premium/zte/plans.py", folder / "plans.py")
        files = {}
        for path in folder.iterdir():
            path.chmod(0o600)
            files[path.name] = dict(size=path.stat().st_size, mtime_ns=path.stat().st_mtime_ns,
                                    sha256=digest(path))
        (folder / "manifest.json").write_text(json.dumps(dict(at=now.isoformat(), postgres=db.postgres,
                                                               files=files), indent=2))
        verify(folder)
        folder.rename(final)
    db.audit("backup", "backup.verified", final.name)
    remaining = keep
    for old in _dirs(root):
        # A corrupt or unrelated set must never evict a known-good backup.
        try:
            metadata = verify(old)
            if (metadata["postgres"] != db.postgres
                    or {f.name for f in old.iterdir()} != set(metadata["files"]) | {"manifest.json"}):
                continue
        except (ValueError, OSError, TypeError, KeyError, sqlite3.Error, subprocess.SubprocessError):
            continue
        if remaining:
            remaining -= 1
        else:
            shutil.rmtree(old)
    return final


def restore_sqlite(folder, destination):
    if verify(folder)["postgres"]:
        raise ValueError("Use pg_restore em banco isolado.")
    # Exclusive creation prevents accidental replacement of a working database.
    fd = os.open(destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "wb") as dest, (folder / "database.sqlite3").open("rb") as src:
        shutil.copyfileobj(src, dest)
    restored = Database(destination)
    restored.init()
    with restored.transaction(write=True) as tx:
        # Block contact with devices after a restore, even if the secrets exist.
        for row in tx.all("SELECT id,settings FROM olts"):
            olt = dict(json.loads(row["settings"]), enabled=False)
            tx.execute("UPDATE olts SET status='unknown',settings=? WHERE id=?", json.dumps(olt), row["id"])


def daily():
    db = Database(settings.database_url())
    while True:
        try:
            items = [item for item in listings(settings.BACKUPS)
                     if item.get("postgres", db.postgres) == db.postgres]
            if not items or not items[0]["verified"] or time.time() - datetime.fromisoformat(
                    items[0]["at"]).timestamp() >= 86400:
                create(db)
        except Exception:
            print("Backup não concluído. Verifique banco, espaço e permissões.", flush=True)
        time.sleep(900)
