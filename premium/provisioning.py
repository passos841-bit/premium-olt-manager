"""Ciclo de autorização de uma ONU nova: prévia, confirmação, execução, verificação e reconciliação.

A OLT real só é consultada com leituras. A execução existe apenas no laboratório (simulador).
Estados em aberto (partial, uncertain) mantêm ID e serial bloqueados até um administrador resolver.
"""
import json
import re
import time
import uuid
from collections import Counter
from contextlib import contextmanager

from . import zte
from .db import Conflict, DatabaseError, now_iso
from . import writegate
from .zte import channel as controlled, parsers, plans, writer
from .zte.simulator import SimulatedChannel

TTL = 300
OPEN = ("preview", "approved", "executing", "partial", "uncertain")
_NOTE = re.compile(r"[\w .,()/:+-]{8,200}")
_OP = re.compile(r"[0-9a-f]{32}")


class Blocked(Conflict):
    """Execução recusada por política."""


def warnings(plan, onus):
    """Diferenças entre o plano e o que já existe na OLT. Não impedem, mas exigem ciência."""
    known = [o for o in onus if o.get("present", True)]
    seen = lambda **kv: any(all(o.get(k) == v for k, v in kv.items()) for o in known)
    result = []
    if not seen(model=plan["model"]):
        result.append("Nenhuma ONU deste modelo está autorizada nesta OLT.")
    elif not seen(model=plan["model"], template=plan["template"]):
        result.append("Este modelo nunca foi observado com o template escolhido.")
    if not seen(vlan=plan["vlan"]):
        result.append("Nenhuma ONU lida usa esta VLAN de rede.")
    elif not seen(vlan=plan["vlan"], template=plan["template"]):
        result.append("Esta VLAN nunca foi observada com o template escolhido.")
    if plan["user_vlan"] != plan["vlan"] and not seen(vlan=plan["vlan"], user_vlan=plan["user_vlan"]):
        result.append("User VLAN diferente da VLAN de rede, combinação nunca observada.")
    if not seen(upload=plan["upload"], download=plan["download"]):
        result.append("Este par de perfis de upload e download nunca foi observado.")
    return result


