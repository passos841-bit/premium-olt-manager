"""Coleta integral do índice GPON com detalhe rotativo de ONUs."""
import time
from datetime import datetime, timezone

from . import parsers
from .driver import session
from .parsers import require


def _read_inventory(reader, previous, cursor, batch, rx=False):
    read = reader.read
    cards = parsers.cards(read("show card"))
    models = parsers.models(read("show onu-type gpon"))
    profiles = parsers.profiles(read("show gpon profile tcont"), "up")
    profiles += parsers.profiles(read("show gpon profile traffic"), "down")
    pending = parsers.pending(read("show gpon onu uncfg"))

    ports, onus, racks = [], [], {}
    for card in cards:
        if not card["configured"].startswith("GT"):
            continue
        # Árvore da C300. Não deduzir portas a partir de placas sem serviço.
        require(card["status"] == "INSERVICE" and card["ports"] > 0)
        for number in range(1, card["ports"] + 1):
            pon = f'{card["shelf"]}/{card["slot"]}/{number}'
            require(pon not in racks)
            racks[pon] = card["rack"]
            admin, registered = parsers.port_config(
                read(f"show running-config interface gpon-olt_{pon}"), pon)
            ports.append(dict(rack=card["rack"], pon=pon, admin=admin))
            if admin == "disabled" and not registered:
                continue
            base = parsers.baseinfo(read(f"show gpon onu baseinfo gpon-olt_{pon}"), pon)
            states = parsers.states(read(f"show gpon onu state gpon-olt_{pon}"), pon)
            require(base.keys() == states.keys() == registered.keys())
            # Um comando por porta traz o Rx de todas as ONUs (≈0,25 s por ONU,
            # contra ≈1,5 s no comando individual).
            power = parsers.rx_power(read(f"show pon power onu-rx gpon-olt_{pon}"), pon) if rx and base else {}
            require(not power or power.keys() == base.keys())
            for oid, onu in sorted(base.items()):
                require((onu["model"], onu["serial"]) == registered[oid])
                onus.append(dict(rack=card["rack"], **onu, **states[oid]))
                if power.get(oid) is not None:
                    onus[-1]["rx_dbm"] = power[oid]

    require(ports and len({o["serial"] for o in onus}) == len(onus))
    require({p["pon"] for p in previous.get("ports", [])}.issubset(racks))
    for item in pending:
        require(item["pon"] in racks)
        item["rack"] = racks[item["pon"]]
    model_names = {m["name"] for m in models}
    for name in sorted({o["model"] for o in onus} - model_names):
        models.append({"name": name})

    for offset in range(min(batch, len(onus))):
        onu = onus[(cursor + offset) % len(onus)]
        index = f'{onu["pon"]}:{onu["onu_id"]}'
        onu.update(parsers.interface(
            read(f"show running-config interface gpon-onu_{index}"), index))
        onu["template"] = parsers.omci(read(f"show onu running config gpon-onu_{index}"), index)
        if onu["state"] == "working":
            power = parsers.optical(read(f"show pon power attenuation gpon-onu_{index}"))
            if power:
                onu.update(**power, optical_at=datetime.now(timezone.utc).isoformat())

    # Configuração completa somente na primeira leitura e a cada volta.
    # Nenhum valor bruto deste comando sai do parser de VLAN.
    configured = {v["vlan"] for v in previous.get("vlans", []) if v.get("configured")}
    if not configured or not onus or (cursor % len(onus)) < batch:
        configured = parsers.vlans(read("show running-config"))
    prior = {o["serial"]: o for o in previous.get("onus", [])}
    used = set()
    for onu in onus:
        details = onu if "services" in onu else prior.get(onu["serial"], {})
        if (details.get("pon"), details.get("onu_id")) != (onu["pon"], onu["onu_id"]):
            continue
        if details.get("vlan"):
            used.add(details["vlan"])
        used.update(s["vlan"] for s in details.get("services", []))
    vlans = [dict(vlan=v, configured=v in configured, used=v in used)
             for v in sorted(configured | used)]
    return dict(cards=cards, ports=ports, models=models, profiles=profiles,
                vlans=vlans, onus=onus, pending=pending)


def collect(olt: dict, password: str, enable: str, previous: dict,
            cursor: int = 0, batch: int = 5, rx: bool = False) -> dict:
    """batch=0 e rx=False é o ciclo de estado, só a estrutura e os estados.
    Com rx=True lê o Rx em lote e, com batch>0, o detalhe rotativo."""
    if not olt.get("enabled") or cursor < 0 or not 0 <= batch <= 32:
        raise ValueError("OLT desabilitada ou parâmetros de coleta inválidos.")
    started = time.monotonic()
    with session(olt, password, enable) as reader:
        result = _read_inventory(reader, previous, cursor, batch, rx)
        result["metrics"] = dict(seconds=round(time.monotonic() - started, 2),
                                 commands=reader.commands)
        return result
