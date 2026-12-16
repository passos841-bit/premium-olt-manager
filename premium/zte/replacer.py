"""Operações em UMA ONU existente: desautorizar, restaurar, reprovisionar, alterar e reiniciar.

O backup guarda as linhas da própria ONU como a OLT as exibe. Só é aceito quando toda linha tem
uma forma conhecida e nada fora dos blocos dela a cita: é o que permite reenviá-las.
"""
import hashlib
import json
import re

import time

from . import parsers, writer
from .driver import DeviceError, TransportError
from .writer import Aborted, Refused

PHASES = ("deprovision", "register", "service")
# Linhas que carregam serviço. Numa ONU recém-cadastrada, qualquer outra linha é tratada como
# padrão do equipamento. Os padrões reais da C300 ainda não foram observados.
_SERVICE = re.compile(r"(?i)^(tcont|gemport|service-port|service|switchport-bind|switchport|flow|vlan-filter-mode|"
                      r"vlan-filter|vlan|dhcp-ip|wan-ip|wan|pppoe|ip-host|tr069-mgmt|security-mgmt|wifi)\b")
_LABEL = re.compile(r"^(name|description)\b")
ONLINE_TRIES, ONLINE_WAIT = 30, 10.0        # até 5 minutos: a ONU passa por syncMib ao voltar
DISCOVERY_TRIES, DISCOVERY_WAIT = 30, 10.0
CHECK_TRIES = 6
KINDS = ("reprovision", "remove", "restore", "rename", "speed", "reboot")
_TAG = r"tag-filter vlan-filter untag-filter discard"
# Formas observadas nas 279 ONUs da AMARO. Uma linha fora daqui impede o backup.
_KNOWN_IF = (r"name [\w. @()/-]{1,128}", r"description [\w. @()/-]{1,256}", r"tcont \d+ profile [\w.+-]+",
             r"gemport \d+ tcont \d+", r"gemport \d+ traffic-limit (?:downstream|upstream) [\w.+-]+",
             r"service-port \d+ vport \d+ user-vlan \d+ vlan \d+", r"sn-bind enable sn")
_KNOWN_OMCI = (r"service [\w-]+ gemport \d+ vlan \d+", r"switchport-bind switch_0/\d+ (?:veip|iphost) \d+",
               r"dhcp-ip ethuni eth_0/\d+ from-onu", rf"flow mode \d+ {_TAG}", r"flow \d+ pri \d+ vlan \d+",
               r"gemport \d+ flow \d+", rf"vlan-filter-mode iphost \d+ {_TAG}",
               r"vlan-filter iphost \d+ pri \d+ vlan \d+", r"wifi disable",
               r"security-mgmt \d+ state enable(?: mode forward)? ingress-type lan protocol [a-z0-9 ]+")


def unwrap(raw):
    """A CLI quebra linhas em 80 colunas; a continuação chega sem a indentação do bloco."""
    lines = []
    wrapped = False
    for line in raw.splitlines():
        if (wrapped and line and not line.startswith(("  ", "!", "ZXAN", "interface ", "pon-onu-mng "))
                and line.strip() != "end"):
            lines[-1] += line
        else:
            lines.append(line)
        wrapped = len(line) >= 80
    return lines


def block(raw, head):
    """Linhas de um bloco de configuração, sem o cabeçalho. None quando o bloco não aparece."""
    lines = unwrap(raw)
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


def kind_of(backup):
    return backup.get("kind") or "reprovision"


def target(backup):
    """Como a configuração da ONU deve ficar ao fim de uma alteração."""
    params = backup.get("params") or {}
    heads = {}
    if kind_of(backup) == "rename":
        heads = {"name ": f'name {params["name"]}', "description ": f'description {params["description"]}'}
    elif kind_of(backup) == "speed":
        heads = {"tcont 1 profile ": f'tcont 1 profile {params["upload"]}',
                 "gemport 1 traffic-limit downstream ": f'gemport 1 traffic-limit downstream {params["download"]}'}
    lines = []
    for line in backup["interface"]:
        lines.append(next((new for head, new in heads.items() if line.startswith(head)), line))
    lines += [new for head, new in heads.items() if not any(x.startswith(head) for x in lines)]
    return dict(backup, interface=lines)


