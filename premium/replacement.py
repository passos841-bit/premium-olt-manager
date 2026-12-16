"""Operações em ONUs existentes: backup, prévia, confirmação com senha, execução e retomada.

Cada operação vale para um único equipamento (serial, porta e ID). Nada é enviado sem a senha do
administrador, e nada é repetido sozinho.
"""
import json
import re
import time
import uuid
from contextlib import contextmanager, suppress

from .db import Conflict, DatabaseError, now_iso
from .provisioning import OPEN as PROVISION_OPEN, Blocked, _NOTE, _OP
from .zte import channel as controlled, parsers, replacer, writer

TTL = 600
PENDING_TRIES, PENDING_WAIT = 12, 5.0  # até 1 minuto
VEIP_ATTEMPTS = 2  # reinícios por operação; depois disso é caso de ir ao local
OPEN = ("preview", "approved", "executing", "partial", "uncertain", "recovery")
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9 _.\-]{0,63}")
_DESCRIPTION = re.compile(r"[A-Za-z0-9 _.\-]{1,128}")


def _optical_fields(power):
    """A amostra inteira da mesma leitura, ou a anterior marcada como desatualizada."""
    if power.get("onu_rx") is None:
        return dict(optical_stale=True)
    at = now_iso()
    sample = {k: power.get(k) for k in ("onu_rx", "onu_tx", "olt_rx", "olt_tx", "up_loss", "down_loss")}
    return dict(sample, optical_at=at, rx_dbm=power["onu_rx"], rx_at=at, optical_stale=False)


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
        # Confirmações antigas não usadas voltam a ser pendência: o equipamento segue bloqueado.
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
            for row in tx.all("SELECT op_id,backup FROM maint_ops WHERE state='executing'"):
                # exclusão interrompida não fica pendente: o administrador confere e repete
                state = "failed" if json.loads(row["backup"]).get("definitive") else "uncertain"
                tx.execute("UPDATE maint_ops SET state=?,updated_at=? WHERE op_id=?", state, now_iso(), row["op_id"])

    def listing(self):
        with self.db.transaction(write=True) as tx:
            tx.lock("provision")
            self._expire(tx)
            rows = tx.all("SELECT op_id,olt_id,serial,pon,onu_id,state,actor,approver,created_at,backup "
                          "FROM maint_ops ORDER BY created_at DESC LIMIT 200")
        restored, out = set(), []
        for row in rows:  # da mais recente para a mais antiga
            backup = json.loads(row.pop("backup"))
            row.update(kind=replacer.kind_of(backup), name=backup.get("name"))
            key = (row["olt_id"], row["serial"])
            row["restorable"] = row["kind"] == "remove" and row["state"] in ("completed", "resolved") \
                and not backup.get("definitive") and key not in restored
            if row["state"] == "completed":
                restored.add(key)  # qualquer conclusão posterior encerra a remoção anterior
            out.append(row)
        return out

    def get(self, op_id):
        op = self._load(op_id)
        with self.db.transaction() as tx:
            events = tx.all("SELECT seq,at,actor,step,outcome,detail FROM maint_events WHERE op_id=? ORDER BY seq",
                            op_id)
        op["result"].pop("fingerprint", None)  # só hashes, de uso interno
        return dict(op, kind=replacer.kind_of(op["backup"]), simulated=self.service.simulated, events=events,
                    **self._authorization(op, events),
                    commands=replacer.commands(op["backup"]), executable=self.provisioning.writable(op))

    def _authorization(self, op, events):
        """É a retomada de uma autorização nova? A OLT já respondeu 63865 ao serviço?"""
        with self.db.transaction() as tx:
            row = tx.one("SELECT op_id FROM provision_ops WHERE olt_id=? AND serial=? AND pon=? AND onu_id=? "
                         "AND state IN ('partial','uncertain') ORDER BY created_at DESC LIMIT 1",
                         op["olt_id"], op["serial"], op["pon"], op["onu_id"])
            sources = tx.all("SELECT detail FROM provision_events WHERE op_id=?", row["op_id"]) if row else []
        authorization = bool(row) and replacer.kind_of(op["backup"]) == "restore"
        refused = any("63865" in e["detail"] for e in [*sources, *events])
        # Reprovisionar (ou restaurar o backup dele) recusado no mesmo comando usa a mesma recuperação.
        recoverable = authorization or (refused and replacer.kind_of(op["backup"]) in ("reprovision", "restore"))
        np_error = recoverable and refused
        attempts = sum(e["step"] == "recuperação VEIP" and e["outcome"] == "reinício solicitado" for e in events)
        return dict(authorization=authorization, recoverable=recoverable, np_error=np_error, veip_attempts=attempts)

    def diagnose(self, user, op_id):
        """Só leituras: configuração que falta, GPON, OMCC e o que a HGU declara sobre a VEIP."""
        op = self._load(op_id)
        olt = self.service.lookup(op["olt_id"])
        with self.provisioning._reader(olt) as reader:
            try:
                found = replacer.diagnose(reader, op["backup"])
            except Exception:
                raise Conflict("Leitura incompleta. Repita o diagnóstico.") from None
        self._result(op_id, "diagnosis", dict(found, at=now_iso()))
        self._event(op_id, user["username"], "diagnóstico da VEIP", f'{found["state"]}, OMCC {found["omcc"]}',
                    f'VEIP declarada {found["veip_number"]}; faltam {len(found["missing"])} linhas')
        return self.get(op_id)

    def start_recover(self, user, data, ip):
        op = self._authorize(user, data, ip, veip=True)
        return self.jobs.start("execute", op["olt_id"], ("execute", op["op_id"]),
                               lambda job: self._execute(user, op, job, veip=True)["op_id"])

    def recover_veip(self, user, data, ip):
        return self._execute(user, self._authorize(user, data, ip, veip=True), veip=True)

    def _request(self, data):
        """Conferências que não precisam da OLT: erros aparecem na hora."""
        olt = self.service.lookup(data["olt_id"])
        oid, serial, pon, onu_id = olt["id"], data["serial"], data["pon"], data["onu_id"]
        if type(onu_id) is not int or not all(isinstance(v, str) for v in (serial, pon)):
            raise ValueError("Informe serial, porta e ONU ID.")
        if olt["status"] != "online":
            raise Conflict("Sincronize a OLT antes de preparar a operação.")
        snapshot = self.inventory.snapshot(oid)
        kind = data.get("kind", "reprovision")
        if kind not in replacer.KINDS:
            raise ValueError("Operação desconhecida.")
        if kind != "restore" and not any(
                o["serial"] == serial and o["pon"] == pon and o["onu_id"] == onu_id and o.get("present", True)
                for o in snapshot["onus"]):
            raise Conflict("Serial, porta e ONU ID não correspondem ao inventário.")
        params = self._params(kind, data.get("params") or {}, snapshot)
        return olt, serial, pon, onu_id, {p["pon"] for p in snapshot["ports"]}, kind, params

    @staticmethod
    def _params(kind, params, snapshot):
        if kind == "rename":
            fields = {k: " ".join(str(params.get(k) or "").split()) for k in ("name", "description")}
            fields["description"] = fields["description"] or "none"
            if not _NAME.fullmatch(fields["name"]) or not _DESCRIPTION.fullmatch(fields["description"]):
                raise ValueError("Use letras sem acento, números, espaço, ponto, hífen ou sublinhado.")
            return fields
        if kind == "speed":
            chosen = {k: params.get(k) for k in ("upload", "download")}
            for key, direction in (("upload", "up"), ("download", "down")):
                if not any(p["name"] == chosen[key] and p["direction"] == direction for p in snapshot["profiles"]):
                    raise ValueError("Escolha perfis existentes na OLT.")
            return chosen
        return None

    def start_prepare(self, user, data):
        olt, serial, pon, onu_id, _, kind, _ = self._request(data)
        oid, actor = olt["id"], user["username"]
        self._discard_previews(oid, serial, actor)
        self._free_to_prepare(oid, serial, pon, onu_id)

        def work(job):
            return self.prepare(user, data, job)["op_id"]
        view = self.jobs.start("backup", oid, ("backup", serial, pon, onu_id, kind, actor), work)
        self.db.audit(actor, "maintenance.read_started", f"{oid} {pon}:{onu_id} {kind}")
        return view

    def _discard_previews(self, oid, serial, actor):
        """Uma prévia nunca enviou nada: pedir outra substitui a anterior da mesma pessoa."""
        with self.db.transaction(write=True) as tx:
            tx.lock("provision")
            tx.execute("UPDATE maint_ops SET state='cancelled',updated_at=? WHERE state='preview' AND olt_id=? "
                       "AND serial=? AND actor=?", now_iso(), oid, serial, actor)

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
        olt, serial, pon, onu_id, ports, kind, params = self._request(data)
        oid, actor = olt["id"], user["username"]
        self._discard_previews(oid, serial, actor)
        self._free_to_prepare(oid, serial, pon, onu_id)
        source = None
        if kind == "restore":
            source = self._load(data.get("source"))
            if (source["olt_id"], source["serial"], source["pon"], source["onu_id"]) != (oid, serial, pon, onu_id):
                raise Conflict("O backup escolhido é de outro equipamento.")
        started = time.monotonic()
        try:
            with self._tracked(olt, job, {"rename": 2, "reboot": 2, "remove": 1}.get(kind, 5)) as reader:
                if source:
                    if source["backup"].get("light"):
                        raise writer.Refused("Esta operação não guardou configuração para restaurar.")
                    if source["backup"].get("definitive"):
                        raise writer.Refused("Exclusão definitiva não tem backup. Autorize como ONU nova.")
                    backup = dict(source["backup"])
                    found = replacer.observe(reader, backup, ports, tolerate=True)["situation"]
                    if found not in ("removed", "registered_empty", "partial"):
                        raise writer.Refused("A posição não está livre para restaurar este backup "
                                             "(ONU já configurada, ou ID ocupado por outra).")
                elif kind == "remove":
                    backup = replacer.identity(reader, pon, onu_id, serial, ports)
                    backup["name"] = next((o.get("name") for o in self.inventory.snapshot(oid)["onus"]
                                           if o["serial"] == serial), None) or serial
                elif kind in ("rename", "reboot"):
                    backup = replacer.essentials(reader, pon, onu_id, serial, ports, kind)
                    backup["name"] = next((o.get("name") for o in self.inventory.snapshot(oid)["onus"]
                                           if o["serial"] == serial), None) or serial
                else:
                    backup = replacer.capture(reader, pon, onu_id, serial, ports)
        except writer.Refused as error:
            self.db.audit(actor, "maintenance.rejected", f"{oid} {pon}:{onu_id}")
            raise Conflict(str(error)) from None
        except (Conflict, DatabaseError):
            raise
        except Exception:
            raise Conflict("Leitura incompleta. Nada foi alterado.") from None
        if kind == "reboot" and backup["gpon_state"] != "working":
            raise Conflict("A ONU não está working. O reinício por OMCI não chega até ela.")
        backup.update(kind=kind, params=params)
        light = backup.get("light")
        stored = source["backup"] if source else None if kind == "remove" or light else self._stored(oid, serial, backup)
        backup["taken_at"] = stored["taken_at"] if stored else now_iso()
        op_id = uuid.uuid4().hex
        with self.db.transaction(write=True) as tx:
            tx.lock("provision")
            self._expire(tx)
            tx.execute("INSERT INTO maint_ops(op_id,olt_id,serial,pon,onu_id,state,backup,commands_hash,actor,"
                       "created_at,updated_at,expires_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                       op_id, oid, serial, pon, onu_id, "preview", json.dumps(backup), replacer.digest(backup),
                       actor, now_iso(), now_iso(), int(time.time()) + TTL)
            tx.audit(actor, "maintenance.preview", f"{oid} {pon}:{onu_id} {kind}")
        if kind == "remove":
            self._event(op_id, actor, "exclusão definitiva", "preparada",
                        f'{backup["name"]} · {serial} · {pon}:{onu_id}; sem backup')
        elif light:
            self._event(op_id, actor, "conferência da ONU", "serial, porta e ID conferidos",
                        f'sem backup; leitura em {time.monotonic() - started:.0f} s')
        else:
            self._event(op_id, actor, "backup da ONU",
                        "reaproveitado: igual à configuração atual" if stored else "configuração individual salva",
                        f'{len(backup["interface"]) + len(backup["omci"]) + 1} linhas, template {backup["template"]}, '
                        f'leitura em {time.monotonic() - started:.0f} s')
        return self.get(op_id)

    def _stored(self, oid, serial, current):
        """O backup mais recente desta ONU, se a configuração de agora for a mesma."""
        keys = ("pon", "onu_id", "registration", "interface", "omci")
        with self.db.transaction() as tx:
            row = tx.one("SELECT backup FROM maint_ops WHERE olt_id=? AND serial=? ORDER BY created_at DESC LIMIT 1",
                         oid, serial)
        if not row:
            return None
        saved = json.loads(row["backup"])
        return saved if all(saved.get(k) == current[k] for k in keys) else None

    def _free_to_prepare(self, oid, serial, pon, onu_id):
        with self.db.transaction(write=True) as tx:
            tx.lock("provision")
            self._expire(tx)
            marks = ",".join("?" * len(OPEN))
            if tx.one(f"SELECT 1 AS x FROM maint_ops WHERE olt_id=? AND state IN ({marks}) "
                      "AND (serial=? OR (pon=? AND onu_id=?))", oid, *OPEN, serial, pon, onu_id):
                raise Conflict("Esta ONU já tem uma operação em aberto. Abra-a na lista para retomar ou encerrar.")
            marks = ",".join("?" * len(PROVISION_OPEN))
            if tx.one(f"SELECT 1 AS x FROM provision_ops WHERE olt_id=? AND state IN ({marks}) "
                      "AND (serial=? OR (pon=? AND onu_id=?))", oid, *PROVISION_OPEN, serial, pon, onu_id):
                raise Conflict("Há uma autorização em aberto para este serial ou ID.")

    def adopt(self, provision, actor):
        """Autorização interrompida vira uma restauração pendente: retomar envia só o que falta."""
        plan = provision["plan"]
        commands = writer.phases(plan)
        register, service = commands
        index = f'gpon-onu_{plan["pon"]}:{plan["onu_id"]}'
        first, second = service.index(f"interface {index}") + 1, service.index(f"pon-onu-mng {index}") + 1
        backup = dict({k: plan[k] for k in ("serial", "pon", "onu_id", "model", "name", "template", "vlan",
                                            "user_vlan", "upload", "download")},
                      description=plan.get("description") or "none",
                      registration=next(c for c in register if c.startswith("onu ")),
                      interface=service[first:service.index("exit", first)], omci=service[second:-2],
                      gpon_state="working", onu_rx=None, taken_at=now_iso(), kind="restore", params=None)
        op_id = uuid.uuid4().hex
        with self.db.transaction(write=True) as tx:
            tx.lock("provision")
            tx.execute("INSERT INTO maint_ops(op_id,olt_id,serial,pon,onu_id,state,backup,commands_hash,actor,"
                       "created_at,updated_at,expires_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                       op_id, provision["olt_id"], plan["serial"], plan["pon"], plan["onu_id"], "partial",
                       json.dumps(backup), replacer.digest(backup), actor, now_iso(), now_iso(), 0)
        self._event(op_id, actor, "autorização interrompida", "pendente de retomada")

    def enroll(self, olt, plan, state, rx=None):
        """Grava a HGU confirmada na lista de autorizadas e a tira das não autorizadas."""
        snapshot = self.inventory.snapshot(olt["id"])
        sample = {k: plan[k] for k in ("serial", "pon", "onu_id", "model", "name", "description", "vlan",
                                       "user_vlan", "upload", "download", "template") if k in plan}
        sample.update(rack=next((p["rack"] for p in snapshot["ports"] if p["pon"] == plan["pon"]), 1),
                      admin="enable", state=state, last_state=state,
                      services=[dict(service_port=1, user_vlan=plan["user_vlan"], vlan=plan["vlan"])])
        if rx is not None:
            sample.update(rx_dbm=rx, rx_at=now_iso())
        self.inventory.register(olt["id"], sample)
        self.inventory.update_pending(olt["id"], [dict(pon=p["pon"], serial=p["serial"])
                                                  for p in snapshot["pending"] if p["serial"] != plan["serial"]])

    def _finish_authorization(self, olt, op, result, record):
        """Cadastro no banco e fim da pendência. Configuração aceita não é serviço comprovado."""
        self.enroll(olt, op["backup"], result["gpon_state"], result["onu_rx"])
        found = None
        try:
            with self.provisioning._reader(olt) as reader:
                found = replacer.diagnose(reader, op["backup"])
            self._result(op["op_id"], "diagnosis", dict(found, at=now_iso()))
        except Exception:
            record("diagnóstico da VEIP", "não realizado")
        veip = found["veip_number"] if found and found["veip_number"] is not None else "não informada"
        message = (f'Configuração aplicada e igual à planejada. GPON {result["gpon_state"]}, OMCC {result["omcc"]}. '
                   f'VEIP declarada pela HGU: {veip}. Funcionamento da VEIP e navegação NÃO confirmados: '
                   "teste com o cliente.")
        with self.db.transaction(write=True) as tx:
            tx.lock("provision")
            tx.lock("inventory")
            for row in tx.all("SELECT op_id,result FROM provision_ops WHERE olt_id=? AND serial=? AND state IN "
                              "('partial','uncertain')", op["olt_id"], op["serial"]):
                saved = dict(json.loads(row["result"]), message=message, verification=dict(
                    checked=True, registered=True, configured=True, template=True, gpon_state=result["gpon_state"],
                    onu_rx=result["onu_rx"], internet="nao_verificada"))
                tx.execute("UPDATE provision_ops SET state='authorized',result=?,updated_at=? WHERE op_id=?",
                           json.dumps(saved), now_iso(), row["op_id"])
            tx.execute("DELETE FROM reservations WHERE olt_id=? AND serial=?", op["olt_id"], op["serial"])
        return message

    def cancel(self, user, op_id):
        op = self._load(op_id)
        if op["state"] == "recovery":
            self._state(op_id, "recovery", "partial")
        elif op["state"] in ("preview", "approved"):
            self._state(op_id, op["state"], "cancelled")
        else:
            raise Conflict("Somente o que ainda não foi executado pode ser cancelado.")
        self._event(op_id, user["username"], "cancelamento", "cancelada")
        return self.get(op_id)

    def _authorize(self, user, data, ip, *, veip=False):
        """Tudo o que depende da pessoa, incluindo a senha, antes de falar com a OLT."""
        op = self._load(data["op_id"])
        actor = user["username"]
        self.provisioning.refuse_if_closed(actor, op, self._event, "maintenance.blocked")
        if op["state"] not in ("preview", "approved", "partial", "uncertain", "recovery"):
            raise Conflict("A operação expirou ou já foi tratada.")
        if data["serial"] != op["serial"] or data["commands_hash"] != op["commands_hash"]:
            raise Conflict("Serial ou prévia não correspondem à operação.")
        with self.db.transaction() as tx:
            events = tx.all("SELECT step,outcome,detail FROM maint_events WHERE op_id=?", op["op_id"])
        about = self._authorization(op, events)
        if veip:
            if not about["recoverable"] or op["state"] == "preview":
                raise Conflict("A recuperação da VEIP vale só para um serviço interrompido desta HGU.")
            if data.get("accept_reboot") is not True:
                raise Conflict("Confirme que esta HGU pode ser reiniciada.")
        elif about["np_error"]:
            raise Conflict("A OLT recusou o serviço (63865). Repetir não resolve: use Recuperar VEIP.")
        if not self.service.auth.confirm(actor, data["password"], ip):
            self.db.audit(actor, "maintenance.password_refused", op["olt_id"])
            raise Conflict("Senha não confirmada.")
        self._event(op["op_id"], actor, "confirmação administrativa",
                    "confirmada" if op["state"] == "preview" else "retomada confirmada")
        return op

    def start_run(self, user, data, ip):
        op = self._authorize(user, data, ip)
        return self.jobs.start("execute", op["olt_id"], ("execute", op["op_id"]),
                               lambda job: self._execute(user, op, job)["op_id"])

    def run(self, user, data, ip):
        """Confirma com a senha e executa (ou retoma) a operação."""
        return self._execute(user, self._authorize(user, data, ip))

    def _execute(self, user, op, job=None, *, veip=False):
        op_id, actor, state, backup = op["op_id"], user["username"], op["state"], op["backup"]
        olt = self.service.lookup(op["olt_id"])
        ports = self._ports(olt["id"])
        kind, resume = replacer.kind_of(backup), state != "preview"
        plan = replacer.commands(backup)
        restore = resume and kind in ("reprovision", "restore")
        removal = "deprovision" in plan and not restore
        allowed = sum((lines for phase, lines in plan.items() if phase != "deprovision" or removal), [])
        with self.db.transaction() as tx:
            events = tx.all("SELECT step,outcome,detail FROM maint_events WHERE op_id=?", op_id)
        about = self._authorization(op, events)
        authorization, attempts = about["authorization"], about["veip_attempts"]
        if veip:
            allowed, removal = replacer.veip_commands(backup), False
        grant = controlled.Grant(olt["id"], op["serial"], op["pon"], op["onu_id"], frozenset(allowed),
                                 removal=removal, reboot=veip or kind == "reboot")

        sends = sum(len(lines) for phase, lines in plan.items() if phase != "deprovision" or removal)
        checks = {"remove": 2, "reprovision": 5 if resume else 7, "restore": 5, "reboot": 2, "rename": 2}.get(kind, 3)

        def record(step, outcome, detail=""):
            self._event(op_id, actor, step, outcome, detail)
            if job:
                done = job["done"] + (outcome in ("confirmado", "aprovada", "confirmada", "encontrada", "concluída")
                                      or step == "estado GPON depois")
                what = f" ({detail})" if outcome == "enviando" else ""
                self.jobs.update(job, step=f"{step}: {outcome}{what}", done=min(done, job["total"]))

        if job:
            self.jobs.wait_turn(job)
            self.jobs.update(job, total=sends + checks, done=0, step="Conectando à OLT")
        with self.service.scheduler.exclusive(olt["id"]):
            self._state(op_id, state, "executing", approver=actor)
            final, message = "uncertain", "Falha inesperada durante a execução."
            untouched = "partial" if resume else "failed"  # recusar uma retomada não resolve a pendência
            sent = None
            try:
                with self.provisioning.writing(olt, grant, record) as channel:
                    sent = channel.sent
                    if self.service.simulated:
                        sent.clear()
                    if veip:
                        result = replacer.recover_veip(channel, backup, ports, record,
                                                       reboot_allowed=attempts < VEIP_ATTEMPTS)
                    else:
                        result = replacer.execute(channel, backup, ports, record, restore_only=restore)
                    # Cada conferência releu a porta e teria interrompido se outra ONU dela mudasse.
                    if not (kind == "reboot" and backup.get("light")):  # reinício não relê a porta
                        self._result(op_id, "preservation", dict(preserved=result["neighbors"], changed=0, others=[],
                                                                 pon=op["pon"], at=now_iso()))
                self._result(op_id, "verification", result)
                final, message = "completed", self._success(kind, backup, result)
            except writer.Refused as error:
                final, message = untouched, str(error)
                record("execução", "recusada sem novos envios", error)
            except writer.Aborted as error:
                final, message = "uncertain" if error.uncertain else "partial", str(error)
            except DatabaseError:
                message = "Falha ao registrar o andamento. Confira a ONU antes de qualquer ação."
                raise
            except Exception:
                if not sent:
                    final, message = untouched, "Falha antes do primeiro envio."
                    record("execução", "recusada sem novos envios", message)
            finally:
                self._state(op_id, "executing", final)
        if kind == "remove":
            stored = final
            final, message = self._conclude_removal(olt, op, final, message, record)
            if final != stored:
                self._state(op_id, stored, final)
        if final == "completed" and authorization:
            message = self._finish_authorization(olt, op, result, record)
        if final in ("partial", "uncertain") and sent and kind in ("reprovision", "restore", "reboot"):
            # O que estava na tela é de antes da intervenção: não apresentar como atual.
            self.inventory.patch(op["olt_id"], op["serial"], state="unknown", optical_stale=True)
        self._result(op_id, "message", message)
        self.db.audit(actor, "maintenance." + final, f'{op["olt_id"]} {op["pon"]}:{op["onu_id"]} {kind}')
        if final == "completed" and kind != "remove":
            if not authorization:
                self._reflect(op, kind, result)
                if kind == "reprovision":
                    self._leave_pending(op)
            if kind == "restore":
                if not self.service.simulated:
                    with suppress(Conflict):
                        self.service.scheduler.request(olt["id"], actor)
        return self.get(op_id)

    def _conclude_removal(self, olt, op, final, message, record):
        """Uma exclusão nunca fica pendente: termina concluída ou recusada, conforme o que a OLT mostra."""
        if final in ("partial", "uncertain"):
            try:
                with self.provisioning._reader(olt) as reader:
                    _, registered = parsers.port_config(
                        reader.read(f'show running-config interface gpon-olt_{op["pon"]}'), op["pon"])
                gone = all(sn != op["serial"] for _, sn in registered.values())
            except Exception:
                gone = None
            if gone:
                final = "completed"
                message = f"ONU excluída. Aviso: {message}"
            else:
                final = "failed"
                message += (" A ONU continua cadastrada; repita a exclusão." if gone is False else
                            " Não foi possível confirmar. Confira a ONU e repita a exclusão se ela continuar lá.")
        if final == "completed":
            self.inventory.purge(op["olt_id"], op["serial"])
            self._refresh_pending(olt, op["serial"], record)
        return final, message

    def _refresh_pending(self, olt, serial, record):
        """A ONU excluída leva alguns segundos para aparecer como não autorizada."""
        record("lista de não autorizadas", "atualizando")
        try:
            with self.provisioning._reader(olt) as reader:
                for attempt in range(PENDING_TRIES):
                    found = parsers.pending(reader.read("show gpon onu uncfg"))
                    if any(r["serial"] == serial for r in found) or attempt + 1 == PENDING_TRIES:
                        break
                    time.sleep(0 if self.service.simulated else PENDING_WAIT)
            self.inventory.update_pending(olt["id"], found)
            record("lista de não autorizadas", "atualizada" if any(r["serial"] == serial for r in found)
                   else "a ONU ainda não apareceu", "")
        except Exception:
            record("lista de não autorizadas", "não atualizada", "use Buscar agora")

    @staticmethod
    def _success(kind, backup, result):
        if kind == "remove":
            return "ONU excluída definitivamente. Para voltar, autorize como equipamento novo."
        done = {"rename": "Nome e descrição alterados.", "speed": "Velocidade alterada.",
                "reboot": "ONU reiniciada."}.get(kind, "Configuração original restaurada.")
        if kind in ("reprovision", "restore"):
            rx = "sem leitura válida" if result["onu_rx"] is None else f'{result["onu_rx"]} dBm'
            done += f' GPON {result["gpon_state"]}, OMCC {result["omcc"]}, ONU Rx {rx}.'
            if result["gpon_state"] != "working" and backup["gpon_state"] == "working":
                done += " A ONU ainda não voltou a operar. Confira no local."
            return done + " Sem write: a OLT não grava isto na memória. Navegação NÃO confirmada: teste com o cliente."
        if result["gpon_state"] != "working" and (kind == "reboot" or backup["gpon_state"] == "working"):
            done += " A ONU ainda não voltou a operar. Confira no local."
        return done + " Sem write: a OLT não grava isto na memória. Internet não verificada."

    def _reflect(self, op, kind, result):
        """Atualiza o inventário local sem esperar a próxima coleta."""
        backup, fields = op["backup"], {}
        if kind == "rename" and backup.get("light"):
            fields = dict(backup["params"], config_at=now_iso())
        elif not backup.get("light"):
            values = replacer.target(backup)
            lines = "\n".join([f'interface gpon-onu_{op["pon"]}:{op["onu_id"]}', *values["interface"]])
            details = parsers.interface(lines, f'{op["pon"]}:{op["onu_id"]}')
            fields = {k: details[k] for k in ("name", "description", "upload", "download", "vlan", "user_vlan")}
            fields["config_at"] = now_iso()
        if result["gpon_state"] != "unknown":
            fields.update(state=result["gpon_state"], omcc=result["omcc"])
            fields.update(_optical_fields(result.get("optical") or {}))
        self.inventory.patch(op["olt_id"], op["serial"], present=True, **fields)

    def _leave_pending(self, op):
        """Uma coleta durante a operação pode ter listado a HGU como não autorizada."""
        pending = self.inventory.snapshot(op["olt_id"])["pending"]
        if any(p["serial"] == op["serial"] for p in pending):
            self.inventory.update_pending(op["olt_id"], [dict(pon=p["pon"], serial=p["serial"])
                                                         for p in pending if p["serial"] != op["serial"]])

    def live(self, user, data):
        """Configuração, estado e sinal lidos agora, gravados também no inventário."""
        olt, serial, pon, onu_id, _, _, _ = self._request(dict(data, kind="reprovision"))
        index = f"{pon}:{onu_id}"
        with self.provisioning._reader(olt) as reader:
            try:
                _, registered = parsers.port_config(reader.read(f"show running-config interface gpon-olt_{pon}"), pon)
                if registered.get(onu_id, ("", ""))[1] != serial:
                    raise Conflict("O serial não está mais neste ONU ID. Sincronize a OLT.")
                raw_if = reader.read(f"show running-config interface gpon-onu_{index}")
                raw_mng = reader.read(f"show onu running config gpon-onu_{index}")
                row = parsers.states(reader.read(f"show gpon onu state gpon-olt_{pon}"), pon).get(onu_id, {})
                power = {}
                if row.get("state") == "working":
                    power = parsers.optical(reader.read(f"show pon power attenuation gpon-onu_{index}"))
                details = parsers.interface(raw_if, index)
            except Conflict:
                raise
            except Exception:
                raise Conflict("Leitura incompleta. Repita a consulta.") from None
        fields = {k: details[k] for k in ("name", "description", "upload", "download", "vlan", "user_vlan")}
        fields.update(state=row.get("state", "unknown"), omcc=row.get("omcc", "unknown"), config_at=now_iso())
        self.inventory.patch(olt["id"], serial, **fields, **_optical_fields(power))
        self.db.audit(user["username"], "maintenance.consulted", f"{olt['id']} {index}")
        config = "\n".join([f"interface gpon-onu_{index}",
                            *(" " + x for x in replacer.block(raw_if, f"interface gpon-onu_{index}") or []),
                            f"pon-onu-mng gpon-onu_{index}",
                            *(" " + x for x in replacer.block(raw_mng, f"pon-onu-mng gpon-onu_{index}") or [])])
        return dict(fields, config=config, onu_rx=power.get("onu_rx"), olt_rx=power.get("olt_rx"), at=now_iso())

    def _checkable(self, op_id):
        op = self._load(op_id)
        if op["state"] not in ("completed", "partial", "uncertain"):
            raise Conflict("Só há o que verificar depois de uma execução.")
        return op

    def start_check(self, user, op_id):
        op = self._checkable(op_id)
        return self.jobs.start("check", op["olt_id"], ("check", op_id, user["username"]),
                               lambda job: self.check(user, op_id, job)["op_id"])

    def check(self, user, op_id, job=None):
        op = self._checkable(op_id)
        olt = self.service.lookup(op["olt_id"])
        ports = self._ports(olt["id"])
        with self._tracked(olt, job, 3) as reader:
            try:
                now = replacer.observe(reader, op["backup"], ports, tolerate=True)
            except Exception:
                raise Conflict("Leitura incompleta. Repita a consulta.") from None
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
