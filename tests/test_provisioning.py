"""Autorização de ONU nova: somente simulador. Nenhum teste abre conexão com equipamento."""
import hashlib
import json
import os
import secrets
import threading
import time
from unittest import TestCase, mock, skipUnless
from urllib.parse import quote

from premium import auth, settings
from premium.api import Api, COOKIE
from premium.db import Conflict, DatabaseError
from premium.provisioning import Blocked
from premium.service import Service
from premium.zte import plans, writer
from premium.zte.driver import _Session, allow
from premium.zte.simulator import SimulatedChannel, SimulatedOLT
from tests.helpers import account, laboratory, plan

USER = dict(username="operator", role="operator")
NEW = "TEST00000001"


class Base(TestCase):
    """Laboratório com contas. O mesmo conjunto roda no PostgreSQL isolado."""

    def make_service(self):
        return laboratory()

    def setUp(self):
        # scrypt de produção custa ~0,4 s por conta. O custo é testado em test_application.
        cheap = mock.patch("premium.auth._hash", lambda password, salt:
                           f"{auth._HASH_VERSION}${salt}${hashlib.sha256((salt + password).encode()).hexdigest()}")
        cheap.start()
        self.addCleanup(cheap.stop)
        self.svc = self.make_service()
        self.flow = self.svc.provisioning
        self.secret = {role: account(self.svc, role)["password"] for role in ("admin", "operator")}
        self.admin = dict(username="admin", role="admin")

    def approve(self, op, **changes):
        data = dict(op_id=op["op_id"], serial=op["serial"], commands_hash=op["commands_hash"],
                    password=self.secret["admin"], accept_warnings=True)
        approved = self.flow.approve(self.admin, dict(data, **changes), "lab")
        self.flow.release(approved["op_id"], approved["serial"])
        return approved

    def ready(self, **changes):
        return self.approve(self.flow.draft(USER, dict(plan(), **changes)))

    def run_with(self, faults=None, state="working", **changes):
        op = self.ready(**changes)
        self.flow._channels["amaro"] = SimulatedChannel(faults, state=state)
        return self.flow.execute(self.admin, op["op_id"])

    def channel(self):
        return self.flow.channel("amaro")


