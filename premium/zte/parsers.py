"""Transformação restrita das respostas C300 em inventário, sem transcrição da CLI.

Referência de formatos: ZXA10 C300/C320 Command Reference SJ-20150619092254-016,
seções 12.2.4, 12.5.1, 13.1.62 e 13.3.22–30. Testar contra a revisão local.
"""
import re

from .driver import _NO_PENDING


class Incomplete(ValueError):
    def __init__(self):
        super().__init__("Resposta ZTE incompleta, inconsistente ou incompatível.")


def require(condition):
    if not condition:
        raise Incomplete()


TOKEN = r"[A-Za-z0-9][A-Za-z0-9_./-]{0,63}"
SERIAL = r"[A-Z0-9]{4}[A-F0-9]{8}"
_INDEX = re.compile(r"(?:gpon-onu_)?([1-9]\d*/[1-9]\d*/[1-9]\d*):(\d+)\s+(.+)", re.I)


def _rows(raw, headings):
    for line in raw.splitlines():
        line = line.strip()
        if not line or re.fullmatch(r"[-=+\s]+", line) or re.match(headings, line, re.I):
            continue
        yield line


def cards(raw):
    result = []
    for line in _rows(raw, r"Rack\s+Shelf\s+Slot\b"):
        match = re.fullmatch(
            r"(\d+)\s+(\d+)\s+(\d+)\s+(\S+)\s+(?:([A-Za-z-]\S*)\s+)?(\d+)"
            r"(?:\s+\S+){0,2}\s+([A-Za-z_-]+)", line)
        require(match)
        rack, shelf, slot, cfg, actual, ports, status = match.groups()
        require(0 <= int(ports) <= 128)
        result.append(dict(rack=int(rack), shelf=int(shelf), slot=int(slot),
                           configured=cfg, actual=actual, ports=int(ports), status=status.upper()))
    require(result and len({(r["rack"], r["shelf"], r["slot"]) for r in result}) == len(result))
    return result


def models(raw):
    names = re.findall(r"(?im)^\s*ONU[- ]type(?:\s+name)?\s*:\s*([^\s]+)", raw)
    if not names:
        for line in _rows(raw, r"(?:ONU[- ]type|Type\s+Name|Name\s+|Index\s+)"):
            fields = line.split()
            if fields[0].isdigit():
                fields = fields[1:]
            require(fields)
            names.append(fields[0])
    require(names and len(set(names)) == len(names))
    require(all(re.fullmatch(TOKEN, n) for n in names))
    return [{"name": name} for name in names]


def profiles(raw, direction):
    keys = ("type", "fbw", "abw", "mbw") if direction == "up" else ("sir", "pir", "cbs", "pbs")
    header = r"(?im)^\s*Profile\s+name\s*:[ \t]*(\S+)[ \t]*$"
    chunks = re.split(header, raw)
    entries = []
    if len(chunks) > 1:
        for name, block in zip(chunks[1::2], chunks[2::2]):
            values = []
            for key in keys:
                found = re.search(rf"(?im)^\s*{key}\s*:\s*(\d+|default)\b", block)
                if found:
                    values.append(found[1])
            if not values:
                rows = [s.split() for s in _rows(block, r"(?:Type|SIR)\b") if s[0].isdigit()]
                require(len(rows) == 1)
                # Firmware V4.8 acrescenta PRIORITY e WEIGHT (N/A) ao TCONT.
                values = rows[0][:len(keys)]
            entries.append((name, values))
    else:
        for line in _rows(raw, r"(?:Profile|Name|Index)\b"):
            fields = line.split()
            if fields[0].isdigit() and len(fields) == 6:
                fields = fields[1:]
            entries.append((fields[0], fields[1:]))
    result = []
    require(entries and len({n for n, _ in entries}) == len(entries))
    for name, values in entries:
        require(re.fullmatch(TOKEN, name) and len(values) == len(keys))
        row = dict(name=name, direction=direction)
        for key, value in zip(keys, values):
            if key in ("cbs", "pbs") and value.lower() == "default":
                row[key] = "default"
            else:
                require(re.fullmatch(r"[0-9]{1,10}", value))
                row[key] = int(value)
        result.append(row)
    return result


def _onu_rows(raw, heading=r"Onu[- ]?Index\b"):
    total = None
    count = 0
    for line in _rows(raw, heading):
        summary = re.fullmatch(r"ONU\s+Number\s*:\s*(?:\d+/)?(\d+)", line, re.I)
        if summary:
            total = int(summary[1])
            continue
        match = _INDEX.fullmatch(line)
        require(match)
        pon, onu_id, fields = match.groups()
        count += 1
        yield pon, int(onu_id), fields.split()
    require((total is None or total == count) and (count or total == 0 or re.search(
        r"(?im)^\s*" + heading, raw)))