def commands(backup):
    pon, index, kind = backup["pon"], _index(backup), kind_of(backup)
    port = ["configure terminal", f"interface gpon-olt_{pon}"]
    removal = [*port, f'no onu {backup["onu_id"]}', "exit", "end"]
    register = [*port, backup["registration"], "exit", "end"]
    service = ["configure terminal", f"interface gpon-onu_{index}", *backup["interface"], "exit",
               f"pon-onu-mng gpon-onu_{index}", *backup["omci"], "exit", "end"]
    if kind == "remove":
        return dict(deprovision=removal)
    if kind == "restore":
        return dict(register=register, service=service)
    if kind == "reboot":
        return dict(change=["configure terminal", f"pon-onu-mng gpon-onu_{index}", "reboot", "end"])
    if kind in ("rename", "speed"):
        new = [x for x in target(backup)["interface"] if x not in backup["interface"]]
        return dict(change=["configure terminal", f"interface gpon-onu_{index}", *new, "exit", "end"])
    return dict(deprovision=removal, register=register, service=service)


def veip_commands(backup):
    """Tudo o que a recuperação da VEIP pode enviar. Não há remoção nem novo cadastro."""
    index = f"gpon-onu_{_index(backup)}"
    return ["configure terminal", f"interface {index}", *backup["interface"], f"pon-onu-mng {index}",
            *backup["omci"], "reboot", "exit", "end"]


def digest(backup):
    keys = ("serial", "pon", "onu_id", "registration", "interface", "omci")
    content = [{k: backup[k] for k in keys}, commands(backup)]
    if kind_of(backup) != "reprovision":  # as operações já gravadas conservam o mesmo resumo
        content.append([kind_of(backup), backup.get("params")])
    return hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()


def guard(command, backup, phase):
    """Lista fechada por etapa, mais conferências independentes do gerador."""
    pon, index, onu_id = backup["pon"], _index(backup), backup["onu_id"]
    allowed = (phase == "deprovision" and command == f"no onu {onu_id}") or (
        kind_of(backup) == "reboot" and command == "reboot")
    if phase == "veip":
        allowed = command == "reboot"
    if (type(command) is not str or not command or len(command) > 200 or not command.isprintable()
            or any(c in command for c in ";|?!`$&<>\\\"'")
            or (writer._FORBIDDEN.match(command) and not allowed)):
        raise Refused("Comando recusado pelo executor.")
    if (any(found != index for found in re.findall(r"gpon-onu_(\S*)", command))
            or any(found != pon for found in re.findall(r"gpon-olt_(\S*)", command))):
        raise Refused("Comando aponta para outro equipamento.")
    if command.startswith("onu ") and command != backup["registration"]:
        raise Refused("Somente o cadastro original é permitido.")
    closed = veip_commands(backup) if phase == "veip" else commands(backup).get(phase, ())
    if command not in closed:
        raise Refused("Comando fora da prévia confirmada.")


def _port(reader, pon):
    """A porta da ONU selecionada. Nenhuma outra é consultada."""
    return parsers.port_config(reader.read(f"show running-config interface gpon-olt_{pon}"), pon)


def capture(reader, pon, onu_id, serial, ports):
    """Backup integral por leitura. Recusa tudo o que não puder ser reenviado linha a linha."""
    if pon not in ports:
        raise Refused("Porta fora do inventário.")
    index = f"{pon}:{onu_id}"
    try:
        admin, registered = _port(reader, pon)
        if admin != "enabled" or registered.get(onu_id, ("", ""))[1] != serial:
            raise Refused("O serial informado não está neste ONU ID. Nada foi preparado.")
        if sum(sn == serial for _, sn in registered.values()) != 1:
            raise Refused("Serial repetido em outra posição.")
        model = registered[onu_id][0]
        raw_if = reader.read(f"show running-config interface gpon-onu_{index}")
        raw_mng = reader.read(f"show onu running config gpon-onu_{index}")
        interface = block(raw_if, f"interface gpon-onu_{index}")
        omci = block(raw_mng, f"pon-onu-mng gpon-onu_{index}")
        if not interface or omci is None:
            raise Refused("Configuração da ONU ilegível. Nenhum backup foi gerado.")
        for lines, known in ((interface, _KNOWN_IF), (omci, _KNOWN_OMCI)):
            for line in lines:
                if not any(re.fullmatch(form, line) for form in known):
                    raise Refused(f"Linha de configuração sem forma conhecida: {line[:80]!r}. "
                                  "Restauração integral não garantida.")
        details = parsers.interface("\n".join([f"interface gpon-onu_{index}", *interface]), index)
        template = parsers.omci(raw_mng, index) or "personalizado"
        registration = f"onu {onu_id} type {model} sn {serial}"
        state = parsers.states(reader.read(f"show gpon onu state gpon-olt_{pon}"), pon).get(onu_id, {})
        rx = None
        if state.get("state") == "working":
            rx = parsers.optical(reader.read(f"show pon power attenuation gpon-onu_{index}")).get("onu_rx")
    except Refused:
        raise
    except Exception:
        raise Refused("Leitura incompleta ou incompatível. Nenhum backup foi gerado.") from None
    return dict(serial=serial, pon=pon, onu_id=onu_id, model=model, name=details["name"], template=template,
                description=details["description"], vlan=details["vlan"], user_vlan=details["user_vlan"],
                upload=details["upload"], download=details["download"], registration=registration,
                interface=interface, omci=omci, gpon_state=state.get("state", "unknown"), onu_rx=rx)


