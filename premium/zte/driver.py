"""Terminal de leitura. O único consumidor dos dados brutos é o coletor."""
import base64
import fcntl
import hashlib
import ipaddress
import os
import re
import threading
import time
from collections import deque
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

import pexpect

# Não reutilizar em outros equipamentos sem validar a CLI de cada modelo.
_HOST = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,63}")
_PORT = r"gpon-olt_[1-9][0-9]{0,2}/[1-9][0-9]{0,2}/[1-9][0-9]{0,2}"
_ONU = _PORT.replace("olt", "onu") + r":[1-9][0-9]{0,2}"
_READS = re.compile(
    rf"show (?:card|onu-type gpon|gpon profile (?:tcont|traffic)|gpon onu uncfg|ssh"
    rf"|gpon onu (?:baseinfo|state) {_PORT}|running-config(?: interface (?:{_PORT}|{_ONU}))?"
    rf"|(?:onu running config|pon power attenuation) {_ONU}|pon power onu-rx {_PORT}"
    rf"|gpon onu detail-info {_ONU}|gpon remote-onu (?:capability|equip) {_ONU})"
)
_NO_PENDING = re.compile(r"%Code\s+62310-GPONSRV\s*:\s*No related information to show\.")
_ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
_MORE = re.compile(r"(?i)-+\s*more\s*-+(?:\s*\([^\n]*?\))?[ \t\x08]*\Z")
# A OLT apaga o paginador com " \b\b \b..." e imprime o prompt na mesma linha.
_ERASE = re.compile(r"(?:[ \t]*\x08)+[ \t]*")
_USER = re.compile(r"(?m)^ZXAN>[ \t]*\Z")
# Paginador como a C300 o apaga: uma sequência exata de "\b \b" e então a linha seguinte intacta.
_PAGE = re.compile(r"(?i)[ \t]*-+\s*more\s*-+(?:[ \t]*\([^\n]*?\))?\n?(?:\x08 \x08)+")
_PRIV = re.compile(r"(?m)^ZXAN#[ \t]*\Z")
_CONFIG = re.compile(r"(?m)^ZXAN\(config[^)]*\)#[ \t]*\Z")
_PASSWORD = re.compile(r"(?i)(?:^|\n|[^\s]+@[^\s]+'s )[ \t]*password\s*:[ \t]*\Z")
_QUEUE = threading.Condition()
_TICKETS: dict[tuple, deque] = {}
_LIMIT = threading.BoundedSemaphore(2)
# Entre processos do mesmo container (painel, CLI, diagnósticos): um arquivo por equipamento.
_LOCK_DIR = Path("/tmp")
_LOCK_WAIT = 300.0


class DeviceError(RuntimeError):
    """Somente mensagens estáticas. Nunca propagar o buffer de pexpect."""


class TransportError(DeviceError):
    """O cliente OpenSSH confirmou que não consegue se comunicar com o alvo."""


class Preempted(DeviceError):
    """A coleta automática cedeu a vez a uma operação do administrador."""


class _RetryRead(DeviceError):
    pass


