"""Compare an observed AMARO inventory with the operator's historical totals."""
from collections import Counter

PONS = (52, 51, 58, 39, 27, 5, 7, 9, 13, 13, 0, 0, 0, 0, 0, 5)
MODELS = {"HGU-MITRA/ASKY": 231, "HGU-MITRA": 30, "ONU-ASKEY": 12, "HG8120C": 3,
          "HUAWEI-HG8245A": 1, "ONT-1GE": 1, "ZTE-F660": 1}
VLANS = {10, 908, 1107, 1108, 1109, 1110, 1111, 1112}


def _compare(then, current):
    return {k: {"historico": then.get(k, 0), "observado": current.get(k, 0)}
            for k in sorted(set(then) | set(current)) if then.get(k, 0) != current.get(k, 0)}


def report(service):
    olt = service.lookup("amaro")
    if service.simulated or olt["status"] != "online" or not olt["last_sync"]:
        raise ValueError("Ainda não há coleta atual de campo para comparar.")
    snapshot = service.inventory.snapshot("amaro")
    if service.lookup("amaro") != olt:
        raise ValueError("Coleta mudou durante a comparação. Tente de novo.")
    onus = [o for o in snapshot["onus"] if o["present"] and not o["stale"]]
    vlans = {row["vlan"] for row in snapshot["vlans"] if row.get("configured")}
    ports = {row["pon"]: row["admin"] for row in snapshot["ports"]}
    return {
        "coleta": olt["last_sync"], "total_historico": sum(PONS), "observadas": len(onus),
        "ausentes_retidas": len(snapshot["onus"]) - len(onus),
        "diferencas_pon": _compare({f"1/8/{i}": n for i,n in enumerate(PONS, 1)},
                                   Counter(o["pon"] for o in onus)),
        "diferencas_modelo": _compare(MODELS, Counter(o["model"] for o in onus)),
        "estados": dict(Counter(o["state"] for o in onus)),
        "pendentes": len(snapshot["pending"]),
        "portas_11_a_15": {p: ports.get(p, "ausente") for p in (f"1/8/{n}" for n in range(11, 16))},
        "vlans_novas": sorted(vlans - VLANS), "vlans_ausentes": sorted(VLANS - vlans),
        "com_detalhes": sum(bool(o.get("config_at")) for o in onus),
        "com_leitura_optica": sum(o.get("onu_rx") is not None and not o.get("optical_stale") for o in onus),
    }
