"""Executor guardado de autorização de UMA ONU nova.

Nesta versão o único canal de escrita aceito é o simulador, conferido por tipo. O terminal SSH
real (driver.py) continua apenas com leituras e não possui método de envio de configuração.
"""
import hashlib
import re
import time

from . import parsers, plans
from .simulator import SimulatedChannel

_FORBIDDEN = re.compile(r"(?i)^\s*(no|write|reboot|reset|restore|erase|delete|clear|copy|format|shutdown|"
                        r"undo|remove|load|save)\b")
# Prompts observados na C300 AMARO em 16/12/2026. O de OMCI traz a porta e o ID da ONU.
_CONFIG, _IF, _PRIV = "ZXAN(config)#", "ZXAN(config-if)#", "ZXAN#"


class Refused(RuntimeError):
    """Nada foi enviado que altere a OLT."""


class Aborted(RuntimeError):
    """Interrompido depois de iniciar alterações. Nunca repetir nem desfazer automaticamente."""

    def __init__(self, message, *, uncertain):
        super().__init__(message)
        self.uncertain = uncertain


def phases(plan):
    """Registro e serviço em sessões de configuração separadas, com conferência entre elas."""
    commands = plans._render(plan)
    return commands[:4] + ["end"], [commands[0], *commands[4:]]


def digest(plan):
    register, service = phases(plan)
    return hashlib.sha256("\n".join(register + service).encode()).hexdigest()


def guard(command, plan):
    """Segunda barreira, independente do gerador: o comando só pode citar a porta, o ID e o serial aprovados."""
    index = f'{plan["pon"]}:{plan["onu_id"]}'
    if (type(command) is not str or not command or len(command) > 200 or not command.isprintable()
            or any(c in command for c in ";|?!`$&<>\\\"'") or _FORBIDDEN.match(command)):
        raise Refused("Comando recusado pelo executor.")
    if any(found != index for found in re.findall(r"gpon-onu_(\S*)", command)):
        raise Refused("Comando aponta para uma ONU não autorizada.")
    if any(found != plan["pon"] for found in re.findall(r"gpon-olt_(\S*)", command)):
        raise Refused("Comando aponta para uma porta não autorizada.")
    if re.match(r"\s*onu\b", command) and command != f'onu {plan["onu_id"]} type {plan["model"]} sn {plan["serial"]}':
        raise Refused("Somente o cadastro da ONU aprovada é permitido.")
    if command.startswith("interface ") and command not in (f'interface gpon-olt_{plan["pon"]}',
                                                           f"interface gpon-onu_{index}"):
        raise Refused("Interface não autorizada.")


def preflight(reader, plan, ports):
    """Leituras atuais, só da porta escolhida: a pendência continua (logo não há cadastro) e o ID está livre."""
    pon, serial, onu_id = plan["pon"], plan["serial"], plan["onu_id"]
    if pon not in ports:
        raise Refused("Porta fora do inventário.")
    try:
        waiting = parsers.pending(reader.read("show gpon onu uncfg"))
        if not any(p["serial"] == serial and p["pon"] == pon for p in waiting):
            raise Refused("A ONU não aparece mais como não autorizada nesta porta.")
        admin, registered = parsers.port_config(reader.read(f"show running-config interface gpon-olt_{pon}"), pon)
        if any(sn == serial for _, sn in registered.values()):
            raise Refused(f"Serial já cadastrado na porta {pon}.")
        if admin != "enabled":
            raise Refused("Porta GPON desativada ou em estado incerto.")
        if onu_id in registered:
            raise Refused("O ONU ID foi ocupado. Gere uma nova prévia.")
    except Refused:
        raise
    except Exception:
        raise Refused("Não foi possível conferir a situação atual na OLT.") from None


# Resposta da C300 AMARO ao primeiro `configure terminal`, observada em 16/12/2026 (operação
# b2e7ad55…). Só este texto, com este código, e só para este comando.
_BANNER = re.compile(r"%Info 20272: Enter configuration commands, one per line\.\s+End with CTRL/Z\.")


# `no onu` e o cadastro respondem ".[Successful]" (o ponto é o andamento). As demais linhas, nada.
_SUCCESS = re.compile(r"\.+\[Successful\]")
_REGISTRY = re.compile(r"no onu \d+|onu \d+ type \S+ sn \S+")


def _accepted(command, output):
    text = output.strip()
    if command == "configure terminal":
        return text == "" or bool(_BANNER.fullmatch(text))
    if _REGISTRY.fullmatch(command):
        return bool(_SUCCESS.fullmatch(text))
    return text == ""


def expected_prompt(command, pon, onu_id, previous):
    """O único prompt aceito depois de `command`, para a ONU dada."""
    if command in ("configure terminal", "exit"):
        return _CONFIG
    if command.startswith("interface "):
        return _IF
    if command.startswith("pon-onu-mng "):
        return f"ZXAN(gpon-onu-mng {pon}:{onu_id})#"
    if command == "end":
        return _PRIV
    return previous


