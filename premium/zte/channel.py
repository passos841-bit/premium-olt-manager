"""Canal de escrita controlada para UMA operação confirmada no painel. Fechado com READ_ONLY=true.

Quando e para quem abre: premium/writegate.py.

O executor de leitura (driver.py) não muda. Este módulo acrescenta `send` numa sessão à parte,
com a mesma chave de host fixada e a mesma exclusão por equipamento, e só aceita os comandos da
prévia aprovada. Nunca repete um envio nem reconecta no meio de um bloco de configuração.

A pergunta do `reboot` observada pelo administrador na C300 AMARO é a única respondida:
"Confirm to reboot? [yes/no]:". Qualquer outra coisa interrompe e fica registrada.
"""
import re
import time
from contextlib import contextmanager
from dataclasses import dataclass

import pexpect

from .. import writegate
from . import driver, writer

# Linhas aceitas dentro do contexto da própria ONU.
_SERVICE = re.compile(r"(name|description|tcont|gemport|service-port|service|switchport-bind|flow|"
                      r"vlan-filter-mode|vlan-filter|dhcp-ip|security-mgmt) .+|wifi disable")
_REBOOT_ASK = re.compile(r"(?:reboot[ \t]*\n)?Confirm to reboot\? \[yes/no\]:")

# Só delimita o fim de uma resposta. Aceitar é outra coisa: o prompt tem de ser exatamente o esperado
# para o comando e para a ONU liberada.
_PROMPT = re.compile(r"(?m)^ZXAN(?:\([^()\r\n]{1,60}\))?#[ \t]*\Z")


# A única pergunta que o canal responde, e somente enquanto encerra a própria sessão. "yes" sai sem
# salvar: nenhum `write` é enviado.
_UNSAVED = re.compile(r"(?:exit\n)?The configuration is changed,confirm to logout without saving\? \[yes/no\]:")


def _strip_echo(text, command):
    """Retira o eco do comando, mesmo quebrado em várias linhas pela CLI."""
    i = j = 0
    while j < len(command) and i < len(text):
        if text[i] == command[j]:
            i, j = i + 1, j + 1
        elif text[i] == "\n":
            i += 1
        else:
            return text
    return text[i:].strip() if j == len(command) else text


class Closed(RuntimeError):
    """O canal não pode ser usado."""


@dataclass(frozen=True)
class Grant:
    """O que uma liberação consumida permite: um equipamento e uma lista fechada de comandos."""
    olt: str
    serial: str
    pon: str
    onu_id: int
    commands: frozenset
    removal: bool = False
    reboot: bool = False