def _labels(reader, backup):
    head = f"interface gpon-onu_{_index(backup)}"
    lines = block(reader.read(f"show running-config {head}"), head)
    if lines is None:
        raise ValueError("Interface ilegível.")
    return [x for x in lines if x.startswith(("name ", "description "))]


def _mine(reader, backup):
    """Confere serial, porta e ONU ID. Devolve os cadastros vizinhos."""
    registered = _port(reader, backup["pon"])[1]
    if registered.get(backup["onu_id"], ("", ""))[1] != backup["serial"]:
        raise Refused("O serial não está mais neste ONU ID. Nada foi enviado.")
    return {str(i): list(v) for i, v in registered.items() if i != backup["onu_id"]}


def essentials(reader, pon, onu_id, serial, ports, kind):
    """Para renomear ou reiniciar não há o que restaurar: só o que a própria operação usa."""
    if pon not in ports:
        raise Refused("Porta fora do inventário.")
    backup = dict(serial=serial, pon=pon, onu_id=onu_id, light=True, interface=[], omci=[], gpon_state="unknown")
    try:
        admin, registered = _port(reader, pon)
        model, found = registered.get(onu_id, ("", ""))
        if admin != "enabled" or found != serial:
            raise Refused("O serial informado não está neste ONU ID. Nada foi preparado.")
        backup.update(model=model, registration=f"onu {onu_id} type {model} sn {serial}")
        if kind == "rename":
            backup["interface"] = _labels(reader, backup)
        else:
            row = parsers.states(reader.read(f"show gpon onu state gpon-olt_{pon}"), pon).get(onu_id, {})
            backup["gpon_state"] = row.get("state", "unknown")
    except Refused:
        raise
    except Exception:
        raise Refused("Leitura incompleta. Nada foi alterado.") from None
    return backup


def _observe_light(reader, backup):
    neighbors = _mine(reader, backup)
    applied = kind_of(backup) != "rename" or set(target(backup)["interface"]) <= set(_labels(reader, backup))
    return dict(situation="original" if applied else "partial", neighbors=neighbors, interface=[], omci=[],
                defaults=[])


def _rename(channel, backup, record):
    wanted = set(target(backup)["interface"])
    try:
        baseline, current = _mine(channel, backup), set(_labels(channel, backup))
    except Exception:
        raise Refused("Não foi possível conferir a situação atual na OLT.") from None
    if wanted <= current:
        record("conferência", "já aplicada", "nada a enviar")
        return _blank(baseline)
    if not current <= set(backup["interface"]) | wanted:
        raise Refused("O nome mudou depois da conferência. Gere uma nova operação.")
    record("conferência prévia", "aprovada", "serial, porta e ID conferidos")
    _phase(channel, backup, "change", commands(backup)["change"], record, 1)
    try:
        neighbors, current = _mine(channel, backup), set(_labels(channel, backup))
    except Exception:
        raise Aborted("Não foi possível confirmar a alteração.", uncertain=True) from None
    if neighbors != baseline or not wanted <= current:
        record("conferência final", "divergente", "")
        raise Aborted("A conferência do nome falhou. Confira a ONU.", uncertain=False)
    record("conferência final", "confirmada", "")
    return _blank(baseline)