class FlowCases:
    def test_three_templates_complete_and_report_internet_as_unverified(self):
        for template in plans.TEMPLATES:
            self.svc = self.make_service()
            self.flow = self.svc.provisioning
            self.secret = {r: account(self.svc, r)["password"] for r in ("admin", "operator")}
            model = "ONT-1GE" if template == "flow-1ge-v1" else "HGU-MITRA/ASKY"
            op = self.run_with(template=template, model=model)
            self.assertEqual(op["state"], "authorized", (template, op["result"]))
            check = op["result"]["verification"]
            self.assertEqual((check["registered"], check["configured"], check["template"], check["gpon_state"],
                              check["onu_rx"], check["internet"]),
                             (True, True, True, "working", -19.5, "nao_verificada"))
            sent = self.channel().sent
            self.assertEqual(sent, op["register_commands"] + op["service_commands"])
            self.assertNotIn("write", sent)
            self.assertFalse(any(c.startswith("no ") or "reboot" in c for c in sent))

    def test_gpon_down_is_authorized_but_not_operational(self):
        op = self.run_with(state="LOS")
        check = op["result"]["verification"]
        self.assertEqual((op["state"], check["configured"], check["gpon_state"], check["onu_rx"], check["internet"]),
                         ("authorized", True, "LOS", None, "nao_verificada"))

    def test_occupied_id_and_duplicate_serial_are_refused(self):
        for changes in (dict(onu_id=48), dict(onu_id=52), dict(serial="INVP0000A002"), dict(serial="MSTC0000A003")):
            with self.assertRaises(ValueError):
                self.flow.draft(USER, dict(plan(), **changes))

    def test_id_taken_or_serial_registered_elsewhere_between_preview_and_execution(self):
        for line in (" onu 1 type HGU-MITRA/ASKY sn ABCD00000001\n", f" onu 9 type HGU-MITRA/ASKY sn {NEW}\n"):
            self.setUp()
            op = self.ready()
            channel = self.channel()
            port = 1 if "onu 1 " in line else 7  # o serial duplicado aparece em outra porta
            key = f"show running-config interface gpon-olt_1/8/{port}"
            channel.responses[key] = channel.responses[key].rstrip().removesuffix("!") + line + "!"
            done = self.flow.execute(self.admin, op["op_id"])
            self.assertEqual((done["state"], channel.sent), ("failed", []), done["result"])

    def test_pending_gone_before_approval_rejects(self):
        op = self.flow.draft(USER, plan())
        self.channel().responses["show gpon onu uncfg"] = "OnuIndex Sn State"
        with self.assertRaisesRegex(Conflict, "não aparece mais"):
            self.approve(op)
        self.assertEqual(self.flow.get(op["op_id"])["state"], "rejected")

    def test_disconnect_and_timeout_at_every_command_are_uncertain_and_never_retried(self):
        total = len(sum(writer.phases(plan()), []))
        for kind in ("disconnect", "timeout"):
            for position in range(1, total + 1):
                self.setUp()
                op = self.run_with({position: kind})
                sent = self.channel().sent
                self.assertEqual(len(sent), position, (kind, position))  # nada depois da falha
                if position < 3:  # antes do cadastro "onu ..."
                    self.assertEqual(op["state"], "failed", position)
                else:
                    self.assertEqual(op["state"], "uncertain", position)
                    with self.assertRaises(Conflict):
                        self.flow.execute(self.admin, op["op_id"])
                    self.assertNotIn(1, self.svc.inventory.available("amaro", "1/8/1"))

    def test_error_or_wrong_prompt_at_every_command_stops_immediately(self):
        total = len(sum(writer.phases(plan()), []))
        for kind in ("error", "prompt"):
            for position in range(1, total + 1):
                self.setUp()
                channel_prompt_is_config = kind == "prompt" and sum(writer.phases(plan()), [])[position - 1] in (
                    "configure terminal", "exit")
                if channel_prompt_is_config:
                    continue  # nesses comandos "(config)#" é o prompt correto
                op = self.run_with({position: kind})
                self.assertEqual(len(self.channel().sent), position, (kind, position))
                self.assertEqual(op["state"], "failed" if position < 3 else "partial", (kind, position))

    def test_silent_registration_failure_never_touches_the_onu_interface(self):
        op = self.run_with({3: "silent"})
        self.assertEqual(op["state"], "partial")
        self.assertFalse(any(c.startswith("interface gpon-onu_") for c in self.channel().sent))

    def test_existing_configuration_under_the_new_id_is_never_overwritten(self):
        op = self.ready()
        channel = self.channel()
        channel.responses["show running-config interface gpon-onu_1/8/1:1"] = (
            "interface gpon-onu_1/8/1:1\n tcont 1 profile SMARTOLT-1G-UP\n!")
        done = self.flow.execute(self.admin, op["op_id"])
        self.assertEqual(done["state"], "partial")
        self.assertFalse(any(c.startswith("interface gpon-onu_") for c in channel.sent))

    def test_reconcile_then_resolve_releases_the_block(self):
        op = self.run_with({8: "disconnect"})
        with self.assertRaisesRegex(Conflict, "reconciliação"):
            self.flow.resolve(self.admin, op["op_id"], "conferido no terminal")
        channel = self.channel()
        channel._lost = False  # nova sessão de leitura
        sent = list(channel.sent)
        checked = self.flow.check(USER, op["op_id"])
        self.assertTrue(checked["result"]["reconciliation"]["registered"])
        self.assertFalse(checked["result"]["reconciliation"]["configured"])
        self.assertEqual(channel.sent, sent)  # reconciliar só lê
        with self.assertRaises(Conflict):
            self.flow.draft(USER, plan())
        with self.assertRaises(ValueError):
            self.flow.resolve(self.admin, op["op_id"], "x")
        self.assertEqual(self.flow.resolve(self.admin, op["op_id"], "conferido no terminal")["state"], "resolved")

    def test_concurrency(self):
        self.flow.draft(USER, plan())
        with self.assertRaises(Conflict):
            self.flow.draft(self.admin, plan())                      # mesmo serial e ID
        with self.assertRaises(Conflict):
            self.flow.draft(self.admin, dict(plan(), onu_id=2))      # mesmo serial
        self.setUp()
        op = self.ready()
        with self.svc.scheduler.exclusive("amaro"):                  # coleta em andamento
            with self.assertRaises(Conflict):
                self.flow.execute(self.admin, op["op_id"])
        self.assertEqual(self.flow.get(op["op_id"])["state"], "approved")
        with self.svc.db.transaction(write=True) as tx:              # outra execução em aberto
            tx.execute("INSERT INTO provision_ops(op_id,olt_id,serial,pon,onu_id,state,plan,commands_hash,warnings,"
                       "actor,created_at,updated_at,expires_at) VALUES('f'||?,'amaro','ZZZZ00000001','1/8/2',5,"
                       "'executing','{}','x','[]','t','2026','2026',0)", "0" * 31)
        with self.assertRaisesRegex(Conflict, "outra autorização"):
            self.flow.execute(self.admin, op["op_id"])
        self.flow.recover()  # reinício do serviço: execução sem fim conhecido vira incerta
        with self.svc.db.transaction() as tx:
            row = tx.one("SELECT state FROM provision_ops WHERE op_id=?", "f" + "0" * 31)
        self.assertEqual(row["state"], "uncertain")

    def test_confirmation_requirements_and_expiry(self):
        op = self.flow.draft(USER, plan())
        for changes, text in ((dict(serial="TEST00000002"), "não correspondem"), (dict(commands_hash="0" * 64), "não correspondem"),
                              (dict(password="senha-errada-errada"), "Senha não confirmada")):
            with self.assertRaisesRegex(Conflict, text):
                self.approve(op, **changes)
        with self.assertRaisesRegex(Conflict, "Confirme a operação"):
            self.flow.execute(self.admin, op["op_id"])
        with mock.patch("premium.provisioning.time.time", return_value=10**10), self.assertRaises(Conflict):
            self.approve(op)
        self.assertEqual(self.flow.get(op["op_id"])["state"], "expired")

    def test_warnings_need_acknowledgement(self):
        op = self.flow.draft(USER, dict(plan(), vlan=908, user_vlan=20))
        self.assertTrue(op["warnings"])
        with self.assertRaisesRegex(Conflict, "avisos"):
            self.approve(op, accept_warnings=False)

    def test_audit_trail_is_detailed_and_free_of_secrets(self):
        op = self.run_with()
        steps = [e["step"] for e in op["events"]]
        for step in ("prévia", "confirmação administrativa", "conferência prévia", "comando 3",
                     "conferência do cadastro", "verificação final"):
            self.assertIn(step, steps)
        self.assertEqual([e["seq"] for e in op["events"]], list(range(1, len(steps) + 1)))
        everything = json.dumps([op, self.svc.db.audits()])
        for value in self.secret.values():
            self.assertNotIn(value, everything)

    def test_attest_internet_is_a_separate_human_record(self):
        op = self.run_with()
        done = self.flow.attest(self.admin, op["op_id"], "cliente abriu paginas na rede")
        self.assertEqual(done["result"]["verification"]["internet"], "nao_verificada")
        self.assertEqual(done["result"]["internet_attested"]["by"], "admin")

    def test_options_rank_by_real_usage_without_using_serial(self):
        options = self.flow.options("amaro", "1/8/1")
        self.assertEqual(options["models"][0]["name"], "HGU-MITRA/ASKY")
        self.assertEqual(options["models"][0]["on_port"], 2)
        self.assertEqual(options["models"][0]["combos"][0]["template"], "veip-v1")
        self.assertIn(1, options["ids"])
        self.assertNotIn(48, options["ids"])
        self.assertEqual({v["vlan"] for v in options["vlans"]}, {10, 908, 1107, 1108, 1109, 1110, 1111, 1112})
        self.assertNotIn("serial", json.dumps(options))