class Provisioning:
    def __init__(self, service):
        self.service = service
        self.db = service.db
        self.inventory = service.inventory
        self._channels = {}

    # --- leitura atual --------------------------------------------------
    def channel(self, oid):
        """Somente laboratório: a mesma OLT simulada durante a vida do processo."""
        if not self.service.simulated:
            raise Blocked("Não há simulador em produção.")
        return self._channels.setdefault(oid, SimulatedChannel())

    def writable(self, op):
        """Só o simulador, ou o equipamento autorizado enquanto a janela estiver aberta."""
        return self.service.simulated or writegate.permitted(op["olt_id"], op["serial"], op["pon"], op["onu_id"])

    def releasable(self, op, actor, event, action):
        """Liberação só existe para o equipamento autorizado, mesmo com a escrita fechada."""
        if self.service.simulated:
            return
        if (op["olt_id"], op["serial"], op["pon"], op["onu_id"]) != writegate.AUTHORIZED:
            event(op["op_id"], actor, "liberação temporária", "recusada", "equipamento não autorizado")
            self.db.audit(actor, action, op["olt_id"])
            raise Conflict("Escrita não autorizada para este equipamento.")

    @contextmanager
    def writing(self, olt, grant, record):
        """Canal para uma operação já liberada. Em produção fica fechado enquanto READ_ONLY=true."""
        if self.service.simulated:
            yield self.channel(olt["id"])
            return
        try:
            device, login, enable = self.service.scheduler.load(olt)
        except (OSError, ValueError):
            raise Conflict("Vínculo de leitura da OLT indisponível.") from None
        channel = None
        try:
            with controlled.open_channel(device, login, enable, grant) as channel:
                yield channel
        finally:
            if channel is not None and channel.closing:
                record("sessão SSH", channel.closing)

    def refuse_if_closed(self, actor, op, event, action):
        if self.writable(op):
            return
        other = writegate.is_open()
        event(op["op_id"], actor, "execução", "bloqueada",
              "equipamento não autorizado" if other else "READ_ONLY=true")
        self.db.audit(actor, action, op["olt_id"])
        raise Blocked("Escrita permitida apenas para o equipamento autorizado." if other else
                      "Escrita desabilitada (READ_ONLY=true). Nenhum comando foi enviado à OLT.")

    @contextmanager
    def _reader(self, olt):
        with self.service.scheduler.exclusive(olt["id"]):
            if self.service.simulated:
                yield self.channel(olt["id"])
                return
            try:
                device, login, enable = self.service.scheduler.load(olt)
            except (OSError, ValueError):
                raise Conflict("Vínculo de leitura da OLT indisponível.") from None
            try:
                with zte.session(device, login, enable) as reader:
                    yield reader
            except zte.DeviceError:
                raise Conflict("Falha de leitura na OLT. Nada foi alterado.") from None

    # --- persistência ---------------------------------------------------
    def _event(self, op_id, actor, step, outcome, detail=""):
        with self.db.transaction(write=True) as tx:
            tx.lock("provision")
            seq = tx.one("SELECT COALESCE(MAX(seq),0)+1 AS n FROM provision_events WHERE op_id=?", op_id)["n"]
            tx.execute("INSERT INTO provision_events VALUES(?,?,?,?,?,?,?)",
                       op_id, seq, now_iso(), actor[:64], step[:80], outcome[:80], str(detail)[:200])

    def _expire(self, tx):
        tx.execute("UPDATE provision_ops SET state='expired',updated_at=? "
                   "WHERE state IN ('preview','approved') AND expires_at<=?", now_iso(), int(time.time()))

    def _load(self, op_id):
        if not isinstance(op_id, str) or not _OP.fullmatch(op_id):
            raise ValueError("Operação inválida.")
        with self.db.transaction(write=True) as tx:
            self._expire(tx)
            row = tx.one("SELECT * FROM provision_ops WHERE op_id=?", op_id)
        if not row:
            raise ValueError("Operação não encontrada.")
        for key in ("plan", "warnings", "result"):
            row[key] = json.loads(row[key])
        return row

    def _state(self, op_id, expected, new, **values):
        with self.db.transaction(write=True) as tx:
            tx.lock("provision")
            self._expire(tx)
            if new == "executing" and tx.one(
                    "SELECT 1 AS x FROM provision_ops WHERE state='executing' AND olt_id="
                    "(SELECT olt_id FROM provision_ops WHERE op_id=?)", op_id):
                raise Conflict("Há outra autorização em execução nesta OLT.")
            columns = "".join(f",{key}=?" for key in values)
            done = tx.execute(f"UPDATE provision_ops SET state=?,updated_at=?{columns} WHERE op_id=? AND state=?",
                              new, now_iso(), *values.values(), op_id, expected)
            if done.rowcount != 1:
                raise Conflict("A operação mudou de estado ou expirou. Atualize a tela.")

    def _result(self, op_id, key, value):
        with self.db.transaction(write=True) as tx:
            tx.lock("provision")
            result = json.loads(tx.one("SELECT result FROM provision_ops WHERE op_id=?", op_id)["result"])
            result[key] = value
            tx.execute("UPDATE provision_ops SET result=?,updated_at=? WHERE op_id=?",
                       json.dumps(result), now_iso(), op_id)

    def _release(self, op):
        with self.db.transaction(write=True) as tx:
            tx.lock("inventory")
            tx.execute("DELETE FROM reservations WHERE olt_id=? AND serial=?", op["olt_id"], op["serial"])

    def recover(self):
        """Na abertura do serviço web: uma execução sem fim conhecido é incerta, nunca repetida."""
        with self.db.transaction(write=True) as tx:
            tx.execute("UPDATE provision_ops SET state='uncertain',updated_at=? WHERE state='executing'", now_iso())

    # --- consulta -------------------------------------------------------
    def options(self, oid, pon):
        """Catálogo real e combinações observadas. Nada é escolhido pelo serial."""
        snapshot = self.inventory.snapshot(oid)
        onus = [o for o in snapshot["onus"] if o.get("present", True)]
        models = []
        for model in {m["name"] for m in snapshot["models"]}:
            same = [o for o in onus if o.get("model") == model]
            combos = Counter((o["template"], o["upload"], o["download"], o["vlan"], o["user_vlan"])
                             for o in same if all(o.get(k) for k in ("template", "upload", "download", "vlan", "user_vlan")))
            models.append(dict(
                name=model, on_port=sum(o["pon"] == pon for o in same), on_olt=len(same),
                combos=[dict(template=t, upload=u, download=d, vlan=v, user_vlan=uv, count=n)
                        for (t, u, d, v, uv), n in combos.most_common(4)]))
        models.sort(key=lambda m: (-m["on_port"], -m["on_olt"], m["name"]))
        vlans = []
        for entry in snapshot["vlans"]:
            if not entry["configured"]:
                continue
            same = [o for o in onus if o.get("vlan") == entry["vlan"]]
            vlans.append(dict(
                vlan=entry["vlan"], count=len(same), on_port=sum(o["pon"] == pon for o in same),
                user_vlans=sorted({o["user_vlan"] for o in same if o.get("user_vlan")}),
                templates=sorted({o["template"] for o in same if o.get("template")})))
        profiles = {key: sorted((dict(name=p["name"], count=sum(o.get(key) == p["name"] for o in onus))
                                 for p in snapshot["profiles"] if p["direction"] == direction),
                                key=lambda p: (-p["count"], p["name"]))
                    for key, direction in (("upload", "up"), ("download", "down"))}
        return dict(ids=self.inventory.available(oid, pon), models=models, vlans=vlans, **profiles)

    def listing(self):
        with self.db.transaction(write=True) as tx:
            self._expire(tx)
            rows = tx.all("SELECT op_id,olt_id,serial,pon,onu_id,state,actor,approver,created_at,updated_at "
                          "FROM provision_ops ORDER BY created_at DESC LIMIT 100")
        return rows

    def get(self, op_id):
        op = self._load(op_id)
        register, service = writer.phases(op["plan"])
        with self.db.transaction() as tx:
            events = tx.all("SELECT seq,at,actor,step,outcome,detail FROM provision_events "
                            "WHERE op_id=? ORDER BY seq", op_id)
        until = self.service.releases.until("provision", op) if op["state"] == "approved" else None
        return dict(op, events=events, register_commands=register, service_commands=service,
                    executable=self.writable(op), released=bool(until), release_until=until)

    def release(self, op_id, serial, actor="cli"):
        op = self._load(op_id)
        if op["state"] != "approved":
            raise Conflict("Confirme a operação no painel antes de liberar.")
        if serial != op["serial"]:
            self._event(op_id, actor, "liberação temporária", "recusada", "serial digitado não corresponde")
            raise Conflict("Serial digitado não corresponde.")
        self.releasable(op, actor, self._event, "provision.release_refused")
        until = self.service.releases.create("provision", op, actor)
        self.db.audit(actor, "provision.released", f'{op["olt_id"]} {op["pon"]}:{op["onu_id"]}')
        self._event(op_id, actor, "liberação temporária", "criada", "uso único, um equipamento, 10 minutos")
        return until

    # --- operações ------------------------------------------------------
    def draft(self, user, plan):
        olt = self.service.lookup(plan["olt_id"])
        oid, actor = olt["id"], user["username"]
        if olt["status"] != "online":
            raise Conflict("Sincronize a OLT antes de preparar a autorização.")
        snapshot = self.inventory.snapshot(oid)
        try:
            zte.simulate(plan, snapshot)
        except ValueError:
            self.db.audit(actor, "provision.rejected", oid)
            raise
        notes = warnings(plan, snapshot["onus"])
        op_id = uuid.uuid4().hex
        with self.db.transaction(write=True) as tx:
            tx.lock("provision")
            self._expire(tx)
            # A mesma pessoa pode refazer a própria prévia.
            tx.execute("UPDATE provision_ops SET state='cancelled',updated_at=? WHERE state='preview' "
                       "AND olt_id=? AND serial=? AND actor=?", now_iso(), oid, plan["serial"], actor)
            marks = ",".join("?" * len(OPEN))
            if tx.one(f"SELECT 1 AS x FROM provision_ops WHERE olt_id=? AND state IN ({marks}) "
                      "AND (serial=? OR (pon=? AND onu_id=?))", oid, *OPEN, plan["serial"], plan["pon"], plan["onu_id"]):
                raise Conflict("Já existe uma operação em aberto para este serial ou ONU ID.")
            if tx.one("SELECT 1 AS x FROM provision_ops WHERE olt_id=? AND state='authorized' AND updated_at>? "
                      "AND (serial=? OR (pon=? AND onu_id=?))", oid, olt.get("last_sync") or "",
                      plan["serial"], plan["pon"], plan["onu_id"]):
                raise Conflict("Serial ou ID recém-autorizado. Aguarde a próxima sincronização.")
        with self.db.transaction() as tx:
            if tx.one("SELECT 1 AS x FROM maint_ops WHERE olt_id=? AND (serial=? OR (pon=? AND onu_id=?)) "
                      "AND state IN ('preview','approved','executing','partial','uncertain','recovery')",
                      oid, plan["serial"], plan["pon"], plan["onu_id"]):
                raise Conflict("Há um reprovisionamento em aberto para este serial ou ID.")
        self.inventory.reserve(oid, plan["pon"], plan["onu_id"], plan["serial"], actor)
        with self.db.transaction(write=True) as tx:
            tx.lock("provision")
            tx.execute("INSERT INTO provision_ops(op_id,olt_id,serial,pon,onu_id,state,plan,commands_hash,warnings,"
                       "actor,created_at,updated_at,expires_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                       op_id, oid, plan["serial"], plan["pon"], plan["onu_id"], "preview", json.dumps(plan),
                       writer.digest(plan), json.dumps(notes), actor, now_iso(), now_iso(), int(time.time()) + TTL)
            tx.audit(actor, "provision.preview", f'{oid} {plan["pon"]}:{plan["onu_id"]}')
        self._event(op_id, actor, "prévia", "criada", f"{len(notes)} avisos")
        return self.get(op_id)

    def cancel(self, user, op_id):
        op = self._load(op_id)
        if op["state"] not in ("preview", "approved"):
            raise Conflict("Somente prévias e confirmações ainda não executadas podem ser canceladas.")
        if user["role"] != "admin" and op["actor"] != user["username"]:
            raise PermissionError("Permissão insuficiente.")
        self._state(op_id, op["state"], "cancelled")
        self.service.releases.revoke(op_id)
        self._release(op)
        self._event(op_id, user["username"], "cancelamento", "cancelada")
        return self.get(op_id)

    def approve(self, user, data, ip):
        op = self._load(data["op_id"])
        actor = user["username"]
        if op["state"] != "preview":
            raise Conflict("A prévia expirou ou já foi tratada. Gere uma nova.")
        if data["serial"] != op["serial"] or data["commands_hash"] != op["commands_hash"]:
            raise Conflict("O serial digitado ou a prévia não correspondem à operação.")
        if op["warnings"] and data["accept_warnings"] is not True:
            raise Conflict("Confirme que leu os avisos.")
        if not self.service.auth.confirm(actor, data["password"], ip):
            self.db.audit(actor, "provision.password_refused", op["olt_id"])
            raise Conflict("Senha não confirmada.")
        olt = self.service.lookup(op["olt_id"])
        plan = op["plan"]
        if olt["status"] != "online" or writer.digest(plan) != op["commands_hash"]:
            raise Conflict("Inventário ou template mudou. Gere uma nova prévia.")
        snapshot = self.inventory.snapshot(olt["id"])
        zte.simulate(plan, snapshot)
        try:
            with self._reader(olt) as reader:
                writer.preflight(reader, plan, {p["pon"] for p in snapshot["ports"]})
        except writer.Refused as error:
            self._state(op["op_id"], "preview", "rejected")
            self._release(op)
            self._event(op["op_id"], actor, "conferência na OLT", "recusada", error)
            raise Conflict(str(error)) from None
        self._state(op["op_id"], "preview", "approved", approver=actor, expires_at=int(time.time()) + TTL)
        with self.db.transaction(write=True) as tx:
            tx.lock("inventory")
            tx.execute("UPDATE reservations SET expires_at=? WHERE olt_id=? AND serial=?",
                       int(time.time()) + TTL, op["olt_id"], op["serial"])
            tx.audit(actor, "provision.approved", f'{op["olt_id"]} {op["pon"]}:{op["onu_id"]}')
        self._event(op["op_id"], actor, "confirmação administrativa", "confirmada",
                    "pendência, ID e serial conferidos por leitura")
        return self.get(op["op_id"])

    def _executable(self, user, op_id):
        op = self._load(op_id)
        self.refuse_if_closed(user["username"], op, self._event, "provision.blocked")
        if op["state"] != "approved":
            raise Conflict("Confirme a operação antes de executar.")
        if writer.digest(op["plan"]) != op["commands_hash"]:
            raise Conflict("O template mudou depois da confirmação.")
        if not self.service.releases.until("provision", op):
            raise Conflict("Sem liberação temporária válida para este equipamento.")
        return op

    def start_execute(self, user, op_id):
        op = self._executable(user, op_id)
        return self.service.jobs.start("authorize", op["olt_id"], ("authorize", op_id),
                                       lambda job: self.execute(user, op_id, job)["op_id"])

    def execute(self, user, op_id, job=None):
        op = self._executable(user, op_id)
        actor, plan = user["username"], op["plan"]
        olt = self.service.lookup(op["olt_id"])
        snapshot = self.inventory.snapshot(olt["id"])
        zte.simulate(plan, snapshot)
        commands = sum(writer.phases(plan), [])
        grant = controlled.Grant(olt["id"], plan["serial"], plan["pon"], plan["onu_id"], frozenset(commands))

        def record(step, outcome, detail=""):
            self._event(op_id, actor, step, outcome, detail)
            if job:
                self.service.jobs.update(job, step=f"{step}: {outcome}")

        if job:
            self.service.jobs.wait_turn(job)
        with self.service.scheduler.exclusive(olt["id"]):
            self._state(op_id, "approved", "executing")
            if not self.service.releases.consume("provision", op):
                self._state(op_id, "executing", "approved")
                raise Conflict("Sem liberação temporária válida para este equipamento.")
            record("liberação temporária", "consumida")
            state, message = "uncertain", "Falha inesperada durante a execução."
            sent = None
            try:
                with self.writing(olt, grant, record) as channel:
                    sent = channel.sent
                    if self.service.simulated:
                        sent.clear()
                    self._backup_port(op_id, channel, plan)
                    record("backup da porta", "gravado")
                    result = writer.execute(channel, plan, {p["pon"] for p in snapshot["ports"]}, record)
                self._result(op_id, "verification", result)
                state, message = "authorized", "ONU autorizada. Internet não verificada."
            except writer.Refused as error:
                state, message = "failed", str(error)
                record("execução", "recusada sem alterações", error)
            except writer.Aborted as error:
                state, message = "uncertain" if error.uncertain else "partial", str(error)
            except DatabaseError:
                message = "Falha ao registrar o andamento. Confira a ONU antes de qualquer ação."
                raise
            except Exception:
                if not sent:  # conexão ou backup falharam antes de qualquer envio
                    state, message = "failed", "Falha antes do primeiro envio. Nada foi alterado."
                    record("execução", "recusada sem alterações", message)
            finally:
                self._state(op_id, "executing", state)
        if state in ("authorized", "failed"):
            self._release(op)
        self._result(op_id, "message", message)
        self.db.audit(actor, "provision." + state, f'{op["olt_id"]} {op["pon"]}:{op["onu_id"]}')
        return self.get(op_id)

    def _backup_port(self, op_id, reader, plan):
        """Obrigatório antes de escrever: como a porta estava."""
        raw = reader.read(f'show running-config interface gpon-olt_{plan["pon"]}')
        _, registered = parsers.port_config(raw, plan["pon"])
        self._result(op_id, "backup", dict(pon=plan["pon"], at=now_iso(),
                                           registered={str(i): list(v) for i, v in sorted(registered.items())}))

    def check(self, user, op_id):
        """Somente leituras. Serve para a verificação posterior e para reconciliar falhas."""
        op = self._load(op_id)
        if op["state"] not in ("authorized", "partial", "uncertain"):
            raise Conflict("Só há o que verificar depois de uma execução.")
        olt = self.service.lookup(op["olt_id"])
        with self._reader(olt) as reader:
            result = writer.verify(reader, op["plan"])
        result["at"] = now_iso()
        self._result(op_id, "verification" if op["state"] == "authorized" else "reconciliation", result)
        self._event(op_id, user["username"], "verificação por leitura",
                    "cadastrada" if result["registered"] else "não cadastrada",
                    f'configuração {"confere" if result["configured"] else "não confere"}, GPON {result["gpon_state"]}')
        return self.get(op_id)

    def resolve(self, user, op_id, note):
        op = self._load(op_id)
        if op["state"] not in ("partial", "uncertain"):
            raise Conflict("A operação não está pendente de reconciliação.")
        check = op["result"].get("reconciliation")
        if not check or not check.get("checked"):
            raise Conflict("Faça primeiro a leitura de reconciliação.")
        if not isinstance(note, str) or not _NOTE.fullmatch(note.strip()):
            raise ValueError("Descreva o que foi conferido (8 a 200 caracteres simples).")
        self._state(op_id, op["state"], "resolved")
        self._release(op)
        self._event(op_id, user["username"], "resolução manual", "encerrada", note.strip())
        self.db.audit(user["username"], "provision.resolved", op["olt_id"])
        return self.get(op_id)

    def attest(self, user, op_id, note):
        """Registro humano de que o cliente navegou. O painel não mede internet."""
        op = self._load(op_id)
        if op["state"] != "authorized":
            raise Conflict("Só é possível atestar uma ONU autorizada.")
        if not isinstance(note, str) or not _NOTE.fullmatch(note.strip()):
            raise ValueError("Descreva como o acesso foi conferido (8 a 200 caracteres simples).")
        self._result(op_id, "internet_attested", dict(by=user["username"], at=now_iso(), note=note.strip()))
        self._event(op_id, user["username"], "internet do cliente", "atestada por administrador", note.strip())
        return self.get(op_id)