def observe(reader, backup, ports, *, tolerate=False):
    """Situação atual do ID aprovado e das demais ONUs da porta, só com leituras.

    Com `tolerate`, usado depois que o próprio fluxo mexeu na ONU, linhas padrão do equipamento
    são separadas em `defaults`. Antes de desautorizar a comparação é sempre exata.
    """
    pon, onu_id, serial, index = backup["pon"], backup["onu_id"], backup["serial"], _index(backup)
    if backup.get("light"):
        return _observe_light(reader, backup)
    registered = _port(reader, pon)[1]
    neighbors = {str(i): list(v) for i, v in registered.items() if i != onu_id}
    elsewhere = any(sn == serial for i, (_, sn) in registered.items() if i != onu_id)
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


def _expect(channel, backup, ports, baseline, situation, record, step, now=None):
    now = now or _read(channel, backup, ports)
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
    record("descoberta", "aguardando a ONU reaparecer")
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


def _blank(baseline=()):
    return dict(neighbors=len(baseline), situation="original", gpon_state="unknown", omcc="unknown", onu_rx=None, olt_rx=None,
                internet="nao_verificada")


def execute(channel, backup, ports, record, *, restore_only=False, sleep=None):
    """Executa a operação confirmada. `restore_only` retoma uma falha enviando apenas o que falta."""
    sleep = sleep or time.sleep
    writer.require_writer(channel)
    kind = kind_of(backup)
    plan = commands(backup)
    for phase, lines in plan.items():
        for command in lines:
            guard(command, backup, phase)
    if kind == "rename" and backup.get("light"):
        return _rename(channel, backup, record)
    if kind in ("rename", "speed"):
        return _change(channel, backup, ports, record, sleep)
    if kind == "reboot":
        return _reboot(channel, backup, ports, record, sleep)
    if kind == "remove":
        return _exclude(channel, backup, record)
    restore_only = restore_only or kind == "restore"
    try:
        before = observe(channel, backup, ports, tolerate=restore_only)
    except Exception:
        raise Refused("Não foi possível conferir a situação atual na OLT.") from None
    baseline, situation = before["neighbors"], before["situation"]
    offset = 1
    if not restore_only:
        if situation != "original":
            raise Refused("A configuração mudou depois do backup. Gere uma nova operação.")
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
        _expect(channel, backup, ports, baseline, "removed", record, "conferência da desautorização", now)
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
    result = _blank(baseline)
    _synchronize(channel, backup, result, record, sleep)
    _final_check(channel, backup, ports, baseline, record, sleep)
    return result


def identity(reader, pon, onu_id, serial, ports):
    """Para excluir basta saber quem está no ID: nenhuma configuração é lida nem guardada."""
    if pon not in ports:
        raise Refused("Porta fora do inventário.")
    try:
        _, registered = _port(reader, pon)
    except Exception:
        raise Refused("Leitura incompleta. Nada foi alterado.") from None
    model, found = registered.get(onu_id, ("", ""))
    if found != serial and (onu_id in registered or any(sn == serial for _, sn in registered.values())):
        raise Refused("O serial informado não está neste ONU ID. Nada foi preparado.")
    return dict(serial=serial, pon=pon, onu_id=onu_id, model=model, definitive=True, interface=[], omci=[],
                registration=f"onu {onu_id} type {model} sn {serial}")


def _exclude(channel, backup, record):
    """Retira o cadastro e confere, só na porta da ONU. Não há restauração."""
    pon, onu_id, serial = backup["pon"], backup["onu_id"], backup["serial"]
    try:
        registered = _port(channel, pon)[1]
    except Exception:
        raise Refused("Não foi possível conferir a situação atual na OLT.") from None
    others = {i: v for i, v in registered.items() if i != onu_id}
    if onu_id not in registered and all(sn != serial for _, sn in registered.values()):
        record("conferência", "já não estava cadastrada", "nada a enviar")
        return dict(_blank(others), situation="removed")
    if registered.get(onu_id, ("", ""))[1] != serial:
        raise Refused("O serial não está mais neste ONU ID. Nada foi enviado.")
    record("conferência prévia", "aprovada", "serial, porta e ID conferidos")
    try:
        _phase(channel, backup, "deprovision", commands(backup)["deprovision"], record, 1)
    except Aborted as error:
        if not any(command.startswith("no onu ") for command in channel.sent):
            raise Refused(str(error)) from None
        raise
    try:
        after = _port(channel, pon)[1]
    except Exception:
        raise Aborted("Não foi possível confirmar a exclusão.", uncertain=True) from None
    if onu_id in after and after[onu_id][1] == serial:
        raise Refused("A exclusão não foi aplicada. A ONU continua cadastrada.")
    if {i: v for i, v in after.items() if i != onu_id} != others:
        raise Aborted("Outra ONU desta porta mudou durante a exclusão. Confira a porta.", uncertain=False)
    record("conferência da exclusão", "confirmada", "demais ONUs da porta sem alteração")
    return dict(_blank(others), situation="removed")


