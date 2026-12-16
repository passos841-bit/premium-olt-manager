"""Desautorização e restauração de UMA ONU existente, somente no simulador.

O backup só é aceito quando as linhas lidas da OLT são exatamente as que um template versionado
gera. Qualquer linha a mais ou referência externa significa que não há restauração integral.
"""
import hashlib
import json
import re

import time

from . import parsers, plans, writer
from .driver import DeviceError, TransportError
from .writer import Aborted, Refused

PHASES = ("deprovision", "register", "service")
# Linhas que carregam serviço. Numa ONU recém-cadastrada, qualquer outra linha é tratada como
# padrão do equipamento. Os padrões reais da C300 ainda não foram observados.
_SERVICE = re.compile(r"(?i)^(tcont|gemport|service-port|service|switchport-bind|switchport|flow|vlan-filter-mode|"
                      r"vlan-filter|vlan|dhcp-ip|wan-ip|wan|pppoe|ip-host|tr069-mgmt|security-mgmt)\b")
_LABEL = re.compile(r"^(name|description)\b")
ONLINE_TRIES, ONLINE_WAIT = 30, 10.0        # até 5 minutos: a ONU passa por syncMib ao voltar
DISCOVERY_TRIES, DISCOVERY_WAIT = 30, 10.0
CHECK_TRIES = 6


def block(raw, head):
    """Linhas de um bloco de configuração, sem o cabeçalho. None quando o bloco não aparece."""
    lines = raw.splitlines()
    for start, line in enumerate(lines):
        if line.strip() == head:
            body = []
            for item in lines[start + 1:]:
                if item.strip() in ("!", "end", "exit") or item.startswith("ZXAN"):
                    break
                if item.strip():
                    body.append(" ".join(item.split()) if not item.strip().startswith(("name ", "description "))
                                else item.strip())
            return body
    return None


def _index(backup):
    return f'{backup["pon"]}:{backup["onu_id"]}'


def commands(backup):
    pon, index = backup["pon"], _index(backup)
    port = ["configure terminal", f"interface gpon-olt_{pon}"]
    return dict(
        deprovision=[*port, f'no onu {backup["onu_id"]}', "exit", "end"],
        register=[*port, backup["registration"], "exit", "end"],
        service=["configure terminal", f"interface gpon-onu_{index}", *backup["interface"], "exit",
                 f"pon-onu-mng gpon-onu_{index}", *backup["omci"], "exit", "end"])


def digest(backup):
    keys = ("serial", "pon", "onu_id", "registration", "interface", "omci")
    content = [{k: backup[k] for k in keys}, commands(backup)]
    return hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()


def guard(command, backup, phase):
    """Lista fechada por etapa, mais conferências independentes do gerador."""
    pon, index, onu_id = backup["pon"], _index(backup), backup["onu_id"]
    removal = phase == "deprovision" and command == f"no onu {onu_id}"
    if (type(command) is not str or not command or len(command) > 200 or not command.isprintable()
            or any(c in command for c in ";|?!`$&<>\\\"'")
            or (writer._FORBIDDEN.match(command) and not removal)):
        raise Refused("Comando recusado pelo executor.")
    if (any(found != index for found in re.findall(r"gpon-onu_(\S*)", command))
            or any(found != pon for found in re.findall(r"gpon-olt_(\S*)", command))):
        raise Refused("Comando aponta para outro equipamento.")
    if command.startswith("onu ") and command != backup["registration"]:
        raise Refused("Somente o cadastro original é permitido.")
    if command not in commands(backup)[phase]:
        raise Refused("Comando fora da prévia aprovada.")


def _ports(reader, ports):
    return {pon: parsers.port_config(reader.read(f"show running-config interface gpon-olt_{pon}"), pon)
            for pon in sorted(ports)}


