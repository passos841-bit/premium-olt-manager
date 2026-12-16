"""Reprovisionamento individual: backup, prévia, confirmação, liberação de uso único e reconciliação.

A OLT real é apenas lida. A execução existe somente no simulador e exige, além da confirmação no
painel, uma liberação temporária criada no servidor para um único equipamento.
"""
import json
import re
import time
import uuid
from contextlib import contextmanager

from .db import Conflict, DatabaseError, now_iso
from .provisioning import OPEN as PROVISION_OPEN, Blocked, _NOTE, _OP
from . import fingerprint
from .zte import channel as controlled, replacer, writer

TTL = 600
OPEN = ("preview", "approved", "executing", "partial", "uncertain", "recovery")


class Replacement:
    def __init__(self, service):
        self.service = service
        self.db = service.db
        self.inventory = service.inventory
        self.provisioning = service.provisioning
        self.jobs = service.jobs

    def _event(self, op_id, actor, step, outcome, detail=""):
        with self.db.transaction(write=True) as tx:
            tx.lock("provision")
            seq = tx.one("SELECT COALESCE(MAX(seq),0)+1 AS n FROM maint_events WHERE op_id=?", op_id)["n"]
            tx.execute("INSERT INTO maint_events VALUES(?,?,?,?,?,?,?)",
                       op_id, seq, now_iso(), actor[:64], step[:80], outcome[:80], str(detail)[:200])

    def _expire(self, tx):
        now = int(time.time())
        tx.execute("UPDATE maint_ops SET state='expired',updated_at=? WHERE state IN ('preview','approved') "
                   "AND expires_at<=?", now_iso(), now)
        # Uma retomada não usada volta a ser uma pendência: o equipamento segue bloqueado.
        tx.execute("UPDATE maint_ops SET state='partial',updated_at=? WHERE state='recovery' AND expires_at<=?",
                   now_iso(), now)

    def _load(self, op_id):
        if not isinstance(op_id, str) or not _OP.fullmatch(op_id):
            raise ValueError("Operação inválida.")
        with self.db.transaction(write=True) as tx:
            tx.lock("provision")
            self._expire(tx)
            row = tx.one("SELECT * FROM maint_ops WHERE op_id=?", op_id)
        if not row:
            raise ValueError("Operação não encontrada.")
        row["backup"], row["result"] = json.loads(row["backup"]), json.loads(row["result"])
        if replacer.digest(row["backup"]) != row["commands_hash"]:
            raise Conflict("O backup desta operação não confere com o registrado.")
        return row

    def _state(self, op_id, expected, new, **values):
        with self.db.transaction(write=True) as tx:
            tx.lock("provision")
            self._expire(tx)
            columns = "".join(f",{key}=?" for key in values)
            done = tx.execute(f"UPDATE maint_ops SET state=?,updated_at=?{columns} WHERE op_id=? AND state=?",
                              new, now_iso(), *values.values(), op_id, expected)
            if done.rowcount != 1:
                raise Conflict("A operação mudou de estado ou expirou. Atualize a tela.")

    def _result(self, op_id, key, value):
        with self.db.transaction(write=True) as tx:
            tx.lock("provision")
            result = json.loads(tx.one("SELECT result FROM maint_ops WHERE op_id=?", op_id)["result"])
            result[key] = value
            tx.execute("UPDATE maint_ops SET result=?,updated_at=? WHERE op_id=?",
                       json.dumps(result), now_iso(), op_id)

    def _ports(self, oid):
        return {p["pon"] for p in self.inventory.snapshot(oid)["ports"]}

    def recover(self):
        with self.db.transaction(write=True) as tx:
            tx.execute("UPDATE maint_ops SET state='uncertain',updated_at=? WHERE state='executing'", now_iso())

    def listing(self):
        with self.db.transaction(write=True) as tx:
            tx.lock("provision")
            self._expire(tx)
            return tx.all("SELECT op_id,olt_id,serial,pon,onu_id,state,actor,approver,created_at "
                          "FROM maint_ops ORDER BY created_at DESC LIMIT 50")

    def get(self, op_id):
        op = self._load(op_id)
        with self.db.transaction() as tx:
            events = tx.all("SELECT seq,at,actor,step,outcome,detail FROM maint_events WHERE op_id=? ORDER BY seq",
                            op_id)
        until = (self.service.releases.until("replace", op)
                 if op["state"] in ("approved", "recovery") else None)
        op["result"].pop("fingerprint", None)  # só hashes, de uso interno
        return dict(op, simulated=self.service.simulated, events=events, commands=replacer.commands(op["backup"]), released=bool(until),
                    release_until=until, executable=self.provisioning.writable(op))

    def _request(self, data):
        """Conferências que não precisam da OLT: erros aparecem na hora."""
        olt = self.service.lookup(data["olt_id"])
        oid, serial, pon, onu_id = olt["id"], data["serial"], data["pon"], data["onu_id"]
        if type(onu_id) is not int or not all(isinstance(v, str) for v in (serial, pon)):
            raise ValueError("Informe serial, porta e ONU ID.")
        if olt["status"] != "online":
            raise Conflict("Sincronize a OLT antes de preparar a operação.")
        snapshot = self.inventory.snapshot(oid)
        if not any(o["serial"] == serial and o["pon"] == pon and o["onu_id"] == onu_id and o.get("present", True)
                   for o in snapshot["onus"]):
            raise Conflict("Serial, porta e ONU ID não correspondem ao inventário.")
        return olt, serial, pon, onu_id, {p["pon"] for p in snapshot["ports"]}

    def start_prepare(self, user, data):
        olt, serial, pon, onu_id, ports = self._request(data)
        oid, actor = olt["id"], user["username"]
        with self.db.transaction(write=True) as tx:
            tx.lock("provision")
            self._expire(tx)
            mine = tx.one("SELECT op_id FROM maint_ops WHERE olt_id=? AND serial=? AND pon=? AND onu_id=? "
                          "AND actor=? AND state='preview'", oid, serial, pon, onu_id, actor)
        if mine:  # repetir o pedido mostra a prévia que já existe
            return self.jobs.finished("backup", oid, mine["op_id"])
        self._free_to_prepare(oid, serial, pon, onu_id)

        def work(job):
            return self.prepare(user, data, job)["op_id"]
        view = self.jobs.start("backup", oid, ("backup", serial, pon, onu_id, actor), work)
        self.db.audit(actor, "maintenance.read_started", f"{oid} {pon}:{onu_id} backup")
        return view

    @contextmanager
    def _tracked(self, olt, job, total):
        """Leitor que informa em que ponto está. Sem tarefa (testes), é o leitor comum."""
        if job:
            self.jobs.wait_turn(job)
        with self.provisioning._reader(olt) as reader:
            if not job:
                yield reader
                return
            self.jobs.update(job, total=total, step="Conectando à OLT")
            original = reader.read

            def read(command):
                if command == "show running-config":
                    step = "Lendo a configuração completa da OLT (parte mais demorada)"
                elif "gpon-olt_" in command:
                    step = "Conferindo as portas GPON"
                else:
                    step = "Lendo a ONU selecionada"
                self.jobs.update(job, step=step)
                result = original(command)
                self.jobs.update(job, done=job["done"] + 1)
                return result
            reader.read = read
            try:
                yield reader
            finally:
                reader.read = original

    def prepare(self, user, data, job=None):
        olt, serial, pon, onu_id, ports = self._request(data)
        oid, actor = olt["id"], user["username"]
        self._free_to_prepare(oid, serial, pon, onu_id)
        started = time.monotonic()
        try:
            with self._tracked(olt, job, len(ports) + 5) as reader:
                backup = replacer.capture(reader, pon, onu_id, serial, ports)
        except writer.Refused as error:
            self.db.audit(actor, "maintenance.rejected", f"{oid} {pon}:{onu_id}")
            raise Conflict(str(error)) from None
        backup["taken_at"] = now_iso()
        op_id = uuid.uuid4().hex
        with self.db.transaction(write=True) as tx:
            tx.lock("provision")
            self._expire(tx)
            tx.execute("INSERT INTO maint_ops(op_id,olt_id,serial,pon,onu_id,state,backup,commands_hash,actor,"
                       "created_at,updated_at,expires_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                       op_id, oid, serial, pon, onu_id, "preview", json.dumps(backup), replacer.digest(backup),
                       actor, now_iso(), now_iso(), int(time.time()) + TTL)
            tx.audit(actor, "maintenance.preview", f"{oid} {pon}:{onu_id}")
        self._event(op_id, actor, "backup", "gerado e conferido",
                    f'{len(backup["interface"]) + len(backup["omci"]) + 1} linhas, template {backup["template"]}, '
                    f'leitura em {time.monotonic() - started:.0f} s')
        return self.get(op_id)

    def _free_to_prepare(self, oid, serial, pon, onu_id):
        with self.db.transaction(write=True) as tx:
            tx.lock("provision")
            self._expire(tx)
            marks = ",".join("?" * len(OPEN))
            if tx.one(f"SELECT 1 AS x FROM maint_ops WHERE olt_id=? AND state IN ({marks})", oid, *OPEN):
                raise Conflict("Já existe um reprovisionamento em aberto nesta OLT. Só um equipamento por vez.")
            marks = ",".join("?" * len(PROVISION_OPEN))
            if tx.one(f"SELECT 1 AS x FROM provision_ops WHERE olt_id=? AND state IN ({marks}) "
                      "AND (serial=? OR (pon=? AND onu_id=?))", oid, *PROVISION_OPEN, serial, pon, onu_id):
                raise Conflict("Há uma autorização em aberto para este serial ou ID.")

    def cancel(self, user, op_id):
        op = self._load(op_id)
        if op["state"] == "recovery":
            self._state(op_id, "recovery", "partial")
        elif op["state"] in ("preview", "approved"):
            self._state(op_id, op["state"], "cancelled")
        else:
            raise Conflict("Somente o que ainda não foi executado pode ser cancelado.")
        self.service.releases.revoke(op_id)
        self._event(op_id, user["username"], "cancelamento", "cancelada")
        return self.get(op_id)

    def _authorize(self, user, data, ip):
        """Tudo o que depende da pessoa, incluindo a senha, antes de qualquer leitura."""
        op = self._load(data["op_id"])
        actor, state = user["username"], op["state"]
        if state not in ("preview", "partial", "uncertain"):
            raise Conflict("A operação expirou ou já foi tratada.")
        if (data["serial"] != op["serial"] or data["onu_id"] != op["onu_id"]
                or data["commands_hash"] != op["commands_hash"]):
            raise Conflict("Serial, ONU ID ou prévia não correspondem à operação.")
        if data["accept_outage"] is not True:
            raise Conflict("Confirme que o cliente ficará sem conexão.")
        if not self.service.auth.confirm(actor, data["password"], ip):
            self.db.audit(actor, "maintenance.password_refused", op["olt_id"])
            raise Conflict("Senha não confirmada.")
        return op

    def _confirm(self, user, op, job=None):
        actor, state = user["username"], op["state"]
        olt = self.service.lookup(op["olt_id"])
        if state == "preview":
            try:
                ports = self._ports(olt["id"])
                with self._tracked(olt, job, len(ports) + 5) as reader:
                    current = replacer.capture(reader, op["pon"], op["onu_id"], op["serial"], ports)
                if replacer.digest(current) != op["commands_hash"]:
                    raise writer.Refused("A configuração mudou depois do backup. Gere uma nova prévia.")
            except writer.Refused as error:
                self._state(op["op_id"], state, "rejected")
                self._event(op["op_id"], actor, "conferência na OLT", "recusada", error)
                raise Conflict(str(error)) from None
        new = "approved" if state == "preview" else "recovery"
        self._state(op["op_id"], state, new, approver=actor, expires_at=int(time.time()) + TTL)
        self.db.audit(actor, "maintenance." + new, f'{op["olt_id"]} {op["pon"]}:{op["onu_id"]}')
        self._event(op["op_id"], actor, "confirmação administrativa",
                    "confirmada" if new == "approved" else "retomada confirmada")
        return self.get(op["op_id"])

    def approve(self, user, data, ip):
        """Confirma a desautorização (prévia) ou a retomada da restauração (falha)."""
        return self._confirm(user, self._authorize(user, data, ip))

    def start_approve(self, user, data, ip):
        op = self._authorize(user, data, ip)
        return self.jobs.start("confirm", op["olt_id"], ("confirm", op["op_id"], user["username"]),
                               lambda job: self._confirm(user, op, job)["op_id"])

    def release(self, op_id, serial, actor="cli"):
        """Liberação de uso único para um equipamento. Criada no servidor, nunca pela API web."""
        op = self._load(op_id)
        if op["state"] not in ("approved", "recovery"):
            raise Conflict("Confirme a operação no painel antes de liberar.")
        if serial != op["serial"]:
            self._event(op_id, actor, "liberação temporária", "recusada", "serial digitado não corresponde")
            raise Conflict("Serial digitado não corresponde.")
        self.provisioning.releasable(op, actor, self._event, "maintenance.release_refused")
        until = self.service.releases.create("replace", op, actor)
        self.db.audit(actor, "maintenance.released", f'{op["olt_id"]} {op["pon"]}:{op["onu_id"]}')
        self._event(op_id, actor, "liberação temporária", "criada", "uso único, um equipamento, 10 minutos")
        return until

    def _executable(self, user, op_id):
        op = self._load(op_id)
        self.provisioning.refuse_if_closed(user["username"], op, self._event, "maintenance.blocked")
        if op["state"] not in ("approved", "recovery"):
            raise Conflict("Confirme a operação antes de executar.")
        if not self.service.releases.until("replace", op):
            raise Conflict("Sem liberação temporária válida para este equipamento.")
        return op

    def start_execute(self, user, op_id):
        op = self._executable(user, op_id)
        return self.jobs.start("execute", op["olt_id"], ("execute", op_id),
                               lambda job: self.execute(user, op_id, job)["op_id"])

    def execute(self, user, op_id, job=None):
        op = self._executable(user, op_id)
        actor, state, backup = user["username"], op["state"], op["backup"]
        olt = self.service.lookup(op["olt_id"])
        ports = self._ports(olt["id"])
        restore = state == "recovery"
        plan = replacer.commands(backup)
        allowed = plan["register"] + plan["service"] + ([] if restore else plan["deprovision"])
        grant = controlled.Grant(olt["id"], op["serial"], op["pon"], op["onu_id"], frozenset(allowed), removal=not restore)

        def record(step, outcome, detail=""):
            self._event(op_id, actor, step, outcome, detail)
            if job:
                self.jobs.update(job, step=f"{step}: {outcome}")

        if job:
            self.jobs.wait_turn(job)
        with self.service.scheduler.exclusive(olt["id"]):
            self._state(op_id, state, "executing")
            if not self.service.releases.consume("replace", op):
                self._state(op_id, "executing", state)
                raise Conflict("Sem liberação temporária válida para este equipamento.")
            record("liberação temporária", "consumida")
            final, message = "uncertain", "Falha inesperada durante a execução."
            sent = None
            try:
                with self.provisioning.writing(olt, grant, record) as channel:
                    sent = channel.sent
                    if self.service.simulated:
                        sent.clear()
                    before = op["result"].get("fingerprint")
                    if not before:  # a primeira, anterior a qualquer envio, vale também nas retomadas
                        before = fingerprint.take(channel.read("show running-config"))
                        self._result(op_id, "fingerprint", before)
                        record("impressão digital", "gravada", f'{len(before["registrations"])} cadastros')
                    result = replacer.execute(channel, backup, ports, record, restore_only=restore)
                    preserved = self._preservation(op, before, channel, record)
                self._result(op_id, "verification", result)
                final = "completed"
                message = "Configuração original restaurada. Internet não verificada."
                if backup["gpon_state"] == "working" and result["gpon_state"] != "working":
                    message = "Configuração restaurada, mas a ONU ainda não voltou a operar. Confira no local."
                if not preserved:
                    final = "uncertain"
                    message = ("Configuração do alvo restaurada, mas não foi possível comprovar que o restante "
                               "ficou igual. Não envie nada antes de conferir.")
            except writer.Refused as error:
                # Numa retomada, recusar não devolve o cliente: a pendência continua.
                final, message = "partial" if restore else "failed", str(error)
                record("execução", "recusada sem novos envios", error)
            except writer.Aborted as error:
                final, message = "uncertain" if error.uncertain else "partial", str(error)
            except DatabaseError:
                message = "Falha ao registrar o andamento. Confira a ONU antes de qualquer ação."
                raise
            except Exception:
                if not sent:
                    final, message = "partial" if restore else "failed", "Falha antes do primeiro envio."
                    record("execução", "recusada sem novos envios", message)
            finally:
                self._state(op_id, "executing", final)
        self._result(op_id, "message", message)
        self.db.audit(actor, "maintenance." + final, f'{op["olt_id"]} {op["pon"]}:{op["onu_id"]}')
        return self.get(op_id)

    def _checkable(self, op_id):
        op = self._load(op_id)
        if op["state"] not in ("completed", "partial", "uncertain"):
            raise Conflict("Só há o que verificar depois de uma execução.")
        return op

    def start_check(self, user, op_id):
        op = self._checkable(op_id)
        return self.jobs.start("check", op["olt_id"], ("check", op_id, user["username"]),
                               lambda job: self.check(user, op_id, job)["op_id"])

    def _preservation(self, op, before, reader, record):
        """Compara todo o restante da OLT com a impressão digital anterior à operação."""
        try:
            after = fingerprint.take(reader.read("show running-config"))
        except Exception:
            record("demais ONUs", "não conferidas", "falha ao reler a configuração")
            return False
        found = fingerprint.compare(before, after, op["pon"], op["onu_id"])
        self._result(op["op_id"], "preservation", dict(preserved=found["preserved"], others=found["others"][:20],
                                                       changed=len(found["others"]), at=now_iso()))
        record("demais ONUs", "alteração fora do alvo" if found["others"] else "sem alteração",
               ", ".join(found["others"][:5]) if found["others"] else f'{found["preserved"]} cadastros iguais')
        return not found["others"]

    def check(self, user, op_id, job=None):
        op = self._checkable(op_id)
        olt = self.service.lookup(op["olt_id"])
        ports = self._ports(olt["id"])
        with self._tracked(olt, job, len(ports) + 2) as reader:
            try:
                now = replacer.observe(reader, op["backup"], ports, tolerate=True)
            except Exception:
                raise Conflict("Leitura incompleta. Repita a consulta.") from None
            if op["result"].get("fingerprint"):
                self._preservation(op, op["result"]["fingerprint"], reader,
                                   lambda *a: self._event(op_id, user["username"], *a))
        self._result(op_id, "reconciliation", dict(situation=now["situation"], at=now_iso()))
        self._event(op_id, user["username"], "verificação por leitura", now["situation"])
        return self.get(op_id)

    def resolve(self, user, op_id, note):
        op = self._load(op_id)
        if op["state"] not in ("partial", "uncertain"):
            raise Conflict("A operação não está pendente.")
        if not op["result"].get("reconciliation"):
            raise Conflict("Faça primeiro a leitura de reconciliação.")
        if not isinstance(note, str) or not _NOTE.fullmatch(note.strip()):
            raise ValueError("Descreva o que foi conferido (8 a 200 caracteres simples).")
        self._state(op_id, op["state"], "resolved")
        self._event(op_id, user["username"], "resolução manual", "encerrada", note.strip())
        self.db.audit(user["username"], "maintenance.resolved", op["olt_id"])
        return self.get(op_id)