def _change(channel, backup, ports, record, sleep):
    """Nome, descrição ou velocidade. Repetir é seguro: cada linha substitui a anterior."""
    wanted = target(backup)
    try:
        before = observe(channel, backup, ports, tolerate=True)
        after = observe(channel, wanted, ports, tolerate=True)
    except Exception:
        raise Refused("Não foi possível conferir a situação atual na OLT.") from None
    baseline = before["neighbors"]
    if after["situation"] == "original":
        record("conferência", "já aplicada", "nada a enviar")
    else:
        mixed = set(before["interface"]) <= set(backup["interface"]) | set(wanted["interface"])
        if not mixed or set(before["omci"]) != set(backup["omci"]):
            raise Refused("A configuração mudou depois do backup. Gere uma nova operação.")
        record("conferência prévia", "aprovada", "configuração igual ao backup")
        _phase(channel, backup, "change", commands(backup)["change"], record, 1)
        _expect(channel, wanted, ports, baseline, "original", record, "conferência final")
    result = _blank(baseline)
    _synchronize(channel, dict(backup, gpon_state="unknown"), result, record, sleep)
    return result


def _reboot(channel, backup, ports, record, sleep):
    if backup.get("light"):
        try:
            neighbors = _mine(channel, backup)
            row = parsers.states(channel.read(f'show gpon onu state gpon-olt_{backup["pon"]}'),
                                 backup["pon"]).get(backup["onu_id"], {})
        except Exception:
            raise Refused("Não foi possível conferir a situação atual na OLT.") from None
        if row.get("state") != "working":
            raise Refused("A ONU não está working. O reinício por OMCI não chega até ela.")
        record("conferência prévia", "aprovada", "serial, porta, ID e estado")
        _phase(channel, backup, "change", commands(backup)["change"], record, 1)
        sleep(ONLINE_WAIT * 3)
        result = _blank(neighbors)
        _synchronize(channel, backup, result, record, sleep)
        return result
    try:
        before = observe(channel, backup, ports, tolerate=True)
    except Exception:
        raise Refused("Não foi possível conferir a situação atual na OLT.") from None
    if before["situation"] != "original":
        raise Refused("A configuração mudou depois do backup. Gere uma nova operação.")
    if backup["gpon_state"] != "working":
        raise Refused("A ONU não está working. O reinício por OMCI não chega até ela.")
    _phase(channel, backup, "change", commands(backup)["change"], record, 1)
    sleep(ONLINE_WAIT * 3)  # tempo para a ONU cair antes de conferir que voltou
    result = _blank(before["neighbors"])
    _synchronize(channel, backup, result, record, sleep)
    _final_check(channel, backup, ports, before["neighbors"], record, sleep)
    return result


def _wait_omci(channel, backup, record, sleep, *, new=False):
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
        if new and row.get("state") == "LOS":
            return  # sem sinal óptico não há sincronização a esperar; a verificação final mostra o LOS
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
                result["optical"] = power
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


REBOOT_TRIES, REBOOT_WAIT = 30, 3.0  # até a HGU sair de working


def _row(channel, backup):
    try:
        return parsers.states(channel.read(f'show gpon onu state gpon-olt_{backup["pon"]}'),
                              backup["pon"]).get(backup["onu_id"], {})
    except Exception:
        return {}


