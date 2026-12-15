"""Private enrollment in a short-lived admin container with a real terminal."""
import argparse
import json
import os
import secrets
import subprocess
import sys
import tempfile
from pathlib import Path

from . import settings
from .__main__ import prompt, write_private
from .db import Database
from .service import Service
from .zte.driver import _pinned_key


def enroll_device(olt, public_key, directory):
    target = directory / olt["id"]
    if target.exists():
        raise FileExistsError("O equipamento já foi vinculado.")
    pin = _pinned_key(dict(olt, known_hosts=str(public_key)))
    endpoint = olt["host"] if olt["ssh_port"] == 22 else f'[{olt["host"]}]:{olt["ssh_port"]}'
    subprocess.run(["ssh-keygen", "-F", endpoint, "-f", public_key], check=True, stdout=subprocess.DEVNULL)
    with tempfile.TemporaryDirectory(dir=directory) as path:
        temp = Path(path)
        write_private(temp / "known_hosts", pin.decode().strip())
        write_private(temp / "identity.json", json.dumps({k: olt[k] for k in settings.IDENTITY}))
        write_private(temp / "login", prompt("Senha SSH da OLT: "))
        write_private(temp / "enable", prompt("Senha enable: "))
        temp.rename(target)


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("device").add_argument("id")
    command = sub.add_parser("mcp")
    command.add_argument("username")
    command.add_argument("--role", choices=("viewer", "operator"), default="viewer")
    args = parser.parse_args()
    service = Service(Database(settings.database_url()))
    if args.action == "device":
        olt = service.lookup(args.id)
        enroll_device(olt, Path("/run/known_hosts"), Path(os.environ["DEVICE_SECRETS"]))
        service.db.audit("cli", "device.enrolled", olt["id"])
    else:
        value = secrets.token_urlsafe(48)
        path = settings.SECRETS / "mcp.json"
        write_private(path, json.dumps({"username": args.username, "password": value}))
        try:
            service.auth.create(args.username, value, args.role, actor="cli")
        except Exception:
            path.unlink()
            raise
    print("Vínculo local criado.")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        # Only the exception class name is shown; messages could carry sensitive values.
        sys.exit("Vínculo recusado (" + type(error).__name__ + "). "
                 "Confira a conta, o cadastro, a chave pública e as permissões.")
