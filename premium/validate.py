"""Validação de consistência do inventário local. Só leitura do banco.

O relatório traz contagens e posições porta:ONU das anomalias. Nunca nomes,
descrições ou seriais de clientes."""
import re
from collections import Counter

from .zte.parsers import SERIAL

NAME = re.compile(r"[\w. @()/-]{1,128}")


def _where(onu):
    return f'{onu["pon"]}:{onu["onu_id"]}'


def report(snapshot, olt):
    onus = [o for o in snapshot["onus"] if o.get("present", True)]
    ports = {p["pon"]: p["admin"] for p in snapshot["ports"]}
    models = {m["name"] for m in snapshot["models"]}
    vlans = {v["vlan"] for v in snapshot["vlans"] if v.get("configured")}
    up = {p["name"] for p in snapshot["profiles"] if p["direction"] == "up"}
    down = {p["name"] for p in snapshot["profiles"] if p["direction"] == "down"}
    detailed = [o for o in onus if o.get("config_at")]
    issues, warnings = {}, {}

    def flag(kind, rows, notice=False):
        rows = [_where(o) for o in rows]
        if rows:
            (warnings if notice else issues)[kind] = rows

    flag("serial_fora_do_padrao", [o for o in onus if not re.fullmatch(SERIAL, o["serial"])])
    flag("porta_inexistente_ou_desativada", [o for o in onus if ports.get(o["pon"]) != "enabled"])
    flag("id_acima_da_capacidade", [o for o in onus if o["onu_id"] > olt["max_onus"]])
    flag("modelo_fora_do_catalogo", [o for o in onus if o["model"] not in models])
    flag("sem_nome", [o for o in detailed if not o.get("name")])
    flag("nome_com_caracteres_invalidos", [o for o in detailed if o.get("name") and not NAME.fullmatch(o["name"])])
    flag("nome_com_espaco_nas_pontas", [o for o in detailed if o.get("name") and o["name"] != o["name"].strip()])
    names = Counter(o["name"] for o in detailed if o.get("name"))
    # Um cliente pode ter mais de uma ONU: pede conferência, não reprova.
    flag("nome_repetido_em_mais_de_uma_onu", [o for o in detailed if o.get("name") and names[o["name"]] > 1], True)
    flag("sem_servico_vlan", [o for o in detailed if not o.get("services")])
    flag("vlan_de_rede_nao_configurada", [o for o in detailed if any(
        s.get("vlan") not in vlans for s in o.get("services", []))])
    flag("perfil_upload_inexistente", [o for o in detailed if o.get("upload") not in up])
    flag("perfil_download_inexistente", [o for o in detailed if o.get("download") not in down])
    flag("sem_template_reconhecido", [o for o in detailed if not o.get("template")])
    flag("working_sem_rx", [o for o in onus if o["state"] == "working" and o.get("rx_dbm") is None
                            and o.get("onu_rx") is None], True)
    return {
        "onus": len(onus), "com_detalhes": len(detailed), "sem_detalhes": len(onus) - len(detailed),
        "modelos": dict(Counter(o["model"] for o in onus).most_common()),
        "vlans_de_rede_em_uso": dict(sorted(Counter(
            s["vlan"] for o in detailed for s in o.get("services", [])).items())),
        "perfis_upload_em_uso": dict(Counter(o.get("upload") for o in detailed).most_common()),
        "perfis_download_em_uso": dict(Counter(o.get("download") for o in detailed).most_common()),
        "templates": dict(Counter(o.get("template") for o in detailed).most_common()),
        "servicos_por_onu": dict(sorted(Counter(len(o.get("services", [])) for o in detailed).items())),
        "problemas": {k: {"quantidade": len(v), "posicoes": v[:20]} for k, v in issues.items()},
        "avisos": {k: {"quantidade": len(v), "posicoes": v[:20]} for k, v in warnings.items()},
        "aprovado": not issues,
    }
