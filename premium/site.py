"""Identidade local da OLT principal: endereço de gerenciamento, porta, usuário SSH e impressão digital da chave.

Esses valores não ficam no código nem no Git. Fontes, em ordem (só biblioteca padrão, também usada pelos scripts):

1. arquivo apontado por PREMIUM_OLT_CONFIG;
2. config/olt-amaro.json (ignorado pelo Git; modelo em config/olt-amaro.example.json);
3. vínculo já criado no volume de segredos (DEVICE_SECRETS/amaro/identity.json, somente leitura no painel).

Arquivo que existe e está inválido ou gravável por outros interrompe a subida: nunca cai em silêncio para outro valor.
Sem nenhuma fonte, valem valores fictícios que não conectam a lugar nenhum.
"""
import ipaddress
import json
import os
import re
import stat
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KEYS = ("host", "ssh_port", "username", "fingerprint")
FICTICIO = dict(host="192.0.2.10", ssh_port=22, username="usuario-olt", fingerprint="SHA256:" + "A" * 43)
_USER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,31}")
_PRINT = re.compile(r"SHA256:[A-Za-z0-9+/]{43}")


def _checked(data, path):
    try:
        found = {k: data[k] for k in KEYS}
        ip = ipaddress.IPv4Address(found["host"])
        if (ip.is_loopback or ip.is_multicast or ip.is_link_local or ip.is_unspecified or ip.is_reserved
                or type(found["ssh_port"]) is not int or not 1 <= found["ssh_port"] <= 65535
                or not _USER.fullmatch(found["username"]) or not _PRINT.fullmatch(found["fingerprint"])):
            raise ValueError
        return found
    except (KeyError, TypeError, ValueError):
        raise RuntimeError(f"Configuração da OLT inválida em {path.name}: confira host, ssh_port, username e fingerprint.") from None


def _read(path):
    """None se o arquivo não existe. Erro se existe mas é inseguro ou ilegível."""
    try:
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    except FileNotFoundError:
        return None
    except OSError:
        raise RuntimeError(f"Não foi possível abrir {path.name}.") from None
    with os.fdopen(descriptor, "r", encoding="utf-8") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o022 or info.st_size > 4096:
            raise RuntimeError(f"{path.name} precisa ser arquivo comum, pequeno e sem escrita para grupo/outros.")
        try:
            return _checked(json.load(stream), path)
        except json.JSONDecodeError:
            raise RuntimeError(f"{path.name} não é JSON válido.") from None


def load(environ=os.environ, root=ROOT):
    """(valores, origem). A origem é 'arquivo', 'vínculo' ou 'fictício'."""
    explicit = environ.get("PREMIUM_OLT_CONFIG")
    if explicit:
        found = _read(Path(explicit))
        if found is None:
            raise RuntimeError("PREMIUM_OLT_CONFIG aponta para um arquivo inexistente.")
        return found, "arquivo"
    found = _read(root / "config" / "olt-amaro.json")
    if found is not None:
        return found, "arquivo"
    secrets = Path(environ.get("DEVICE_SECRETS") or environ.get("SECRETS_DIR") or root / ".state" / "secrets")
    found = _read(secrets / "amaro" / "identity.json")
    if found is not None:
        return found, "vínculo"
    return dict(FICTICIO), "fictício"


if __name__ == "__main__":  # para scripts: python3 -m premium.site host|ssh_port|username|fingerprint
    values, origin = load()
    if len(sys.argv) != 2 or sys.argv[1] not in KEYS:
        sys.exit("uso: python3 -m premium.site " + "|".join(KEYS))
    if origin == "fictício":
        sys.exit("OLT não configurada: copie config/olt-amaro.example.json para config/olt-amaro.json e ajuste.")
    print(values[sys.argv[1]])