def pending(raw):
    if _NO_PENDING.fullmatch(raw.strip()):
        return []
    result = []
    for pon, _, fields in _onu_rows(raw):
        serial = fields[0].upper().removeprefix("SN:")
        require(re.fullmatch(SERIAL, serial) and len(fields) >= 2)
        result.append(dict(pon=pon, serial=serial))
    require(len({r["serial"] for r in result}) == len(result))
    return result


def _join_wrapped_type(raw):
    # A coluna Type tem 12 caracteres: HGU-MITRA/ASKY chega como "HGU-MITRA/A"
    # e, na linha seguinte, "SKY" sob a mesma coluna. Reunir só esse caso.
    lines = []
    for line in raw.splitlines():
        if not line.strip():
            continue  # o paginador pode intercalar linhas em branco
        word = line.split()
        if (lines and len(word) == 1 and re.fullmatch(TOKEN, word[0]) and not _INDEX.match(line.strip())
                and not re.match(r"Onu[- ]?Index\b", word[0], re.I) and _INDEX.match(lines[-1].strip())):
            lines[-1] = re.sub(r"^(\s*\S+\s+\S+)", lambda m: m[1] + line.strip(), lines[-1], count=1)
        else:
            lines.append(line)
    return "\n".join(lines)


def baseinfo(raw, expected):
    result = {}
    for pon, oid, fields in _onu_rows(_join_wrapped_type(raw)):
        require(pon == expected and 1 <= oid <= 255 and oid not in result)
        require(len(fields) >= 4 and re.fullmatch(TOKEN, fields[0]))
        # Não importar senhas, LOIDs ou informações de autenticação livres.
        serial = fields[2].upper().removeprefix("SN:")
        require(fields[1].lower() == "sn" and re.fullmatch(SERIAL, serial))
        result[oid] = dict(pon=pon, onu_id=oid, model=fields[0], serial=serial,
                           config=fields[-1])
    return result


def rx_power(raw, expected):
    """`show pon power onu-rx gpon-olt_X`: Rx de todas as ONUs da porta.
    ONUs fora de operação aparecem como N/A e ficam sem valor (None)."""
    result = {}
    for pon, oid, fields in _onu_rows(raw, r"Onu\s+Rx\b"):
        require(pon == expected and oid not in result and len(fields) == 1)
        found = re.fullmatch(r"(-?\d{1,3}(?:\.\d{1,3})?)\(dbm\)", fields[0], re.I)
        require(found or fields[0].upper() == "N/A")
        value = float(found[1]) if found else None
        # Valores fora da faixa física de um receptor GPON não são importados.
        result[oid] = _within(value, _RX_RANGE)
    return result


def states(raw, expected):
    result = {}
    status = {"working": "working", "los": "LOS", "dyinggasp": "DyingGasp", "offline": "offline"}
    has_o7 = bool(re.search(r"(?i)\bO7\s*state\b", raw))
    for pon, oid, fields in _onu_rows(raw):
        require(pon == expected and oid not in result and len(fields) in (3, 4, 5))
        # Há revisões sem coluna O7 e outras com canal no fim da tabela.
        require(not has_o7 or len(fields) >= 4)
        phase = fields[3] if has_o7 or (len(fields) >= 4 and fields[2].lower() == "operation") else fields[2]
        result[oid] = dict(admin=fields[0], omcc=fields[1],
                           state=status.get(phase.lower(), "unknown"))
    return result


def port_config(raw, pon):
    require(re.search(rf"(?im)^\s*interface\s+gpon-olt_{re.escape(pon)}\s*$", raw))
    registered = {}
    for line in raw.splitlines():
        if re.match(r"\s*onu\s+\d+\s", line, re.I):
            match = re.match(rf"\s*onu\s+(\d+)\s+type\s+({TOKEN})\s+sn\s+({SERIAL})\b", line, re.I)
            require(match and int(match[1]) not in registered)
            registered[int(match[1])] = (match[2], match[3].upper())
    if re.search(r"(?im)^\s*shutdown\s*$", raw):
        admin = "disabled"
    elif registered or re.search(r"(?im)^\s*no shutdown\s*$", raw):
        admin = "enabled"
    else:
        admin = "unknown"
    return admin, registered


def vlans(raw):
    # Ler exclusivamente declarações de VLAN. Não inferir configuração da
    # presença de service-port, ACL, switchport, vlan-filter ou VLAN de ONU.
    ids = set()
    database = False
    for line in raw.splitlines():
        if line.strip().lower() == "vlan database":
            database = True
            continue
        if line.strip() in ("!", "exit", "end") or line.lower().startswith(("interface ", "pon-onu-mng ")):
            database = False
        if not database and line[:1].isspace():
            continue
        match = re.fullmatch(r"\s*vlan\s+([0-9][0-9, -]*)(?:\s+name\s+.*)?\s*", line, re.I)
        if match:
            for value in match[1].split(","):
                parts = [p.strip() for p in value.split("-")]
                require(1 <= len(parts) <= 2 and all(p.isdigit() and len(p) <= 4 for p in parts))
                start, end = int(parts[0]), int(parts[-1])
                require(1 <= start <= end <= 4094)
                ids.update(range(start, end + 1))
    require(ids)
    return ids


