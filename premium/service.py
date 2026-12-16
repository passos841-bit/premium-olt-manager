"""Shared authorization and application operations, independent of HTTP."""
from . import settings, writegate, zte
from .auth import Auth
from .db import Conflict, Database
from .inventory import Inventory
from .provisioning import Provisioning
from .replacement import Replacement
from .jobs import Jobs
from .release import Releases
from .sync import Scheduler, BATCH

LISTS = ("cards", "ports", "models", "profiles", "vlans", "onus", "pending", "history", "alarms")
PLAN_FIELDS = set("olt_id rack shelf slot pon onu_id serial model name description user_vlan vlan upload download template".split())


def require(user, *roles):
    if not user or user["role"] not in roles:
        raise PermissionError("Permissão insuficiente.")


def fields(data, expected):
    if not isinstance(data, dict) or set(data) != set(expected):
        raise ValueError("Parâmetros ausentes ou não permitidos.")


class Service:
    def __init__(self, db: Database, *, simulated=False):
        self.db = db
        self.auth = Auth(db)
        self.inventory = Inventory(db)
        self.simulated = simulated
        self.scheduler = Scheduler(self.inventory, db)
        self.jobs = Jobs(self)
        self.releases = Releases(self.db)
        self.provisioning = Provisioning(self)
        self.replacement = Replacement(self)

    def initialize(self):
        self.db.init()
        if not self.inventory.olts():
            self.inventory.save_olt(settings.AMARO)

    def release(self, op_id, serial, actor="cli"):
        """Libera a operação (autorização ou reprovisionamento) e devolve o roteiro manual."""
        with self.db.transaction() as tx:
            replace = tx.one("SELECT 1 AS x FROM maint_ops WHERE op_id=?", op_id)
        if replace:
            self.replacement.release(op_id, serial, actor)
            op = self.replacement.get(op_id)
            plan = op["commands"]
            return "\n".join(plan["register"] + plan["service"])
        self.provisioning.release(op_id, serial, actor)
        op = self.provisioning.get(op_id)
        return ("Para desfazer à mão, somente depois de conferir o serial no ID:\n"
                f'configure terminal\ninterface gpon-olt_{op["pon"]}\nno onu {op["onu_id"]}\nexit\nend')

    def startup(self):
        """Na subida do painel: registra a janela de escrita, ou descarta liberações que sobraram."""
        if writegate.is_open():
            olt, serial, pon, onu_id = writegate.AUTHORIZED
            self.db.audit("sistema", "write.enabled",
                          f"{olt} {pon}:{onu_id} {serial} até {writegate.until():%H:%M} UTC")
        else:
            self.releases.revoke_all()

    def write_status(self):
        """Quantas ONUs do inventário aceitariam escrita agora. Só lê o banco."""
        with self.db.transaction() as tx:
            rows = tx.all("SELECT olt_id,serial,pon,onu_id FROM onus WHERE seen=1")
        return dict(open=writegate.is_open(), until=writegate.until(), total=len(rows),
                    authorized=sum((r["olt_id"], r["serial"], r["pon"], r["onu_id"]) == writegate.AUTHORIZED
                                   for r in rows),
                    permitted=sum(writegate.permitted(r["olt_id"], r["serial"], r["pon"], r["onu_id"])
                                  for r in rows))

    def lookup(self, oid):
        if not isinstance(oid, str) or not settings.SLUG.fullmatch(oid):
            raise ValueError("Identificador de OLT inválido.")
        for olt in self.inventory.olts():
            if olt["id"] == oid:
                return olt
        raise ValueError("OLT não cadastrada.")

    @staticmethod
    def progress(olt, onus):
        """Andamento da importação dos detalhes individuais e da cobertura de potência."""
        total = len(onus)
        detailed = sum(1 for o in onus if o.get("config_at"))
        remaining = total - detailed
        counts = {k: 0 for k in ("normal", "critical", "not_queried", "unavailable")}
        for o in onus:
            counts[o["signal_class"]] += 1
        interval = olt.get("optical_interval", 1800)
        cycles = -(-remaining // BATCH)
        return dict(total=total, detailed=detailed, remaining=remaining, batch=BATCH,
                    rx_read=sum(1 for o in onus if o.get("rx_at") or o.get("optical_at")),
                    signal=counts, cycles_left=cycles, eta_seconds=cycles * interval,
                    lap_seconds=-(-total // BATCH) * interval if total else 0)

    def overview(self, user):
        require(user, "admin", "operator", "viewer")
        olts = self.inventory.olts()
        result = {k: [] for k in LISTS}
        for olt in olts:
            with self.scheduler.guard:
                olt["syncing"] = olt["id"] in self.scheduler.active
            snapshot = self.inventory.snapshot(olt["id"])
            olt["progress"] = self.progress(olt, snapshot["onus"])
            olt["impact"] = self.inventory.impact(olt["id"])
            for k in LISTS:
                result[k].extend(dict(r, olt_id=olt["id"]) for r in snapshot[k])
        backups = []
        if user["role"] == "admin":
            from .backup import listings
            backups = listings(settings.BACKUPS)
        return dict(result, olts=olts, templates=settings.TEMPLATES, backups=backups,
                    simulated=self.simulated, read_only=not writegate.is_open())

    def discover(self, user, oid):
        """Busca avulsa de ONUs não autorizadas: um único comando de leitura."""
        require(user, "operator", "admin")
        olt = self.lookup(oid)
        if olt["status"] != "online":
            raise Conflict("Sincronize a OLT antes de buscar.")
        self.scheduler.discover_due(olt["id"])
        with self.provisioning._reader(olt) as reader:
            from .zte import parsers
            try:
                found = parsers.pending(reader.read("show gpon onu uncfg"))
            except ValueError:
                raise Conflict("Resposta inesperada da OLT. Nada foi alterado.") from None
        self.inventory.update_pending(olt["id"], found)
        self.db.audit(user["username"], "discover", olt["id"])
        return {"found": len(found), "message": f"Busca concluída: {len(found)} ONU(s) não autorizada(s)."}

    def save(self, user, data):
        require(user, "admin")
        olt = settings.validated_olt(data)
        with self.scheduler.guard:
            if olt["id"] in self.scheduler.active:
                raise Conflict("Espere a coleta terminar para editar o cadastro.")
            for other in self.inventory.olts():
                if other["id"] == olt["id"]:
                    if any(olt[k] != other[k] for k in settings.IDENTITY):
                        raise Conflict("Identidade fixa. Cadastre o novo equipamento separadamente.")
                elif olt["host"] == other["host"] and olt["ssh_port"] == other["ssh_port"]:
                    raise Conflict("Endereço e porta já cadastrados.")
            if olt["enabled"]:
                if self.simulated:
                    raise PermissionError("Coleta real indisponível no laboratório.")
                try:
                    settings.credentials(olt)
                except (OSError, ValueError):
                    raise Conflict("Prepare as credenciais e a chave da OLT no servidor.") from None
            self.inventory.save_olt(olt, actor=user["username"])
        return {"message": "Cadastro local salvo."}

    def simulate(self, user, plan, *, reserve):
        require(user, "operator", "admin")
        fields(plan, PLAN_FIELDS)
        olt = self.lookup(plan["olt_id"])
        oid, actor = olt["id"], user["username"]
        try:
            if olt["status"] != "online":
                raise Conflict("Sincronize a OLT antes de simular.")
            snapshot = self.inventory.snapshot(oid)
            commands = zte.simulate(plan, snapshot)
            if reserve:
                self.inventory.reserve(oid, plan["pon"], plan["onu_id"], plan["serial"], actor)
            elif plan["onu_id"] not in self.inventory.available(oid, plan["pon"]):
                raise Conflict("ID indisponível.")
        except ValueError:
            self.db.audit(actor, "simulation.rejected", oid)
            raise
        self.db.audit(actor, "simulation.preview", oid)
        return {"commands": commands, "read_only": not writegate.is_open(),
                "message": ("Simulação concluída. ID reservado por 5 minutos. " if reserve else
                            "Prévia sem reserva. ") + "Nenhum comando foi enviado à OLT."}