def capture(reader, pon, onu_id, serial, ports):
    """Backup integral por leitura. Recusa tudo o que não puder ser reproduzido linha a linha."""
    if serial in plans.PROTECTED:
        raise Refused("Serial de referência protegido.")
    if pon not in ports:
        raise Refused("Porta fora do inventário.")
    index = f"{pon}:{onu_id}"
    try:
        configs = _ports(reader, ports)
        admin, registered = configs[pon]
        if admin != "enabled" or registered.get(onu_id, ("", ""))[1] != serial:
            raise Refused("O serial informado não está neste ONU ID. Nada foi preparado.")
        if sum(sn == serial for _, items in configs.values() for _, sn in items.values()) != 1:
            raise Refused("Serial repetido em outra posição.")
        model = registered[onu_id][0]
        raw_if = reader.read(f"show running-config interface gpon-onu_{index}")
        raw_mng = reader.read(f"show onu running config gpon-onu_{index}")
        interface = block(raw_if, f"interface gpon-onu_{index}")
        omci = block(raw_mng, f"pon-onu-mng gpon-onu_{index}")
        details = parsers.interface(raw_if, index)
        template = parsers.omci(raw_mng, index)
        if not interface or not omci or not template or not details["name"]:
            raise Refused("Configuração fora dos templates suportados. Restauração integral não garantida.")
        expected = plans._render(dict(
            pon=pon, onu_id=onu_id, model=model, serial=serial, template=template, name=details["name"],
            description=details["description"] or "none", upload=details["upload"], download=details["download"],
            vlan=details["vlan"], user_vlan=details["user_vlan"]))
        first = expected.index(f"interface gpon-onu_{index}") + 1
        second = expected.index(f"pon-onu-mng gpon-onu_{index}") + 1
        if interface != expected[first:expected.index("exit", first)] or omci != expected[second:-2]:
            raise Refused("A ONU tem configuração diferente do template. Restauração integral não garantida.")
        registration = f"onu {onu_id} type {model} sn {serial}"
        for line in reader.read("show running-config").splitlines():
            text = line.strip()
            mentions = re.search(rf"gpon-onu_{re.escape(index)}(?!\d)", text) or serial in text
            if mentions and " ".join(text.split()) not in (
                    f"interface gpon-onu_{index}", f"pon-onu-mng gpon-onu_{index}", registration):
                raise Refused("Há referência a esta ONU fora dos blocos dela. Revise manualmente.")
        state = parsers.states(reader.read(f"show gpon onu state gpon-olt_{pon}"), pon).get(onu_id, {})
        rx = None
        if state.get("state") == "working":
            rx = parsers.optical(reader.read(f"show pon power attenuation gpon-onu_{index}")).get("onu_rx")
    except Refused:
        raise
    except Exception:
        raise Refused("Leitura incompleta ou incompatível. Nenhum backup foi gerado.") from None
    return dict(serial=serial, pon=pon, onu_id=onu_id, model=model, name=details["name"], template=template,
                vlan=details["vlan"], user_vlan=details["user_vlan"], upload=details["upload"],
                download=details["download"], registration=registration, interface=interface, omci=omci,
                gpon_state=state.get("state", "unknown"), onu_rx=rx)


def observe(reader, backup, ports, *, tolerate=False):
    """Situação atual do ID aprovado e das demais ONUs da porta, só com leituras.

    Com `tolerate`, usado depois que o próprio fluxo mexeu na ONU, linhas padrão do equipamento
    são separadas em `defaults`. Antes de desautorizar a comparação é sempre exata.
    """
    pon, onu_id, serial, index = backup["pon"], backup["onu_id"], backup["serial"], _index(backup)
    configs = _ports(reader, ports)
    registered = configs[pon][1]
    neighbors = {str(i): list(v) for i, v in registered.items() if i != onu_id}
    elsewhere = any(sn == serial for port, (_, items) in configs.items()
                    for i, (_, sn) in items.items() if (port, i) != (pon, onu_id))
    interface, omci, defaults = [], [], []
    if elsewhere:
        situation = "foreign"
    elif onu_id not in registered:
        situation = "removed"
    elif registered[onu_id] != (backup["model"], serial):
        situation = "foreign"
    else:
        interface = block(reader.read(f"show running-config interface gpon-onu_{index}"),
                          f"interface gpon-onu_{index}")
        if interface is None:
            raise ValueError("Interface ilegível.")
        try:
            omci = block(reader.read(f"show onu running config gpon-onu_{index}"),
                         f"pon-onu-mng gpon-onu_{index}") or []
        except TransportError:
            raise
        except (KeyError, DeviceError):
            # Sem bloco OMCI (ainda não aplicado). Se a leitura falhou por outro motivo, o bloco
            # parece vazio: antes de desautorizar isso recusa, e no fim não passa por conferido.
            omci = []
        if tolerate:
            def split(lines, wanted):
                keep = [x for x in lines if x in wanted or _SERVICE.match(x) or _LABEL.match(x)]
                defaults.extend(x for x in lines if x not in keep)
                return keep
            if any(_SERVICE.match(line) for line in interface + omci):
                interface, omci = split(interface, backup["interface"]), split(omci, backup["omci"])
            else:  # recém-cadastrada: nada de serviço, só o que o equipamento pôs sozinho
                defaults, interface, omci = interface + omci, [], []
        # Depois de uma intervenção a ordem não conta: a OLT exibe na ordem dela, não na de envio.
        shape = sorted if tolerate else list
        if shape(interface) == shape(backup["interface"]) and shape(omci) == shape(backup["omci"]):
            situation = "original"
        elif not interface and not omci:
            situation = "registered_empty"
        elif set(interface) <= set(backup["interface"]) and set(omci) <= set(backup["omci"]):
            situation = "partial"
        else:
            situation = "foreign"
    return dict(situation=situation, neighbors=neighbors, interface=interface, omci=omci, defaults=defaults)