class Memory(FlowCases, Base):
    pass


class Guard(TestCase):
    def test_only_the_approved_onu_can_be_referenced(self):
        approved = plan()
        for command in sum(writer.phases(approved), []):
            writer.guard(command, approved)
        for command in (
                "write", "no onu 48", "reboot", "onu 48 type HGU-MITRA/ASKY sn TEST00000001",
                "onu 1 type HGU-MITRA/ASKY sn INVP0000A002", "interface gpon-onu_1/8/1:48",
                "interface gpon-onu_1/8/1:11", "interface gpon-olt_1/8/2", "interface vlan 10", "interface gei_1/19/1",
                "pon-onu-mng gpon-onu_1/8/1:48", "name x\nwrite", "name a;write", "show running-config | include x",
                "name $(x)", "", "x" * 201, "shutdown", "description a`b", "delete file", None):
            with self.subTest(command=command), self.assertRaises(writer.Refused):
                writer.guard(command, approved)

    def test_tampered_generator_sends_nothing(self):
        channel = SimulatedChannel()
        ports = {f"1/8/{i}" for i in range(1, 17)}
        for injected in ("write", "no onu 48", "interface gpon-onu_1/8/1:48"):
            commands = plans._render(plan())
            commands.insert(8, injected)
            with mock.patch("premium.zte.plans._render", return_value=commands), self.assertRaises(writer.Refused):
                writer.execute(channel, plan(), ports, lambda *a: None)
        self.assertEqual(channel.sent, [])

    def test_injection_in_every_text_field(self):
        svc = laboratory()
        for key in ("serial", "model", "name", "description", "upload", "download", "template", "pon"):
            for value in ("a\nwrite", "a;write", "a|b", "a b", "$(x)", "`x`", "a\x00", "é" * 3):
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    svc.provisioning.draft(USER, dict(plan(), **{key: value}))
        with svc.db.transaction() as tx:
            self.assertEqual(tx.one("SELECT COUNT(*) AS n FROM provision_ops")["n"], 0)

    def test_there_is_no_real_write_channel(self):
        self.assertFalse(hasattr(_Session, "send"))
        for command in sum(writer.phases(plan()), []):
            with self.assertRaises(PermissionError):
                allow(command)

        class Impostor(SimulatedChannel):
            pass

        for channel in (SimulatedOLT(), Impostor(), object()):
            with self.assertRaises(writer.Refused):
                writer.execute(channel, plan(), {"1/8/1"}, lambda *a: None)


