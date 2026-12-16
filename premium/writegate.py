"""Quando e para qual equipamento a escrita pode existir. Sem dependências, para todos consultarem.

O equipamento autorizado está no código. O ambiente só o confirma e define até quando; não troca o alvo.
Fechado por omissão: basta faltar uma das três variáveis.
"""
import os
from datetime import datetime, timedelta, timezone

# OLT, serial, porta, ONU ID. Mudar de equipamento exige mudar o código, em fase própria.
AUTHORIZED = ("amaro", "MSTC0000A001", "1/8/16", 7)
MAX_WINDOW = timedelta(hours=4)


def requested():
    return os.getenv("READ_ONLY", "true").strip().lower() == "false"


def target():
    """O alvo autorizado, somente se PREMIUM_WRITE_TARGET=olt,serial,porta,id o repetir exatamente."""
    olt, serial, pon, onu_id = AUTHORIZED
    return AUTHORIZED if os.getenv("PREMIUM_WRITE_TARGET", "") == f"{olt},{serial},{pon},{onu_id}" else None


def until():
    """Fim da janela (PREMIUM_WRITE_UNTIL, UTC, AAAA-MM-DDTHH:MM:SSZ) ou None se ilegível."""
    try:
        return datetime.strptime(os.getenv("PREMIUM_WRITE_UNTIL", ""), "%Y-%m-%dT%H:%M:%SZ").replace(
            tzinfo=timezone.utc)
    except ValueError:
        return None


def configured():
    """Configuração de escrita aceitável. Uma janela já vencida é aceitável, mas não abre nada."""
    end = until()
    return requested() and target() is not None and end is not None and end - datetime.now(timezone.utc) <= MAX_WINDOW


def is_open():
    return configured() and datetime.now(timezone.utc) < until()


def permitted(olt, serial, pon, onu_id):
    return is_open() and (olt, serial, pon, onu_id) == AUTHORIZED