class ControlledChannel(driver._Session):
    def __init__(self, olt, password, enable, grant):
        if not writegate.is_open():
            raise Closed("Escrita desabilitada (READ_ONLY=true).")
        if type(grant) is not Grant:
            raise Closed("Canal sem liberação.")
        if not writegate.permitted(grant.olt):
            raise Closed("OLT fora do modo operacional.")
        super().__init__(olt, password, enable)
        self.grant = grant
        self.sent = []
        self.broken = False
        self._context = None  # None, "config", "port" (porta do alvo) ou "onu" (a própria ONU)
        self._prompt = "ZXAN#"
        self.closing = None  # como a sessão terminou, para a auditoria

    def _next_context(self, command):
        """Segunda conferência, independente da prévia: onde cada comando pode ser dado.

        Só se entra na porta do alvo e na ONU do alvo. Na porta, apenas retirar ou cadastrar o alvo.
        """
        g, where = self.grant, self._context
        index = f"gpon-onu_{g.pon}:{g.onu_id}"
        if where is None and command == "configure terminal":
            return "config"
        if where is not None and command == "end":
            return None
        if where in ("port", "onu") and command == "exit":
            return "config"
        if where == "config" and command == f"interface gpon-olt_{g.pon}":
            return "port"
        if where == "config" and command in (f"interface {index}", f"pon-onu-mng {index}"):
            return "onu"
        if where == "port" and (command == f"no onu {g.onu_id}" or re.fullmatch(
                rf"onu {g.onu_id} type \S+ sn {re.escape(g.serial)}", command)):
            return "port"
        if where == "onu" and (_SERVICE.fullmatch(command) or (g.reboot and command == "reboot")):
            return "onu"
        raise Closed("Comando fora do equipamento liberado.")

    def _permit(self, command):
        g = self.grant
        removal = g.removal and command == f"no onu {g.onu_id}"
        if (type(command) is not str or command not in g.commands or not command.isprintable()
                or (writer._FORBIDDEN.match(command) and not removal and not (g.reboot and command == "reboot"))):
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
        if self.broken or not writegate.permitted(self.grant.olt):
            raise Closed("Sessão de escrita interrompida.")
        self._permit(command)
        context = self._next_context(command)
        try:
            if self._term is None:
                if command != "configure terminal":
                    raise Closed("A sessão caiu no meio do bloco. Nada é reenviado.")
                self._connect()
            time.sleep(0.2)
            self.sent.append(command)  # antes do envio: a partir daqui pode ter sido aplicado
            self.commands += 1
            self._term.sendline(command)
            output, prompt = self._answer(command)
            expected = writer.expected_prompt(command, self.grant.pon, self.grant.onu_id, self._prompt)
            if prompt != expected:
                # A resposta volta para ser registrada, mas nada mais sai por esta sessão.
                self.broken = True
                self.close()
            self._context, self._prompt = context, prompt
            return output, prompt
        except BaseException:
            self.broken = True
            self.close()
            raise

    def logout(self):
        """Encerra a sessão com `exit`. Nunca levanta erro: o provisionamento já tem o seu resultado.

        Só conversa com a OLT se nada deu errado e a sessão está fora do modo de configuração.
        Qualquer outra pergunta fica sem resposta e a conexão é apenas fechada.
        """
        if self._term is None or self.broken or self._context is not None:
            self.closing = "conexão fechada sem responder nada"
            self.close()
            return
        self.closing = "sem a resposta esperada; fechada sem responder nada"
        try:
            self._term.sendline("exit")
            deadline = time.monotonic() + self.olt["timeout"]
            buffer = ""
            while time.monotonic() < deadline and len(buffer) < 4096:
                buffer += self._term.read_nonblocking(4096, timeout=max(0, deadline - time.monotonic()))
                if _UNSAVED.fullmatch(driver._ANSI.sub("", buffer).replace("\r", "").strip()):
                    self._term.sendline("yes")
                    self.closing = "encerrada sem salvar (confirmação da OLT respondida com yes)"
                    self._term.expect(pexpect.EOF, timeout=max(1, deadline - time.monotonic()))
                    break
        except pexpect.EOF:
            if not self.closing.startswith("encerrada"):
                self.closing = "encerrada pela OLT"
        except Exception:
            pass
        finally:
            self.broken = True
            self.close()

    def _answer(self, command):
        deadline = time.monotonic() + self.olt["timeout"] * 2
        buffer = ""
        asked = False
        while time.monotonic() < deadline and len(buffer) < 65536:
            buffer += self._term.read_nonblocking(4096, timeout=max(0, deadline - time.monotonic()))
            text = driver._ERASE.sub("", driver._ANSI.sub("", buffer)).replace("\r", "")
            found = _PROMPT.search(text)
            if found:
                output = text[:found.start()].strip()
                if asked:
                    output = output.removeprefix("yes").strip()  # eco da própria resposta
                return _strip_echo(output, command), found[0].strip()
            if command == "reboot" and not asked and _REBOOT_ASK.fullmatch(text.strip()):
                asked = True
                self._term.sendline("yes")
                buffer = ""
        raise Closed("Sem prompt final.")


@contextmanager
def open_channel(olt, password, enable, grant):
    if not writegate.is_open():
        raise Closed("Escrita desabilitada (READ_ONLY=true).")
    with driver._turn((olt["host"], olt["ssh_port"])):
        channel = ControlledChannel(olt, password, enable, grant)
        try:
            yield channel
        finally:
            channel.logout()