def _read(reader, backup, ports):
    try:
        return observe(reader, backup, ports, tolerate=True)
    except Exception:
        raise Aborted("Não foi possível ler a situação na OLT.", uncertain=True) from None


def _phase(channel, backup, phase, lines, record, offset):
    writer._send(channel, backup, lines, offset, record, check=lambda c, b: guard(c, b, phase))
    return offset + len(lines)


def _expect(channel, backup, ports, baseline, situation, record, step):
    now = _read(channel, backup, ports)
    if now["neighbors"] != baseline:
        record(step, "divergente", "outra ONU da porta mudou")
        raise Aborted("Outra ONU desta porta mudou durante a operação. Interrompido.", uncertain=False)
    if now["situation"] != situation:
        record(step, "divergente", now["situation"])
        raise Aborted(f"Conferência falhou em: {step}.", uncertain=False)
    if now["defaults"]:
        record(step, "padrões do equipamento", ", ".join(sorted({x.split()[0] for x in now["defaults"]})))
    record(step, "confirmada", "demais ONUs da porta sem alteração")


def _missing(backup, now):
    index = _index(backup)
    lines = []
    for header, key in ((f"interface gpon-onu_{index}", "interface"), (f"pon-onu-mng gpon-onu_{index}", "omci")):
        pending = [line for line in backup[key] if line not in now[key]]
        if pending:
            lines += [header, *pending, "exit"]
    return ["configure terminal", *lines, "end"]


def _discover(channel, backup, record, sleep):
    """Depois de desautorizada, a ONU tem de reaparecer como pendente na própria porta.

    Se não reaparecer, para: pode estar desligada, sem sinal, ou a OLT responder num formato que
    ainda não foi observado. A retomada recadastra sem exigir esta etapa.
    """
    readable = False
    for attempt in range(DISCOVERY_TRIES):
        try:
            found = [r["pon"] for r in parsers.pending(channel.read("show gpon onu uncfg"))
                     if r["serial"] == backup["serial"]]
            readable = True
        except Exception:
            found = []
        if found == [backup["pon"]]:
            # O número da pendência é provisório; o cadastro usa o ID do backup.
            record("descoberta", "ONU encontrada", f'pendente na porta {backup["pon"]}; cadastro no ID {backup["onu_id"]}')
            return
        if found:
            record("descoberta", "porta diferente", ", ".join(found))
            raise Aborted("A ONU apareceu em outra porta. Nada mais foi enviado.", uncertain=False)
        if attempt + 1 < DISCOVERY_TRIES:
            sleep(DISCOVERY_WAIT)
    record("descoberta", "não encontrada" if readable else "leitura falhou", "")
    raise Aborted("A ONU não apareceu como pendente. Confira energia e fibra e retome para restaurar.",
                  uncertain=not readable)