class Production(Base):
    """Serviço como na implantação: simulated=False. A OLT é substituída por leituras sintéticas."""

    def make_service(self):
        lab = laboratory()
        svc = Service(lab.db, simulated=False)
        self.fake = SimulatedOLT()
        self.sessions = 0

        from contextlib import contextmanager

        @contextmanager
        def session(*args):
            self.sessions += 1
            yield self.fake

        svc.scheduler.load = lambda olt: (olt, "x", "y")
        patcher = mock.patch("premium.zte.session", session)
        patcher.start()
        self.addCleanup(patcher.stop)
        return svc

    def test_read_only_blocks_execution_after_full_approval(self):
        patcher = mock.patch("premium.writegate.AUTHORIZED", ("amaro", "TEST00000001", "1/8/1", 1))
        patcher.start()  # o equipamento do laboratório como autorizado, para chegar até a trava de leitura
        self.addCleanup(patcher.stop)
        op = self.ready()
        self.assertEqual(op["state"], "approved")
        self.assertFalse(op["executable"])
        reads = len(self.fake.commands)
        with self.assertRaisesRegex(Blocked, "READ_ONLY"):
            self.flow.execute(self.admin, op["op_id"])
        self.assertEqual(len(self.fake.commands), reads)
        for command in self.fake.commands:
            allow(command)  # só leituras do catálogo foram usadas
        with self.assertRaises(Blocked):
            self.flow.channel("amaro")
        self.assertEqual(self.flow.get(op["op_id"])["events"][-1]["outcome"], "bloqueada")

    def test_read_only_false_stops_the_application(self):
        with mock.patch.dict(os.environ, {"READ_ONLY": "false"}), self.assertRaises(RuntimeError):
            settings.database_url()

    def test_discover_is_one_read_and_rate_limited(self):
        self.fake.responses["show gpon onu uncfg"] = (
            "OnuIndex Sn State\ngpon-onu_1/8/2:1 ABCD00000009 unknown")
        before = self.svc.inventory.snapshot("amaro")
        self.assertEqual(self.svc.discover(USER, "amaro")["found"], 1)
        self.assertEqual(self.fake.commands, ["show gpon onu uncfg"])
        after = self.svc.inventory.snapshot("amaro")
        self.assertEqual(before["onus"], after["onus"])
        entry = after["pending"][0]
        self.assertEqual((entry["serial"], entry["shelf"], entry["slot"], entry["port"], entry["registered"]),
                         ("ABCD00000009", 1, 8, 2, False))
        self.assertTrue(entry["first_seen"] and entry["last_seen"])
        with self.assertRaisesRegex(Conflict, "um minuto"):
            self.svc.discover(USER, "amaro")


