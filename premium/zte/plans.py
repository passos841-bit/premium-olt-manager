"""Simulação isolada. Não há dependência do terminal ou método de execução real."""
import re

from .parsers import SERIAL, TOKEN, interface, omci, port_config

PROTECTED = frozenset({"INVP0000A002", "MSTC0000A003"})
TEMPLATES = ("veip-v1", "flow-v1", "flow-1ge-v1")


def _check(test, message):
    if not test:
        raise ValueError(message)


def _validate(plan, snapshot):
    _check(isinstance(plan, dict) and isinstance(snapshot, dict), "Plano ou inventário inválido.")
    for key, limit in {"rack": 255, "shelf": 255, "slot": 255, "onu_id": 128,
                       "vlan": 4094, "user_vlan": 4094}.items():
        _check(type(plan.get(key)) is int and 1 <= plan[key] <= limit, f"Valor inválido para {key}.")
    for key, pattern in {
        "pon": r"[1-9][0-9]{0,2}/[1-9][0-9]{0,2}/[1-9][0-9]{0,2}",
        "serial": SERIAL, "name": r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,63}",
        "model": TOKEN, "upload": TOKEN, "download": TOKEN,
    }.items():
        _check(type(plan.get(key)) is str and re.fullmatch(pattern, plan[key]),
               f"Formato inválido para {key}.")
    desc = plan.get("description", "")
    _check(type(desc) is str and re.fullmatch(r"[a-zA-Z0-9_.-]{0,128}", desc),
           "Descrição inválida.")
    _check(plan.get("template") in TEMPLATES, "Selecione um template versionado.")
    _check(plan["model"] != "ONT-1GE" or plan["template"] != "flow-v1",
           "Uma ONT-1GE não comporta quatro portas Ethernet.")
    pon, serial = plan["pon"], plan["serial"]
    _check(pon.startswith(f'{plan["shelf"]}/{plan["slot"]}/'), "Porta incompatível com shelf/slot.")
    _check(serial not in PROTECTED, "Serial de referência já autorizado.")
    collections = ("ports", "onus", "pending", "models", "profiles", "vlans")
    _check(all(isinstance(snapshot.get(k), list) for k in collections), "Inventário incompleto.")
    _check(not snapshot.get("partial") and not snapshot.get("stale"), "Inventário desatualizado.")
    _check(any(p["pon"] == pon and p["rack"] == plan["rack"] and p["admin"] == "enabled" and not p.get("stale")
               for p in snapshot["ports"]), "Porta indisponível ou em estado incerto.")
    for onu in snapshot["onus"]:
        _check(onu["serial"].upper() != serial, "Serial já cadastrado.")
        _check((onu["pon"], onu["onu_id"]) != (pon, plan["onu_id"]), "ONU ID indisponível.")
    _check(any(p["pon"] == pon and p["serial"] == serial and p["rack"] == plan["rack"] and not p.get("stale")
               for p in snapshot["pending"]), "ONU não observada nessa porta.")
    _check(any(m["name"] == plan["model"] for m in snapshot["models"]), "Modelo não cadastrado.")
    _check(any(v["vlan"] == plan["vlan"] and v["configured"] is True for v in snapshot["vlans"]),
           "VLAN de rede não configurada.")
    for key, direction in (("upload", "up"), ("download", "down")):
        _check(any(p["name"] == plan[key] and p["direction"] == direction
                   for p in snapshot["profiles"]), f"Perfil de {key} inválido.")


def _veip(vlan):
    return [f"service internet gemport 1 vlan {vlan}", "switchport-bind switch_0/1 veip 1"]


def _flow(vlan, count):
    return [
        "flow mode 1 tag-filter vlan-filter untag-filter discard",
        f"flow 1 pri 0 vlan {vlan}", "gemport 1 flow 1",
        "switchport-bind switch_0/1 iphost 1", "switchport-bind switch_0/1 veip 1",
        "vlan-filter-mode iphost 1 tag-filter vlan-filter untag-filter discard",
        f"vlan-filter iphost 1 pri 0 vlan {vlan}",
        *[f"dhcp-ip ethuni eth_0/{i} from-onu" for i in range(1, count + 1)],
    ]


def _render(p):
    index = f'gpon-onu_{p["pon"]}:{p["onu_id"]}'
    vlan = p["user_vlan"]
    if p["template"] == "veip-v1":
        omci = _veip(vlan)
    else:
        omci = _flow(vlan, 1 if p["template"] == "flow-1ge-v1" else 4)
    return [
        "configure terminal", f'interface gpon-olt_{p["pon"]}',
        f'onu {p["onu_id"]} type {p["model"]} sn {p["serial"]}', "exit",
        f"interface {index}", f'name {p["name"]}', f'description {p.get("description") or "none"}',
        f'tcont 1 profile {p["upload"]}', "gemport 1 tcont 1",
        f'gemport 1 traffic-limit downstream {p["download"]}',
        f'service-port 1 vport 1 user-vlan {vlan} vlan {p["vlan"]}', "exit",
        f"pon-onu-mng {index}", *omci, "exit", "end",
    ]


def _verify_simulation(plan, commands):
    # Reconstruir os três blocos que seriam consultados após uma autorização.
    # O simulador não fabrica estado working ou medições ópticas.
    sections = "\n".join(commands[1:-1]).split("\nexit")
    _check(len(sections) == 4 and not sections[-1], "Blocos incompletos.")
    pon = plan["pon"]
    index = f'{pon}:{plan["onu_id"]}'
    admin, registered = port_config(sections[0], pon)
    _check(admin == "enabled" and registered == {plan["onu_id"]: (plan["model"], plan["serial"])},
           "A simulação divergiu do registro solicitado.")
    details = interface(sections[1], index)
    _check(all(details[key] == plan[key] for key in ("name", "user_vlan", "vlan", "upload", "download"))
           and details["description"] == (plan.get("description") or "none")
           and len(details["services"]) == 1, "A simulação divergiu do serviço solicitado.")
    _check(omci(sections[2], index) == plan["template"], "Padrão OMCI divergente.")
    tags = re.findall(r"\bvlan (\d+)\b", sections[2])
    _check(tags and all(int(tag) == plan["user_vlan"] for tag in tags), "VLAN OMCI divergente.")


def simulate(plan: dict, snapshot: dict, *, fail_at=None) -> list[str]:
    """Revalidar cada simulação. fail_at injeta falha somente em testes locais."""
    _validate(plan, snapshot)
    commands = _render(plan)
    acknowledged = []
    mode = "privileged"
    for i, command in enumerate(commands):
        if i == fail_at:
            raise ValueError(f"Falha simulada após {i} confirmações. Verifique o estado antes de prosseguir.")
        if command == "configure terminal" and mode == "privileged":
            mode = "config"
        elif command.startswith(("interface ", "pon-onu-mng ")) and mode == "config":
            mode = "section"
        elif command == "exit" and mode == "section":
            mode = "config"
        elif command == "end" and mode == "config":
            mode = "privileged"
        elif mode != "section" or command == "write":
            raise ValueError("Sequência de template inválida.")
        acknowledged.append(command)
    _check(mode == "privileged", "Template incompleto.")
    _verify_simulation(plan, acknowledged)
    return acknowledged
