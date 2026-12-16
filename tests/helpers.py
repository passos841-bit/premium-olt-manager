import secrets
from premium import zte
from premium.db import Database
from premium.service import Service
from premium.zte import plans
from premium.zte.collector import _read_inventory


def laboratory(url=":memory:"):
    svc = Service(Database(url), simulated=True)
    svc.initialize()
    svc.inventory.merge("amaro", zte.fixture())
    return svc


def maintenance_lab(svc, serial="TEST00000007", pon="1/8/2", onu_id=7, name="copa.lab"):
    """ONU já autorizada no simulador e no inventário do laboratório, para o reprovisionamento."""
    channel = svc.provisioning.channel("amaro")
    index = f"gpon-onu_{pon}:{onu_id}"
    commands = plans._render(dict(plan(), pon=pon, onu_id=onu_id, serial=serial, name=name))
    first = commands.index(f"interface {index}") + 1
    second = commands.index(f"pon-onu-mng {index}") + 1
    channel.install(pon, onu_id, serial, commands[first:commands.index("exit", first)], commands[second:-2])
    svc.inventory.merge("amaro", _read_inventory(channel, svc.inventory.snapshot("amaro"), 0, 16))
    return dict(olt_id="amaro", serial=serial, pon=pon, onu_id=onu_id)


def account(svc, role):
    value = secrets.token_urlsafe(22)
    svc.auth.create(role, value, role)
    return dict(username=role, password=value)


def plan():
    return dict(olt_id="amaro", rack=1, shelf=1, slot=8, pon="1/8/1", onu_id=1,
                serial="TEST00000001", model="HGU-MITRA/ASKY", template="veip-v1",
                name="Cliente-1", description="none", user_vlan=10, vlan=10,
                upload="SMARTOLT-1G-UP", download="SMARTOLT-1G-DOWN")