def recover_veip(channel, backup, ports, record, *, reboot_allowed=True, sleep=None):
    """Depois do 63865: envia só o que falta e, para o switchport-bind, reinicia a HGU uma vez.

    Sequência que o administrador reproduziu na OLT: reboot, "yes" e o bind durante o reinício.
    """
    sleep = sleep or time.sleep
    writer.require_writer(channel)
    try:
        before = observe(channel, backup, ports, tolerate=True)
    except Exception:
        raise Refused("Não foi possível conferir a situação atual na OLT.") from None
    if before["situation"] not in ("original", "partial", "registered_empty"):
        raise Refused("A HGU não está cadastrada neste ID como esperado. Nada foi enviado.")
    baseline = before["neighbors"]
    index = f"gpon-onu_{_index(backup)}"
    interface = [x for x in backup["interface"] if x not in before["interface"]]
    omci = [x for x in backup["omci"] if x not in before["omci"]]
    binds = [x for x in omci if x.startswith("switchport-bind ")]
    omci = [x for x in omci if x not in binds]
    if binds and not reboot_allowed:
        raise Refused("Limite de tentativas com reinício atingido. Verifique a HGU no local.")
    sent = 1

    def send(lines):
        nonlocal sent
        writer._send(channel, backup, lines, sent, record, check=lambda c, b: guard(c, b, "veip"))
        sent += len(lines)

    record("conferência para recuperar", "aprovada", f"faltam {len(interface) + len(omci) + len(binds)} linhas")
    if interface or omci or binds:
        row = _row(channel, backup)
        if (row.get("state"), row.get("omcc")) != ("working", "enable"):
            raise Refused("A HGU precisa estar working com OMCC enable. Nada foi enviado.")
    if interface or omci:
        send(["configure terminal",
              *([f"interface {index}", *interface, "exit"] if interface else []),
              *([f"pon-onu-mng {index}", *omci, "exit"] if omci else []), "end"])
    if binds:
        send(["configure terminal", f"pon-onu-mng {index}", "reboot", "end"])
        record("recuperação VEIP", "reinício solicitado", "somente esta HGU")
        for attempt in range(REBOOT_TRIES):
            row = _row(channel, backup)
            if row and (row.get("state"), row.get("omcc")) != ("working", "enable"):
                break
            if attempt + 1 == REBOOT_TRIES:
                raise Aborted("A HGU não começou a reiniciar. O switchport-bind não foi enviado.", uncertain=False)
            sleep(REBOOT_WAIT)
        record("reinício", "em andamento", f'GPON {row.get("state")}')
        send(["configure terminal", f"pon-onu-mng {index}", *binds, "exit", "end"])
    result = _blank(baseline)
    _synchronize(channel, dict(backup, gpon_state="working"), result, record, sleep)
    _final_check(channel, backup, ports, baseline, record, sleep)
    if (result["gpon_state"], result["omcc"]) != ("working", "enable"):
        raise Aborted("Configuração aplicada, mas a HGU ainda não voltou a working com OMCC enable. "
                      "Aguarde e use Recuperar VEIP para conferir.", uncertain=False)
    return result


def diagnose(reader, backup):
    """Situação da HGU e o que ela declara sobre a VEIP. Só leituras; nada prova que há tráfego."""
    pon, index = backup["pon"], f"gpon-onu_{_index(backup)}"
    row = _row(reader, backup)
    _, registered = _port(reader, pon)
    mine = registered.get(backup["onu_id"], ("", ""))[1] == backup["serial"]
    lines = []
    if mine:
        for command, head in ((f"show running-config interface {index}", f"interface {index}"),
                              (f"show onu running config {index}", f"pon-onu-mng {index}")):
            try:
                lines += block(reader.read(command), head) or []
            except (KeyError, DeviceError):
                pass
    found = dict(registered=mine, state=row.get("state", "unknown"), omcc=row.get("omcc", "unknown"),
                 missing=[x for x in backup["interface"] + backup["omci"] if x not in lines])
    for command, keys in ((f"show gpon onu detail-info {index}", dict(config_state="Config state",
                                                                      online="Online Duration")),
                          (f"show gpon remote-onu capability {index}", dict(veip_number="VEIP number",
                                                                            eth_number="Ethernet UNI number")),
                          (f"show gpon remote-onu equip {index}", dict(equipment="Equipment ID"))):
        try:
            raw = reader.read(command)
        except (KeyError, DeviceError):
            raw = ""
        found.update({name: parsers.field(raw, key) for name, key in keys.items()})
    return found