def _value(raw, key, allowed):
    separator = r"[ \t]+" if key in ("name", "description") else r"(?:[ \t]+|[ \t]*\n[ \t]*)"
    match = re.search(rf"(?im)^[ \t]*{key}{separator}({allowed})[ \t]*$", raw)
    if match:
        return match[1].strip()
    return None


def interface(raw, index):
    require(re.search(rf"(?im)^\s*interface\s+gpon-onu_{re.escape(index)}\s*$", raw))
    services = []
    for row in re.finditer(r"(?im)^\s*service-port\s+(\d+)\s+vport\s+\d+\s+"
                           r"user-vlan\s+(\d+)\s+vlan\s+(\d+)\b", raw):
        require(1 <= int(row[2]) <= 4094 and 1 <= int(row[3]) <= 4094)
        services.append(dict(service_port=int(row[1]), user_vlan=int(row[2]), vlan=int(row[3])))
    primary = next((s for s in services if s["service_port"] == 1), services[0] if services else {})
    return dict(name=_value(raw, "name", r"[\w. @()/-]{1,128}"),
                description=_value(raw, "description", r"[\w. @()/-]{1,256}"),
                upload=_value(raw, r"tcont\s+1\s+profile", TOKEN),
                download=_value(raw, r"gemport\s+1\s+traffic-limit\s+downstream", TOKEN),
                services=services, vlan=primary.get("vlan"), user_vlan=primary.get("user_vlan"))


def omci(raw, index):
    require(re.search(rf"(?im)^\s*pon-onu-mng\s+gpon-onu_{re.escape(index)}\s*$", raw))
    lines = {" ".join(line.lower().split()) for line in raw.splitlines()}
    if "switchport-bind switch_0/1 veip 1" not in lines:
        return None
    if "switchport-bind switch_0/1 iphost 1" in lines and "gemport 1 flow 1" in lines:
        ports = set(re.findall(r"(?im)^\s*dhcp-ip ethuni eth_0/(\d+) from-onu\s*$", raw))
        if ports == {"1", "2", "3", "4"}:
            return "flow-v1"
        if ports == {"1"}:
            return "flow-1ge-v1"
    elif any(line.startswith("service internet gemport 1 vlan ") for line in lines):
        return "veip-v1"
    return None


# Faixas fisicamente possíveis num enlace GPON (dBm). Fora delas a leitura é descartada: a C300 já
# devolveu ONU Rx +8.164 logo depois de um reprovisionamento.
_RX_RANGE, _TX_RANGE = (-40.0, -3.0), (-10.0, 10.0)


def _within(value, bounds):
    return value if value is not None and bounds[0] <= value <= bounds[1] else None


def optical(raw):
    """`show pon power attenuation`: "up" traz OLT Rx e ONU Tx; "down", OLT Tx e ONU Rx (dBm).
    A terceira coluna é atenuação (dB), não potência. Valor impossível fica ausente, nunca estimado."""
    number = r"([-+]?\d{1,3}(?:\.\d+)?)\s*\(?dbm\)?"
    result = {}
    for direction, left, right in (("up", "rx", "tx"), ("down", "tx", "rx")):
        match = re.search(
            rf"(?i)\b{direction}\s*:?\s*(?:olt\s*)?{left}\s*:\s*{number}\s*"
            rf"(?:onu\s*)?{right}\s*:\s*{number}\s*(?:attenuation\s*:\s*)?"
            r"([-+]?\d{1,3}(?:\.\d+)?)\s*\(?db\)?", raw)
        if not match and re.search(r"(?i)\b(?:N/A|offline|no signal)\b", raw):
            return {}
        require(match)
        olt, onu, loss = map(float, match.groups())
        olt = _within(olt, _RX_RANGE if left == "rx" else _TX_RANGE)
        onu = _within(onu, _RX_RANGE if right == "rx" else _TX_RANGE)
        values = {"olt_" + left: olt, "onu_" + right: onu,
                  direction + "_loss": loss if olt is not None and onu is not None and 0 <= loss <= 50 else None}
        result.update((k, v) for k, v in values.items() if v is not None)
    return result


def field(raw, key):
    """Valor de uma linha "chave: valor" das telas de detalhe. None quando não aparece."""
    match = re.search(rf"(?m)^\s*{re.escape(key)}:[ \t]*(.*?)\s*$", raw)
    return match[1][:60] if match and match[1] else None
