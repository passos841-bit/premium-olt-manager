"""Configuration boundaries shared by CLI, scheduler and HTTP."""
import ipaddress
import json
import math
import os
import re
import stat
from pathlib import Path
from urllib.parse import quote

from . import site, writegate

ROOT = Path(__file__).resolve().parents[1]
SECRETS = Path(os.getenv("SECRETS_DIR", ROOT / ".state/secrets"))
BACKUPS = Path(os.getenv("BACKUP_DIR", ROOT / ".state/backups"))
TEMPLATES = json.loads((ROOT / "templates.json").read_text(encoding="utf-8"))
_SITE, SITE_SOURCE = site.load()  # host, porta, usuário e impressão digital: configuração local, fora do Git
AMARO = dict(id="amaro", name="OLT-ZTE-COND-AMARO", manufacturer="ZTE", model="C300",
             host=_SITE["host"], ssh_port=_SITE["ssh_port"], username=_SITE["username"], driver="zte-c300",
             fingerprint=_SITE["fingerprint"],
             legacy=True, enabled=False, timeout=10, interval=900, optical_interval=1800, max_onus=128,
             optical_class="Não confirmada", rx_limit=-27.0, delta_limit=3.0)
IDENTITY = ("id", "host", "ssh_port", "username", "driver", "manufacturer", "model",
            "fingerprint", "legacy")
SLUG = re.compile(r"[a-z][a-z0-9-]{1,31}")


def validated_olt(data):
    if not isinstance(data, dict) or set(data) != set(AMARO):
        raise ValueError("Informe apenas os campos previstos no cadastro da OLT.")
    for key, pattern in {"id": SLUG, "name": r"[\w .()/\-]{1,80}", "username": r"[A-Za-z0-9][A-Za-z0-9_.-]{0,31}",
                         "fingerprint": r"SHA256:[A-Za-z0-9+/]{43}",
                         "optical_class": r"[\w +./\-]{1,40}"}.items():
        if not isinstance(data[key], str) or not re.fullmatch(pattern, data[key]) or not data[key].strip():
            raise ValueError(f"Campo inválido no cadastro da OLT ({key}).")
    for key, (low, high) in {"ssh_port": (1, 65535), "timeout": (3, 60), "interval": (300, 86400), "optical_interval": (600, 86400),
                             "max_onus": (1, 128), "rx_limit": (-45, 0), "delta_limit": (0.5, 30)}.items():
        value = data[key]
        types = (int, float) if key.endswith("_limit") else (int,)
        if type(value) not in types or not low <= value <= high or not math.isfinite(value):
            raise ValueError(f"Valor fora do intervalo permitido ({key}).")
    if type(data["legacy"]) is not bool or type(data["enabled"]) is not bool:
        raise ValueError("Opção inválida.")
    if any(data[k] != AMARO[k] for k in ("manufacturer", "model", "driver")):
        raise ValueError("Somente o driver ZTE C300 está disponível.")
    if not isinstance(data["host"], str):
        raise ValueError("Endereço de gerenciamento inválido.")
    ip = ipaddress.IPv4Address(data["host"])
    if ip.is_loopback or ip.is_multicast or ip.is_link_local or ip.is_unspecified or ip.is_reserved:
        raise ValueError("Endereço de gerenciamento inválido.")
    if data["id"] == "amaro" and any(data[k] != AMARO[k] for k in IDENTITY + ("name",)):
        raise ValueError("Identidade da AMARO protegida.")
    return data.copy()


def secret(path):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW), "r") as stream:
        info = os.fstat(stream.fileno())
        if info.st_mode & 0o077 or not stat.S_ISREG(info.st_mode) or info.st_size > 4096:
            raise PermissionError("Permissões ou tamanho do segredo inválidos.")
        value = stream.read().removesuffix("\n")
    if not value or any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise PermissionError("Segredo inválido.")
    return value


def credentials(olt, root=Path(os.getenv("DEVICE_SECRETS", SECRETS))):
    # Manual provisioning ties a secret to exactly one device, even if an
    # administrator changes inventory parameters through the panel.
    if not SLUG.fullmatch(olt["id"]):
        raise PermissionError
    directory = root / olt["id"]
    if json.loads(secret(directory / "identity.json")) != {k: olt[k] for k in IDENTITY}:
        raise PermissionError("Vínculo do equipamento inválido.")
    return (dict(olt, known_hosts=str(directory / "known_hosts")),
            secret(directory / "login"), secret(directory / "enable"))


def database_url():
    mode = os.getenv("READ_ONLY", "true").strip().lower()
    if mode != "true" and not (mode == "false" and writegate.olts()):
        raise RuntimeError("Use READ_ONLY=true, ou READ_ONLY=false com PREMIUM_WRITE_OLTS.")
    if os.getenv("PREMIUM_POSTGRES") == "1":
        password = quote(secret(SECRETS / "app_db"), safe="")
        return f"postgresql://premium:{password}@db:5432/premium"
    return os.getenv("PREMIUM_SQLITE", str(ROOT / ".state/local.sqlite3"))
