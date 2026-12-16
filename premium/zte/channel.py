"""Canal de escrita controlada para UMA operação liberada. Fechado enquanto READ_ONLY=true.

O executor de leitura (driver.py) não muda. Este módulo acrescenta `send` numa sessão à parte,
com a mesma chave de host fixada e a mesma exclusão por equipamento, e só aceita os comandos da
prévia aprovada. Nunca repete um envio nem reconecta no meio de um bloco de configuração.

Os prompts e respostas do modo de configuração ainda não foram observados na C300 real.
"""
import os
import re
import time
from contextlib import contextmanager
from dataclasses import dataclass

import pexpect

from . import driver, writer

_PROMPT = re.compile(r"(?m)^ZXAN(?:\([a-z0-9_-]+\))?#[ \t]*\Z")


def target():
    """O único equipamento que o servidor aceita escrever: PREMIUM_WRITE_TARGET=serial,porta,id."""
    parts = os.getenv("PREMIUM_WRITE_TARGET", "").split(",")
    if len(parts) != 3 or not parts[2].isascii() or not parts[2].isdigit():
        return None
    return parts[0], parts[1], int(parts[2])


def enabled():
    """Duas travas independentes: READ_ONLY=false e um alvo nomeado."""
    return os.getenv("READ_ONLY", "true").strip().lower() == "false" and target() is not None


def permitted(serial, pon, onu_id):
    return enabled() and target() == (serial, pon, onu_id)


class Closed(RuntimeError):
    """O canal não pode ser usado."""


@dataclass(frozen=True)
class Grant:
    """O que uma liberação consumida permite: um equipamento e uma lista fechada de comandos."""
    serial: str
    pon: str
    onu_id: int
    commands: frozenset
    removal: bool = False


class ControlledChannel(driver._Session):
    def __init__(self, olt, password, enable, grant):
        if not enabled():
            raise Closed("Escrita desabilitada (READ_ONLY=true).")
        if type(grant) is not Grant:
            raise Closed("Canal sem liberação.")
        if not permitted(grant.serial, grant.pon, grant.onu_id):
            raise Closed("Equipamento diferente do alvo autorizado no servidor.")
        super().__init__(olt, password, enable)
        self.grant = grant
        self.sent = []
        self.broken = False

    def _permit(self, command):
        g = self.grant
        removal = g.removal and command == f"no onu {g.onu_id}"
        if (type(command) is not str or command not in g.commands or not command.isprintable()
                or (writer._FORBIDDEN.match(command) and not removal)):
            raise Closed("Comando fora da liberação.")
        if removal and command in self.sent:
            raise Closed("A desautorização só pode ser enviada uma vez.")
        if command.startswith("onu ") and (command in self.sent or not command.startswith(f"onu {g.onu_id} type ")
                                           or not command.endswith(f" sn {g.serial}")):
            raise Closed("Somente um cadastro do equipamento liberado.")

    def read(self, command):
        if self.broken:
            raise Closed("Sessão de escrita interrompida.")
        return super().read(command)

    def send(self, command):
        """Envia um comando permitido e devolve (saída, prompt). Qualquer falha fecha o canal."""
        if self.broken or not enabled():
            raise Closed("Sessão de escrita interrompida.")
        self._permit(command)
        try:
            if self._term is None:
                if command != "configure terminal":
                    raise Closed("A sessão caiu no meio do bloco. Nada é reenviado.")
                self._connect()
            time.sleep(0.2)
            self.sent.append(command)  # antes do envio: a partir daqui pode ter sido aplicado
            self.commands += 1
            self._term.sendline(command)
            return self._answer(command)
        except BaseException:
            self.broken = True
            self.close()
            raise

    def _answer(self, command):
        deadline = time.monotonic() + self.olt["timeout"] * 2
        buffer = ""
        while time.monotonic() < deadline and len(buffer) < 65536:
            buffer += self._term.read_nonblocking(4096, timeout=max(0, deadline - time.monotonic()))
            text = driver._ERASE.sub("", driver._ANSI.sub("", buffer)).replace("\r", "")
            found = _PROMPT.search(text)
            if found:
                output = text[:found.start()].strip()
                if output.startswith(command):
                    output = output[len(command):].strip()
                return output, found[0].strip()
        raise Closed("Sem prompt final.")


@contextmanager
def open_channel(olt, password, enable, grant):
    if not enabled():
        raise Closed("Escrita desabilitada (READ_ONLY=true).")
    with driver._turn((olt["host"], olt["ssh_port"])):
        channel = ControlledChannel(olt, password, enable, grant)
        try:
            yield channel
        finally:
            channel.close()