@contextmanager
def _device_lock(device):
    """Espera a sessão de outro processo terminar. Liberada pelo sistema se o processo morrer."""
    name = hashlib.sha256(f"{device[0]}:{device[1]}".encode()).hexdigest()[:16]
    try:
        handle = os.open(_LOCK_DIR / f"premium-olt-{name}.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    except OSError:
        raise DeviceError("Trava de sessão da OLT indisponível.") from None
    try:
        deadline = time.monotonic() + _LOCK_WAIT
        while True:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise DeviceError("Outra sessão com a OLT não terminou a tempo.") from None
                time.sleep(0.2)
        yield
    finally:
        os.close(handle)


@contextmanager
def _turn(device):
    ticket = object()
    with _QUEUE:
        queue = _TICKETS.setdefault(device, deque())
        queue.append(ticket)
        _QUEUE.wait_for(lambda: queue[0] is ticket)
    try:
        with _LIMIT, _device_lock(device):
            yield
    finally:
        with _QUEUE:
            queue.popleft()
            if not queue:
                del _TICKETS[device]
            _QUEUE.notify_all()


def allow(command):
    if type(command) is not str or not _READS.fullmatch(command):
        raise PermissionError("Comando não permitido pelo executor somente leitura.")


def _pinned_key(olt):
    try:
        content = Path(olt["known_hosts"]).read_bytes()
        host, kind, key, *_ = content.strip().split()
        hashed = hashlib.sha256(base64.b64decode(key, validate=True)).digest()
        pin = "SHA256:" + base64.b64encode(hashed).decode().rstrip("=")
        if (pin == olt["fingerprint"] and len(content.splitlines()) == 1
                and kind in (b"ssh-rsa", b"ssh-ed25519", b"ecdsa-sha2-nistp256")
                and not host.startswith(b"@")):
            return b" ".join((host, kind, key)) + b"\n"
    except (KeyError, OSError, TypeError, ValueError):
        pass
    raise DeviceError("Chave pública cadastrada ausente ou divergente.")


def _options(olt, keys):
    try:
        host = str(ipaddress.IPv4Address(olt["host"]))
        login, port, timeout = olt["username"], olt["ssh_port"], olt["timeout"]
        if (olt["driver"] != "zte-c300" or not _HOST.fullmatch(login)
                or type(port) is not int or not 1 <= port <= 65535
                or type(timeout) is not int or not 1 <= timeout <= 120):
            raise ValueError
    except (KeyError, TypeError, ValueError):
        raise DeviceError("Parâmetros SSH inválidos.") from None
    args = [
        "-F", "none", "-tt", "-e", "none", "-p", str(port),
        "-oStrictHostKeyChecking=yes", "-oUpdateHostKeys=no",
        "-oGlobalKnownHostsFile=/dev/null", f"-oUserKnownHostsFile={keys}",
        "-oPreferredAuthentications=password", "-oNumberOfPasswordPrompts=1",
        f"-oConnectTimeout={timeout}", "-oServerAliveInterval=15",
        "-oServerAliveCountMax=3", "-oClearAllForwardings=yes",
    ]
    if olt.get("legacy") is True:
        # A CPU da C300 leva ~16 s no DH de 4096 bits (group16) que o OpenSSH
        # moderno prefere e ~3 s no group14-sha256. Fixar o KEX mais leve que
        # o equipamento oferece, sem habilitar SHA-1 nem group1.
        args += ["-oHostKeyAlgorithms=+ssh-rsa", "-oCiphers=+aes128-cbc",
                 "-oKexAlgorithms=diffie-hellman-group14-sha256"]
    return args + ["-l", login, host]


class _Session:
    def __init__(self, olt, password, enable):
        self.olt, self._password, self._enable = olt, password, enable
        self._term = None
        self._next = 0.0
        self.commands = 0  # comandos enviados nesta sessão, para medir o impacto
        self._yield_to = olt.get("yield_to")  # só a coleta automática traz; operações nunca cedem

    def _check_transport(self, output):
        # LC_ALL=C no processo SSH. EOF isolado pode ser falha local, senha
        # rejeitada ou chave inválida. Nunca propagar a saída do terminal.
        target = re.escape(self.olt["host"])
        endpoint = rf"{target} port {self.olt['ssh_port']}"
        if re.search(
            rf"(?m)^(?:ssh: connect to host {endpoint}: (?:Connection refused|Connection timed out|"
            rf"No route to host|Network is unreachable|Host is down)|"
            rf"Connection reset by {endpoint}|Connection to {target} closed by remote host\.|"
            rf"Timeout, server {target} not responding\.)\r*$", output):
            raise TransportError("O transporte SSH da OLT está indisponível.") from None

    def close(self):
        if self._term is not None:
            try:
                self._term.close(force=True)
            except (OSError, pexpect.ExceptionPexpect):
                pass
            self._term = None

    def _connect(self):
        if not all(type(s) is str and 0 < len(s) <= 256 and s.isprintable()
                   for s in (self._password, self._enable)):
            raise DeviceError("Credenciais SSH indisponíveis ou inválidas.")
        key = _pinned_key(self.olt)
        with TemporaryDirectory(dir="/tmp", prefix="olt-") as folder:
            keys = Path(folder) / "known_hosts"
            keys.write_bytes(key)
            args = _options(self.olt, keys)
            try:
                self._term = pexpect.spawn(
                    "/usr/bin/ssh", args, encoding="utf-8", codec_errors="replace",
                    echo=False, timeout=self.olt["timeout"], dimensions=(48, 512),
                    env={"LC_ALL": "C", "TERM": "dumb", "PATH": "/usr/bin:/bin"},
                )
                try:
                    # O handshake legado é lento (KEX + CBC no equipamento).
                    # Dar folga e deixar o SSH comunicar a causa antes do limite.
                    self._term.expect(_PASSWORD, timeout=max(20, self.olt["timeout"] * 2))
                except pexpect.EOF:
                    self._check_transport(self._term.before)
                    raise
                self._term.sendline(self._password)
                prompt = self._term.expect([_USER, _PRIV, _CONFIG, _PASSWORD])
                if prompt == 0:
                    self._term.sendline("enable")
                    prompt = self._term.expect([_PASSWORD, _PRIV, _CONFIG, _USER])
                    if prompt == 0:
                        self._term.sendline(self._enable)
                        self._term.expect(_PRIV)
                        return
                if prompt == 1:
                    return
            except (OSError, pexpect.ExceptionPexpect):
                pass
        raise DeviceError("Falha na conexão, autenticação ou modo privilegiado.")

    def _check_yield(self):
        if self._yield_to and self._yield_to():
            self.close()
            raise Preempted("Coleta adiada: há uma operação do administrador.")

    def _receive(self, command):
        # O prazo total não se renova a cada página. Configuração completa
        # recebe uma janela maior, limitada mesmo com paginação infinita.
        full = command == "show running-config"
        deadline = time.monotonic() + self.olt["timeout"] * (12 if full else 2)
        chunks = []
        window = ""
        size = 0
        while time.monotonic() < deadline and size < 8_000_000:
            self._check_yield()  # também no meio da configuração completa
            try:
                chunk = self._term.read_nonblocking(65536, timeout=max(0, deadline-time.monotonic()))
            except pexpect.EOF:
                self._check_transport(window)
                raise
            size += len(chunk)
            chunks.append(chunk)
            # Considerar prompts/paginadores fragmentados entre leituras.
            window = (window + chunk)[-512:]
            tail = _ERASE.sub("", _ANSI.sub("", window).replace("\r", ""))
            if _MORE.search(tail):
                self._term.send(" ")
                chunks.append("\n")
                window = "\n"
            elif _CONFIG.search(tail) or _USER.search(tail) or _PASSWORD.search(tail):
                raise DeviceError("Modo de terminal incorreto ao concluir a consulta.")
            elif _PRIV.search(tail):
                raw = _ANSI.sub("", "".join(chunks)).replace("\r", "")
                raw = re.sub(r"\\\n[ \t]*", "", raw)
                raw = _PAGE.sub("", raw)  # primeiro o formato exato da C300: não toca na indentação
                raw = re.sub(r"(?i)-+\s*more\s*-+(?:[ \t]*\([^\n]*?\))?[ \t\x08]*", "", raw)
                raw = _ERASE.sub("", raw)
                raw = re.sub(r"(?m)^[ \t]+(?=ZXAN#[ \t]*\Z)", "", raw)
                raw = _PRIV.sub("", raw).strip()
                if raw.startswith(command):
                    raw = raw[len(command):].strip()
                if command == "show gpon onu uncfg" and _NO_PENDING.fullmatch(raw):
                    return raw
                error = re.search(r"(?im)^\s*%(?:Code\s+([0-9]+))?", raw)
                if error:
                    code = error[1] or "desconhecido"
                    raise DeviceError(f"Erro da CLI ZTE (código {code}).")
                if not raw:
                    raise DeviceError("Resposta sem dados.")
                return raw
        raise _RetryRead("Tempo ou volume de resposta excedido.")

    def read(self, command):
        allow(command)
        for attempt in range(2):
            self._check_yield()
            if self._term is None:
                self._connect()
            time.sleep(max(0, self._next - time.monotonic()))
            self._next = time.monotonic() + 0.5
            try:
                self.commands += 1
                self._term.sendline(command)
                return self._receive(command)
            except (_RetryRead, TransportError, OSError, pexpect.EOF, pexpect.TIMEOUT) as error:
                self.close()
                if attempt:
                    if isinstance(error, TransportError):
                        raise
                    raise DeviceError("Consulta interrompida ou sem prompt final.") from None
            except pexpect.ExceptionPexpect:
                raise DeviceError("Falha do terminal SSH.") from None


@contextmanager
def session(olt, password, enable):
    with _turn((olt["host"], olt["ssh_port"])):
        connection = _Session(olt, password, enable)
        try:
            yield connection
        finally:
            connection.close()
