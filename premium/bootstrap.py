"""One-shot initialization of private, named Docker volumes. No network."""
import os
import secrets
import subprocess
from pathlib import Path

from .__main__ import write_private


def certificate(directory):
    key = directory / "localhost.key"
    cert = directory / "localhost.crt"
    if not key.exists():
        subprocess.run(["openssl", "genpkey", "-algorithm", "EC", "-pkeyopt",
                        "ec_paramgen_curve:P-256", "-out", key], check=True)
    if not cert.exists():
        subprocess.run(["openssl", "req", "-x509", "-new", "-key", key, "-sha256", "-days", "365",
                        "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost,IP:127.0.0.1",
                        "-out", cert], check=True)
    key.chmod(0o600)
    cert.chmod(0o644)


def initialize(root):
    os.umask(0o077)
    db = root / "bootstrap"
    app = root / "premium"
    other = [root / "backup-auth", root / "mcp-auth"]
    volumes = [app, *other, root / "backups", root / "devices"]
    for d in [db, *volumes]:
        if not d.is_dir():
            raise RuntimeError("Volume não montado.")
    db.chmod(0o700)
    if not (db / "app_db").exists():
        if any((d / "app_db").exists() for d in [app, *other]):
            raise RuntimeError("Volume do banco ausente. Restaure a credencial original.")
        write_private(db / "app_db", secrets.token_urlsafe(48))
    if not (db / "postgres_admin").exists():
        write_private(db / "postgres_admin", secrets.token_urlsafe(48))
    for d in [app, *other]:
        value = (db / "app_db").read_text().strip()
        if not (d / "app_db").exists():
            write_private(d / "app_db", value)
        elif (d / "app_db").read_text().strip() != value:
            raise RuntimeError("Os volumes não pertencem à mesma instalação.")
    certificate(app)
    for d in [db, *volumes]:
        uid = 999 if d == db else 10001
        d.chmod(0o700)
        os.chown(d, uid, uid)
        if d != root / "backups":
            for item in d.iterdir():
                if item.is_file() and not item.is_symlink():
                    os.chown(item, uid, uid)


if __name__ == "__main__":
    initialize(Path("/run"))