class Http(Base):
    def call(self, role, route, data=None, query=None):
        api, headers = self.api, self.headers[role]
        return api.handle("GET" if data is None else "POST", route, headers, "lab",
                          query, json.dumps(data).encode())

    def setUp(self):
        super().setUp()
        self.secret["viewer"] = account(self.svc, "viewer")["password"]
        self.api = Api(self.svc)
        self.headers = {}
        for role, password in self.secret.items():
            reply = self.api.handle("POST", "login", {"content-type": "application/json"}, "lab",
                                    body=json.dumps(dict(username=role, password=password)).encode())
            self.headers[role] = {"content-type": "application/json", "cookie": f"{COOKIE}={reply.cookie}",
                                  "x-csrf-token": reply.data["csrf"]}

    def test_roles(self):
        self.assertEqual(self.call("viewer", "draft", plan()).status, 403)
        self.assertEqual(self.call("viewer", "operations", query={}).status, 403)
        op = self.call("operator", "draft", plan())
        self.assertEqual(op.status, 200, op.data)
        oid = op.data["op_id"]
        confirm = dict(op_id=oid, serial=NEW, commands_hash=op.data["commands_hash"],
                       password=self.secret["operator"], accept_warnings=True)
        self.assertEqual(self.call("operator", "approve", confirm).status, 403)
        self.assertEqual(self.call("operator", "run_simulation", {"op_id": oid}).status, 403)
        self.assertEqual(self.call("admin", "approve", dict(confirm, password=self.secret["admin"])).status, 200)
        self.assertEqual(self.call("admin", "run_simulation", {"op_id": oid}).status, 409)  # sem liberação
        self.svc.release(oid, confirm["serial"])
        started = self.call("admin", "run_simulation", {"op_id": oid})
        self.assertEqual(started.status, 200, started.data)
        for _ in range(500):
            if self.svc.jobs.get(started.data["job_id"])["state"] != "running":
                break
            time.sleep(0.01)
        self.assertEqual(self.flow.get(oid)["state"], "authorized")
        self.assertEqual(self.call("admin", "draft", dict(plan(), extra=1)).status, 422)
        self.assertEqual(self.call("admin", "operation", query={"op_id": "../x"}).status, 422)
        self.assertEqual(len(self.call("operator", "operations", query={}).data), 1)

    def test_password_attempts_are_limited(self):
        op = self.flow.draft(USER, plan())
        codes = []
        for _ in range(6):
            confirm = dict(op_id=op["op_id"], serial=NEW, commands_hash=op["commands_hash"],
                           password="errada-errada-errada", accept_warnings=True)
            codes.append(self.call("admin", "approve", confirm).status)
        self.assertEqual(codes, [409] * 5 + [429])


_DSN = os.environ.get("PREMIUM_TEST_POSTGRES_URL")


@skipUnless(_DSN, "Defina PREMIUM_TEST_POSTGRES_URL para um banco descartável.")
class Postgres(FlowCases, Base):
    """Mesmos casos no PostgreSQL: travas, índices únicos parciais e transações reais."""

    def make_service(self):
        import psycopg
        from psycopg import sql
        from tests.test_db_pg import _validate_target
        _validate_target(_DSN)
        schema = "premium_prov_" + secrets.token_hex(10)
        admin = psycopg.connect(_DSN, autocommit=True, connect_timeout=5)
        self.addCleanup(admin.close)
        self.assertEqual(admin.execute("SELECT current_database()").fetchone(), ("premium_test",))
        admin.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        self.addCleanup(admin.execute, sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))
        return laboratory(_DSN + "?options=" + quote("-csearch_path=" + schema))

    def test_parallel_drafts_leave_exactly_one_open_operation(self):
        results = []

        def attempt(user):
            try:
                self.flow.draft(user, plan())
                results.append("ok")
            except (Conflict, DatabaseError):
                results.append("recusado")

        threads = [threading.Thread(target=attempt, args=(dict(username=f"u{i}", role="operator"),)) for i in range(6)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(30)
        self.assertEqual(sorted(results), ["ok"] + ["recusado"] * 5)