def execute(channel, backup, ports, record, *, restore_only=False, sleep=time.sleep):
    """Desautoriza e restaura. `restore_only` retoma uma falha enviando apenas o que falta."""
    writer.require_writer(channel)
    plan = commands(backup)
    for phase in PHASES:
        for command in plan[phase]:
            guard(command, backup, phase)
    try:
        before = observe(channel, backup, ports, tolerate=restore_only)
    except Exception:
        raise Refused("Não foi possível conferir a situação atual na OLT.") from None
    baseline, situation = before["neighbors"], before["situation"]
    offset = 1
    if not restore_only:
        if situation != "original":
            raise Refused("A configuração mudou depois do backup. Gere uma nova prévia.")
        record("conferência prévia", "aprovada", "serial, ID e configuração iguais ao backup")
        try:
            offset = _phase(channel, backup, "deprovision", plan["deprovision"], record, offset)
        except Aborted as error:
            if not any(command.startswith("no onu ") for command in channel.sent):
                raise Refused(str(error)) from None
            raise
        now = _read(channel, backup, ports)
        if now["situation"] == "original" and now["neighbors"] == baseline:
            raise Refused("A desautorização não foi aplicada. A ONU continua como estava.")
        _expect(channel, backup, ports, baseline, "removed", record, "conferência da desautorização")
        situation = "removed"
        _discover(channel, backup, record, sleep)
    elif situation == "foreign":
        raise Refused("A posição tem outro equipamento ou outra configuração. Restaure manualmente.")
    else:
        record("conferência para restaurar", "aprovada", situation)
    if situation == "removed":
        offset = _phase(channel, backup, "register", plan["register"], record, offset)
        _expect(channel, backup, ports, baseline, "registered_empty", record, "conferência do cadastro")
        situation = "registered_empty"
    if situation in ("registered_empty", "partial"):
        _wait_omci(channel, backup, record, sleep)
        lines = plan["service"] if situation == "registered_empty" else _missing(backup, before)
        _phase(channel, backup, "service", lines, record, offset)
    result = dict(situation="original", gpon_state="unknown", omcc="unknown", onu_rx=None, olt_rx=None,
                  internet="nao_verificada")
    _synchronize(channel, backup, result, record, sleep)
    _final_check(channel, backup, ports, baseline, record, sleep)
    return result


def _wait_omci(channel, backup, record, sleep):
    """Antes das linhas de serviço a ONU tem de estar working e com a OMCC ativa. Só leituras.

    Logo após o cadastro ela ainda está em syncMib, e o `switchport-bind` enviado nesse intervalo foi
    recusado pela C300 (%Code 63865, operação d26ec6a3…).
    """
    if backup["gpon_state"] != "working":
        return  # a ONU já não operava: não há sincronização a esperar
    for attempt in range(ONLINE_TRIES):
        try:
            row = parsers.states(channel.read(f'show gpon onu state gpon-olt_{backup["pon"]}'),
                                 backup["pon"]).get(backup["onu_id"], {})
        except Exception:
            row = {}
        if row.get("state") == "working" and row.get("omcc") == "enable":
            record("sincronização OMCI", "concluída", "working, OMCC enable")
            return
        if attempt + 1 < ONLINE_TRIES:
            sleep(ONLINE_WAIT)
    record("sincronização OMCI", "não concluída", "")
    raise Aborted("A ONU não sincronizou. As linhas de serviço não foram enviadas; retome quando estiver working.",
                  uncertain=False)


def _synchronize(channel, backup, result, record, sleep):
    """Espera a ONU voltar e a OMCI sincronizar. syncMib e potência N/A são passageiros. Só leituras."""
    expected = backup["gpon_state"] == "working"
    for attempt in range(ONLINE_TRIES):
        try:
            row = parsers.states(channel.read(f'show gpon onu state gpon-olt_{backup["pon"]}'),
                                 backup["pon"]).get(backup["onu_id"], {})
            result["gpon_state"], result["omcc"] = row.get("state", "unknown"), row.get("omcc", "unknown")
            if result["gpon_state"] == "working":
                power = parsers.optical(channel.read(f"show pon power attenuation gpon-onu_{_index(backup)}"))
                result["onu_rx"], result["olt_rx"] = power.get("onu_rx"), power.get("olt_rx")
        except Exception:
            record("leitura de estado", "incompleta", "nova tentativa")
        if not expected or (result["gpon_state"] == "working" and result["onu_rx"] is not None):
            break
        if attempt + 1 < ONLINE_TRIES:
            sleep(ONLINE_WAIT)
    record("estado GPON depois", result["gpon_state"], f'OMCC {result["omcc"]}, Rx {result["onu_rx"]}')


def _final_check(channel, backup, ports, baseline, record, sleep):
    """Configuração igual ao backup. Logo após a sincronização a leitura OMCI pode vir incompleta."""
    for attempt in range(CHECK_TRIES - 1):
        try:
            now = _read(channel, backup, ports)
        except Aborted:
            now = None
        if now and (now["situation"] == "original" or now["neighbors"] != baseline):
            break
        sleep(ONLINE_WAIT)
    _expect(channel, backup, ports, baseline, "original", record, "conferência final")
