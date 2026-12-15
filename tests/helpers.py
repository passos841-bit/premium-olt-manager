import secrets
from premium import zte
from premium.db import Database
from premium.service import Service


def laboratory(url=":memory:"):
    svc = Service(Database(url), simulated=True)
    svc.initialize()
    svc.inventory.merge("amaro", zte.fixture())
    return svc


def account(svc, role):
    value = secrets.token_urlsafe(22)
    svc.auth.create(role, value, role)
    return dict(username=role, password=value)


def plan():
    return dict(olt_id="amaro", rack=1, shelf=1, slot=8, pon="1/8/1", onu_id=1,
                serial="TEST00000001", model="HGU-MITRA/ASKY", template="veip-v1",
                name="Cliente-1", description="none", user_vlan=10, vlan=10,
                upload="SMARTOLT-1G-UP", download="SMARTOLT-1G-DOWN")
