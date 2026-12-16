"""Modo operacional real. Sem dependências, para todos consultarem.

Persistente: READ_ONLY=false e PREMIUM_WRITE_OLTS com os identificadores das OLTs que aceitam
configuração. READ_ONLY=true desliga toda a escrita. Cada operação continua presa a um único
equipamento pelo canal controlado, e só existe depois da confirmação com senha no painel.
"""
import os


def requested():
    return os.getenv("READ_ONLY", "true").strip().lower() == "false"


def olts():
    return frozenset(x.strip() for x in os.getenv("PREMIUM_WRITE_OLTS", "").split(",") if x.strip())


def is_open():
    return requested() and bool(olts())


def permitted(olt):
    return requested() and olt in olts()