def _send(channel, plan, commands, offset, record, check=guard):
    mode = _PRIV
    for i, command in enumerate(commands, offset):
        check(command, plan)
        expected = expected_prompt(command, plan["pon"], plan["onu_id"], mode)
        record(f"comando {i}", "enviando", command.split()[0])
        try:
            output, prompt = channel.send(command)
        except Exception:
            record(f"comando {i}", "sem resposta", "conexão perdida ou tempo excedido")
            raise Aborted(f"Sem resposta ao comando {i}. Não se sabe se foi aplicado.", uncertain=True) from None
        if prompt != expected or not _accepted(command, output):
            # Os comandos não carregam senhas; a resposta é mensagem da CLI, e é o que permite diagnosticar.
            record(f"comando {i}", "resposta inesperada", f"prompt {str(prompt)[:40]!r} saída {str(output)[:120]!r}")
            if "%Code 63865" in str(output):
                raise Aborted(f"A OLT recusou o comando {i} ({command.split()[0]}) com 63865-GPONRM, Execute error "
                              "in NP. A configuração ficou incompleta e o comando não será repetido sozinho. "
                              "Use Recuperar VEIP.", uncertain=False)
            raise Aborted(f"Resposta inesperada ao comando {i}. Execução interrompida.", uncertain=False)
        record(f"comando {i}", "confirmado", "")
        mode = prompt


def verify(reader, plan):
    """Somente leituras. Autorizada, GPON e óptica são conclusões separadas. Internet não é medida aqui."""
    index = f'{plan["pon"]}:{plan["onu_id"]}'
    result = dict(checked=False, registered=False, configured=False, template=False, gpon_state="unknown", onu_rx=None,
                  internet="nao_verificada")
    try:
        _, registered = parsers.port_config(
            reader.read(f'show running-config interface gpon-olt_{plan["pon"]}'), plan["pon"])
        result["registered"] = registered.get(plan["onu_id"]) == (plan["model"], plan["serial"])
        result["checked"] = True  # o cadastro foi lido: dá para saber se a ONU existe
        if not result["registered"]:
            return result
        details = parsers.interface(reader.read(f"show running-config interface gpon-onu_{index}"), index)
        result["configured"] = all(details[k] == plan[k] for k in ("name", "vlan", "user_vlan", "upload", "download")) \
            and len(details["services"]) == 1
        result["template"] = parsers.omci(reader.read(f"show onu running config gpon-onu_{index}"), index) \
            == plan["template"]
        states = parsers.states(reader.read(f'show gpon onu state gpon-olt_{plan["pon"]}'), plan["pon"])
        result["gpon_state"] = states.get(plan["onu_id"], {}).get("state", "unknown")
        if result["gpon_state"] == "working":
            power = parsers.optical(reader.read(f"show pon power attenuation gpon-onu_{index}"))
            result["onu_rx"] = power.get("onu_rx")
    except Exception:
        result["error"] = "Verificação incompleta. Repita a consulta."
    return result


def require_writer(channel):
    """Só o simulador ou o canal controlado, por tipo exato. Nada parecido é aceito."""
    from .channel import ControlledChannel
    if type(channel) not in (SimulatedChannel, ControlledChannel):
        raise Refused("Canal de escrita não reconhecido.")


def execute(channel, plan, ports, record, *, sleep=None):
    """Executa o plano aprovado. `record(passo, resultado, detalhe)` grava antes de prosseguir."""
    require_writer(channel)
    register, service = phases(plan)
    for command in register + service:
        guard(command, plan)  # recusa o plano inteiro antes do primeiro envio
    preflight(channel, plan, ports)
    record("conferência prévia", "aprovada", "pendência, ID e serial conferidos em todas as portas")
    index = f'{plan["pon"]}:{plan["onu_id"]}'
    try:
        _send(channel, plan, register, 1, record)
    except Aborted as error:
        if not any(command.startswith("onu ") for command in channel.sent):
            raise Refused(str(error)) from None  # parou antes do cadastro: nada mudou
        raise
    # Antes de tocar na interface da ONU, provar que o ID pertence à ONU nova e está vazio.
    try:
        _, registered = parsers.port_config(
            channel.read(f'show running-config interface gpon-olt_{plan["pon"]}'), plan["pon"])
        if registered.get(plan["onu_id"]) != (plan["model"], plan["serial"]):
            raise ValueError
        current = parsers.interface(channel.read(f"show running-config interface gpon-onu_{index}"), index)
        if current["services"] or current["upload"]:
            raise ValueError
    except Exception:
        record("conferência do cadastro", "divergente", "serviço não aplicado")
        raise Aborted("O cadastro não pôde ser confirmado no ID aprovado. Serviço não aplicado.",
                      uncertain=False) from None
    record("conferência do cadastro", "confirmada", "ID pertence à ONU aprovada e está vazio")
    from . import replacer
    replacer._wait_omci(channel, dict(pon=plan["pon"], onu_id=plan["onu_id"], gpon_state="working"),
                        record, sleep or time.sleep, new=True)
    _send(channel, plan, service, len(register) + 1, record)
    result = verify(channel, plan)
    if not (result["registered"] and result["configured"] and result["template"]):
        record("verificação final", "divergente", "")
        raise Aborted("A configuração lida difere do plano.", uncertain=False)
    record("verificação final", "configuração confirmada", f'GPON {result["gpon_state"]}')
    return result
