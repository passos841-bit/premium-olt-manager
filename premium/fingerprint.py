"""Impressão digital da configuração de todas as ONUs, para provar o que mudou e o que não mudou.

Lê o running-config (somente leitura) e guarda apenas um hash por bloco: nenhum texto de
configuração, senha ou nome de cliente é gravado.
"""
import hashlib
import re

_HEAD = re.compile(r"^(interface (gpon-olt|gpon-onu)_\S+|pon-onu-mng gpon-onu_\S+)$")


# Carimbo de hora que a própria OLT põe na saída; muda a cada leitura.
_STAMP = re.compile(r"\w+: \d\d:\d\d:\d\d \d\d/\d\d/\d{4}")


def _walk(running):
    """(cabeçalho ou None, linha). Um bloco só termina em "!" ou em outro cabeçalho: a CLI quebra
    linhas longas em 80 colunas e a continuação chega sem indentação."""
    head = None
    for line in running.splitlines():
        text = " ".join(line.split())
        if not text or _STAMP.fullmatch(text):
            continue
        if text == "!":
            head = None
        elif not line[0].isspace() and _HEAD.match(text):
            head = text
            yield head, ""
        else:
            yield head, text


def blocks(running):
    """{cabeçalho: hash} dos blocos de porta, de ONU e do restante ("global"). A ordem não conta."""
    found = {"global": []}
    for head, text in _walk(running):
        lines = found.setdefault(head or "global", [])
        port = head is not None and head.startswith("interface gpon-olt_")
        if text and not (port and re.match(r"onu \d+ ", text)):
            lines.append(text)
    return {k: hashlib.sha256("\n".join(sorted(v)).encode()).hexdigest() for k, v in found.items()}


def port_entries(running):
    """Linhas de cadastro por porta, cada uma identificada por (porta, ID), também só como hash."""
    found = {}
    for head, text in _walk(running):
        if head and head.startswith("interface gpon-olt_") and (match := re.match(r"onu (\d+) ", text)):
            port = head.removeprefix("interface gpon-olt_")
            found[f"{port}:{match[1]}"] = hashlib.sha256(text.encode()).hexdigest()
    return found


def take(running):
    return dict(blocks=blocks(running), registrations=port_entries(running))


def compare(before, after, pon, onu_id):
    """Separa o que mudou no equipamento alvo do que mudou em qualquer outro lugar."""
    index = f"{pon}:{onu_id}"
    target = {f"interface gpon-onu_{index}", f"pon-onu-mng gpon-onu_{index}"}
    changed = lambda a, b: sorted(k for k in a.keys() | b.keys() if a.get(k) != b.get(k))
    blocks_changed = changed(before["blocks"], after["blocks"])
    registrations = changed(before["registrations"], after["registrations"])
    others = [k for k in blocks_changed if k not in target]
    others += [f"cadastro {k}" for k in registrations if k != index]
    return dict(target=[k for k in blocks_changed if k in target] + [k for k in registrations if k == index],
                others=others, preserved=sum(k != index and before["registrations"].get(k) == v
                                             for k, v in after["registrations"].items()))
