import json
import threading
import time
from unittest import TestCase, mock

from premium.api import Api, COOKIE
from premium.db import Conflict
from premium.provisioning import Blocked
from premium.service import Service
from premium.zte import plans, replacer, writer
from premium.zte.simulator import SimulatedChannel

from tests import test_provisioning as base
from tests.helpers import account, maintenance_lab

PORTS = {f"1/8/{n}" for n in range(1, 17)}
ADMIN = dict(username="admin", role="admin")
TARGET = "TEST00000007"


def wait(flow, job):
    for _ in range(500):
        job = flow.jobs.get(job["job_id"])
        if job["state"] != "running":
            return job
        time.sleep(0.01)
    raise AssertionError("a tarefa não terminou")


class Flow(base.Base):
    def setUp(self):
        super().setUp()
        self.lab()

    def lab(self):
        self.flow = self.svc.replacement
        self.target = maintenance_lab(self.svc)
        self.channel = self.svc.provisioning.channel("amaro")
        maintenance_lab(self.svc, "TEST00000008", "1/8/2", 8, "vizinha.lab")

    def confirm(self, op, **changes):
        """Os dados que o navegador envia para executar ou retomar."""
        data = dict(op_id=op["op_id"], serial=op["serial"], commands_hash=op["commands_hash"],
                    password=self.secret["admin"])
        return dict(data, **changes)

    def run_op(self, faults=None, op=None):
        op = op or self.flow.prepare(ADMIN, self.target)
        self.channel.faults, self.channel._lost, self.channel._mode = dict(faults or {}), False, "ZXAN#"
        self.channel.sent.clear()
        return self.flow.run(ADMIN, self.confirm(op), "lab")

    def prepare(self, kind, **extra):
        return self.flow.prepare(ADMIN, dict(self.target, kind=kind, **extra))

    def configuration(self):
        return {k: v for k, v in self.channel.responses.items() if "running-config" in k or "running config" in k}

    def neighbor(self):
        return (self.channel.responses["show running-config interface gpon-onu_1/8/2:8"],
                self.channel.responses["show onu running config gpon-onu_1/8/2:8"])


class Cases:
    def test_backup_commands_and_full_cycle_restore_the_original(self):
        op = self.flow.prepare(ADMIN, self.target)
        self.assertEqual(op["commands"]["deprovision"],
                         ["configure terminal", "interface gpon-olt_1/8/2", "no onu 7", "exit", "end"])
        self.assertEqual(op["backup"]["registration"], f"onu 7 type HGU-MITRA/ASKY sn {TARGET}")
        self.assertEqual(len(op["backup"]["interface"]) + len(op["backup"]["omci"]), 8)
        before, neighbor = replacer.observe(self.channel, op["backup"], PORTS), self.neighbor()
        done = self.run_op(op=self.confirm(op))
        self.assertEqual(done["state"], "completed", done["result"])
        self.assertEqual(replacer.observe(self.channel, op["backup"], PORTS), before)
        self.assertEqual(self.neighbor(), neighbor)
        self.assertEqual(sum(c.startswith("no ") for c in self.channel.sent), 1)
        self.assertNotIn("write", self.channel.sent)
        self.assertEqual(done["result"]["verification"]["internet"], "nao_verificada")
        self.assertEqual(self.flow.check(ADMIN, op["op_id"])["result"]["reconciliation"]["situation"], "original")
        events = json.dumps(done["events"]) + json.dumps(self.svc.db.audits())
        self.assertNotIn(self.secret["admin"], events)

    def test_every_template_can_be_captured_and_restored(self):
        for template, oid in zip(plans.TEMPLATES, (21, 22, 23)):
            serial, index = f"TEST000000{oid}", f"1/8/3:{oid}"
            commands = plans._render(dict(base.plan(), pon="1/8/3", onu_id=oid, serial=serial, template=template,
                                          name="Nome Com Espacos"))
            first = commands.index(f"interface gpon-onu_{index}") + 1
            second = commands.index(f"pon-onu-mng gpon-onu_{index}") + 1
            self.channel.install("1/8/3", oid, serial, commands[first:commands.index("exit", first)], commands[second:-2])
            backup = replacer.capture(self.channel, "1/8/3", oid, serial, PORTS)
            self.channel.sent.clear()
            replacer.execute(self.channel, backup, PORTS, lambda *a: None)
            self.assertEqual(replacer.capture(self.channel, "1/8/3", oid, serial, PORTS), backup)

    def test_anything_outside_the_template_means_no_backup(self):
        key = "show running-config interface gpon-onu_1/8/2:7"
        original = self.channel.responses[key]
        for extra in (" comando-desconhecido 1", " qualquer linha nova"):
            self.channel.responses[key] = original.replace("\n!", f"\n{extra}\n!")
            with self.assertRaisesRegex(Conflict, "Restauração integral|Leitura incompleta"):
                self.flow.prepare(ADMIN, self.target)
        self.channel.responses[key] = original
        self.assertEqual(self.flow.listing(), [])

    def test_serial_and_id_must_match_and_only_one_equipment_at_a_time(self):
        for wrong in (dict(onu_id=8), dict(serial="TEST00000008"), dict(pon="1/8/3"), dict(onu_id="7")):
            with self.assertRaises((Conflict, ValueError)):
                self.flow.prepare(ADMIN, dict(self.target, **wrong))
        op = self.flow.prepare(ADMIN, self.target)
        with self.assertRaisesRegex(Conflict, "em aberto"):
            self.flow.prepare(dict(username="outro", role="admin"), self.target)
        other = self.flow.prepare(ADMIN, dict(self.target, serial="TEST00000008", onu_id=8))
        self.assertEqual(other["state"], "preview")  # outra ONU não fica bloqueada
        for changes in (dict(serial="TEST00000008"), dict(commands_hash="0" * 64),
                        dict(password="errada-errada-0000")):
            with self.assertRaises(Conflict):
                self.flow.run(ADMIN, self.confirm(op, **changes), "lab")
        self.assertEqual(self.flow.get(op["op_id"])["state"], "preview")
        self.assertEqual(self.channel.sent, [])

    def test_removal_is_definitive_and_the_onu_can_be_authorized_as_new(self):
        neighbor = self.neighbor()
        self.channel.commands.clear()
        op = self.prepare("remove")
        self.assertEqual(len(self.channel.commands), 1)  # só o cadastro da porta, para validar serial e ID
        self.assertEqual((op["backup"]["interface"], op["backup"]["omci"]), ([], []))
        done = self.run_op(op=op)
        self.assertEqual(done["state"], "completed", done["result"])
        self.assertEqual(self.channel.sent, ["configure terminal", "interface gpon-olt_1/8/2", "no onu 7",
                                             "exit", "end"])
        self.assertEqual(self.neighbor(), neighbor)
        snapshot = self.svc.inventory.snapshot("amaro")
        self.assertNotIn(TARGET, [o["serial"] for o in snapshot["onus"]])
        self.assertIn(TARGET, [p["serial"] for p in snapshot["pending"]])
        self.assertFalse(any(x["restorable"] for x in self.flow.listing()))
        with self.assertRaisesRegex(Conflict, "não tem backup"):
            self.prepare("restore", source=done["op_id"])
        draft = self.svc.provisioning.draft(ADMIN, dict(base.plan(), pon="1/8/2", onu_id=7, serial=TARGET))
        self.assertEqual(draft["state"], "preview")

    def test_a_failed_removal_leaves_nothing_pending(self):
        for fault, number, gone in (("disconnect", 1, False), ("error", 3, False), ("disconnect", 4, True)):
            with self.subTest(fault=fault, number=number):
                self.svc = self.make_service()
                self.secret = {r: account(self.svc, r)["password"] for r in ("admin", "operator")}
                self.lab()
                op = self.prepare("remove")
                original = self.svc.provisioning._reader

                def fresh(olt, **kwargs):  # a conferência depois da falha abre outra sessão
                    self.channel._lost = False
                    return original(olt, **kwargs)

                with mock.patch.object(self.svc.provisioning, "_reader", fresh):
                    done = self.run_op({number: fault}, op=op)
                self.assertEqual(done["state"], "completed" if gone else "failed", done["result"])
                listed = [o["serial"] for o in self.svc.inventory.snapshot("amaro")["onus"]]
                self.assertEqual(TARGET in listed, not gone)

    def test_rename_and_reboot_read_only_what_they_use(self):
        for kind, extra in (("rename", dict(params=dict(name="novo.nome"))), ("reboot", {})):
            with self.subTest(kind=kind):
                self.channel.commands.clear()
                op = self.prepare(kind, **extra)
                self.assertEqual(len(self.channel.commands), 2, self.channel.commands)
                self.assertTrue(op["backup"]["light"])
                done = self.run_op(op=op)
                self.assertEqual(done["state"], "completed", done["result"])
                self.assertNotIn("show onu running config gpon-onu_1/8/2:7", self.channel.commands)
                self.assertFalse(any(x["restorable"] for x in self.flow.listing()))
        onu = next(o for o in self.svc.inventory.snapshot("amaro")["onus"] if o["serial"] == TARGET)
        self.assertEqual(onu["name"], "novo.nome")
        self.assertFalse(onu["optical_stale"])
        self.assertIsNotNone(onu["optical_at"])

    def test_rename_speed_and_reboot_touch_only_the_selected_onu(self):
        neighbor = self.neighbor()
        renamed = self.run_op(op=self.prepare("rename", params=dict(name="Casa  Nova", description="")))
        self.assertEqual(renamed["state"], "completed", renamed["result"])
        self.assertEqual(self.channel.sent, ["configure terminal", "interface gpon-onu_1/8/2:7", "name Casa Nova",
                                             "exit", "end"])
        with self.assertRaises(ValueError):
            self.prepare("rename", params=dict(name="x;write"))
        with self.assertRaises(ValueError):
            self.prepare("speed", params=dict(upload="INEXISTENTE", download="SMARTOLT-1G-DOWN"))
        speed = self.run_op(op=self.prepare("speed", params=dict(upload="SMARTOLT-1G-UP",
                                                                  download="SMARTOLT-1G-DOWN")))
        self.assertEqual((speed["state"], self.channel.sent), ("completed", []))  # já estava assim
        with mock.patch.object(replacer.execute, "__kwdefaults__", dict(restore_only=False, sleep=lambda s: None)):
            rebooted = self.run_op(op=self.prepare("reboot"))
        self.assertEqual(rebooted["state"], "completed", rebooted["result"])
        self.assertEqual(self.channel.sent, ["configure terminal", "pon-onu-mng gpon-onu_1/8/2:7", "reboot", "end"])
        self.assertEqual(self.neighbor(), neighbor)

    def test_only_the_selected_port_and_onu_are_read_and_the_backup_is_reused(self):
        self.channel.commands.clear()
        first = self.prepare("reprovision")
        self.assertEqual(len(self.channel.commands), 5)
        self.assertTrue(all("1/8/2" in c for c in self.channel.commands), self.channel.commands)
        self.flow.cancel(ADMIN, first["op_id"])
        second = self.prepare("reprovision")
        self.assertEqual(second["backup"]["taken_at"], first["backup"]["taken_at"])
        self.assertIn("reaproveitado", second["events"][0]["outcome"])
        self.channel.commands.clear()
        self.assertEqual(self.run_op(op=second)["state"], "completed")
        self.assertTrue(all("1/8/2" in c for c in self.channel.commands if c != "show gpon onu uncfg"),
                        self.channel.commands)
        self.assertNotIn("show running-config", self.channel.commands)

    def test_wrapped_lines_of_a_flow_onu_are_rebuilt(self):
        long = "security-mgmt 998 state enable mode forward ingress-type lan protocol web https"
        raw = ("pon-onu-mng gpon-onu_1/8/2:7\n" + ("  " + long)[:80] + "\n" + ("  " + long)[80:]
               + "\n  wifi disable\n!")
        self.assertEqual(replacer.block(raw, "pon-onu-mng gpon-onu_1/8/2:7"), [long, "wifi disable"])

    def test_interrupted_authorization_can_be_resumed(self):
        flow = self.svc.provisioning
        draft = flow.draft(ADMIN, base.plan())
        flow.approve(ADMIN, dict(op_id=draft["op_id"], serial=draft["serial"], password=self.secret["admin"],
                                 commands_hash=draft["commands_hash"], accept_warnings=True), "lab")
        self.channel.faults = {8: "error"}  # depois do cadastro
        self.channel.sent.clear()
        stopped = flow.execute(ADMIN, draft["op_id"])
        self.assertEqual(stopped["state"], "partial", stopped["result"])
        pending = self.flow.get(self.flow.listing()[0]["op_id"])
        done = self.run_op(op=pending)
        self.assertEqual(done["state"], "completed", done["result"])
        self.assertFalse(any(c.startswith(("no onu", "onu ")) for c in self.channel.sent))
        self.assertEqual(flow.get(draft["op_id"])["state"], "authorized")

    def test_configuration_changed_after_confirmation_sends_nothing(self):
        op = self.flow.prepare(ADMIN, self.target)
        key = "show running-config interface gpon-onu_1/8/2:7"
        self.channel.responses[key] = self.channel.responses[key].replace("description none", "description outra")
        done = self.run_op(op=op)
        self.assertEqual((done["state"], self.channel.sent), ("failed", []))

    def test_disconnect_error_and_prompt_at_every_command_then_recovery(self):
        total = len(sum(replacer.commands(replacer.capture(self.channel, "1/8/2", 7, TARGET, PORTS)).values(), []))
        for fault in ("disconnect", "timeout", "error", "prompt"):
            for number in range(1, total + 1):
                self.svc = self.make_service()
                self.secret = {r: account(self.svc, r)["password"] for r in ("admin", "operator")}
                self.lab()
                neighbor = self.neighbor()
                done = self.run_op({number: fault})
                label = (fault, number, done["result"].get("message"))
                self.assertEqual(len(self.channel.sent), number, label)  # nada depois da falha
                self.assertIn(done["state"], ("failed", "partial", "uncertain"), label)
                self.assertEqual(self.neighbor(), neighbor, label)
                if done["state"] == "failed":
                    self.assertNotIn("no onu 7", self.channel.sent, label)
                    continue
                self.channel._lost = False
                self.flow.check(ADMIN, done["op_id"])
                again = self.flow.get(done["op_id"])
                self.assertIn(again["state"], ("partial", "uncertain"))
                restored = self.run_op(op=again)
                self.assertEqual(restored["state"], "completed", (label, restored["result"]))
                self.assertEqual(replacer.observe(self.channel, done["backup"], PORTS)["situation"], "original", label)
                self.assertNotIn("no onu 7", self.channel.sent, label)

    def test_silently_ignored_commands_are_detected_by_reading(self):
        done = self.run_op({3: "silent"})  # o no onu não foi aplicado
        self.assertEqual(done["state"], "failed")
        self.assertIn("não foi aplicada", done["result"]["message"])
        self.assertEqual(replacer.observe(self.channel, done["backup"], PORTS)["situation"], "original")

    def test_neighbor_change_during_operation_stops_everything(self):
        original = self.channel._apply

        def intruder(command):
            original(command)
            if command == "no onu 7":
                original("interface gpon-olt_1/8/2")
                original("no onu 8")

        self.channel._apply = intruder
        done = self.run_op()
        self.assertEqual(done["state"], "partial")
        self.assertIn("Outra ONU", done["result"]["message"])
        self.assertFalse(any(c.startswith("onu ") for c in self.channel.sent))

    def test_id_taken_by_another_device_blocks_restoration(self):
        done = self.run_op({4: "disconnect"})
        self.channel._lost = False
        self.channel.install("1/8/2", 7, "TEST00000099", [], [])
        self.flow.check(ADMIN, done["op_id"])
        again = self.run_op(op=self.flow.get(done["op_id"]))
        self.assertEqual((again["state"], self.channel.sent), ("partial", []))
        self.assertEqual(self.flow.resolve(ADMIN, done["op_id"], "tratado manualmente no terminal")["state"], "resolved")

    def test_restart_turns_running_into_uncertain(self):
        op = self.flow.prepare(ADMIN, self.target)
        self.flow._state(op["op_id"], "preview", "executing")
        self.flow.recover()
        self.assertEqual(self.flow.get(op["op_id"])["state"], "uncertain")


class Memory(Cases, Flow):
    pass


class Background(TestCase):
    def setUp(self):
        self.svc = base.laboratory()
        self.target = maintenance_lab(self.svc)
        self.flow = self.svc.replacement
        self.channel = self.svc.provisioning.channel("amaro")

    def test_progress_and_no_duplicate_reads(self):
        gate, original = threading.Event(), self.channel.read

        def slow(command):
            gate.wait(5)
            return original(command)

        self.channel.read = slow
        first = self.flow.start_prepare(ADMIN, self.target)
        again = self.flow.start_prepare(ADMIN, self.target)
        self.assertEqual((first["state"], again["job_id"]), ("running", first["job_id"]))
        self.assertEqual([j["job_id"] for j in self.flow.jobs.active()], [first["job_id"]])
        with self.assertRaisesRegex(Conflict, "em andamento"):
            self.flow.start_prepare(dict(username="outro", role="admin"), self.target)
        gate.set()
        done = wait(self.flow, first)
        self.assertEqual((done["state"], done["done"], done["total"]), ("done", done["total"], done["total"]))
        self.assertEqual(len(self.flow.listing()), 1)

    def test_waits_for_the_collection_instead_of_refusing(self):
        self.svc.scheduler.active.add("amaro")
        job = self.flow.start_prepare(ADMIN, self.target)
        time.sleep(0.3)
        status = self.flow.jobs.get(job["job_id"])
        self.assertEqual((status["state"], status["done"]), ("running", 0))
        self.assertIn("coleta", status["step"])
        self.svc.scheduler.active.discard("amaro")
        self.assertEqual(wait(self.flow, job)["state"], "done")

    def test_failures_are_reported_and_unexpected_ones_hide_details(self):
        def broken(command):
            raise RuntimeError("valor-sensivel")

        self.channel.read = broken
        failed = wait(self.flow, self.flow.start_prepare(ADMIN, self.target))
        self.assertEqual(failed["state"], "failed")
        self.assertNotIn("valor-sensivel", json.dumps(failed))
        with self.assertRaisesRegex(ValueError, "nada foi alterado"):
            self.flow.jobs.get("0" * 32)

    def test_password_is_checked_before_the_background_read(self):
        secret = account(self.svc, "admin")["password"]
        op = self.flow.prepare(ADMIN, self.target)
        data = dict(op_id=op["op_id"], serial=TARGET, commands_hash=op["commands_hash"], password="errada-errada-0000")
        with self.assertRaisesRegex(Conflict, "Senha"):
            self.flow.start_run(ADMIN, data, "lab")
        self.assertEqual(self.flow.jobs.active(), [])
        job = wait(self.flow, self.flow.start_run(ADMIN, dict(data, password=secret), "lab"))
        self.assertEqual((job["state"], self.flow.get(op["op_id"])["state"]), ("done", "completed"), job)


class Guard(TestCase):
    def test_closed_list_per_phase(self):
        lab = base.laboratory()
        maintenance_lab(lab)
        backup = replacer.capture(lab.provisioning.channel("amaro"), "1/8/2", 7, TARGET, PORTS)
        for phase, commands in replacer.commands(backup).items():
            for command in commands:
                replacer.guard(command, backup, phase)
        for command in ("no onu 8", "no onu 7 ", "no interface gpon-olt_1/8/2", "write", "reboot",
                        "interface gpon-olt_1/8/1", "interface gpon-onu_1/8/2:8", "no onu 7\nwrite"):
            for phase in replacer.PHASES:
                with self.assertRaises(writer.Refused):
                    replacer.guard(command, backup, phase)
        for phase in ("register", "service"):
            with self.assertRaises(writer.Refused):
                replacer.guard("no onu 7", backup, phase)
        with self.assertRaises(writer.Refused):
            replacer.execute(object(), backup, PORTS, print)


class Production(TestCase):
    """Serviço de produção em modo somente leitura: backup sim, escrita nunca."""

    def test_read_only_mode_prepares_but_never_writes(self):
        lab = base.laboratory()
        target = maintenance_lab(lab)
        fake = lab.provisioning.channel("amaro")
        svc = Service(lab.db, simulated=False)
        secret = account(svc, "admin")["password"]

        from contextlib import contextmanager

        @contextmanager
        def session(*args):
            yield fake

        with mock.patch("premium.zte.session", session), mock.patch.object(
                svc.scheduler, "load", return_value=({}, "", "")), mock.patch.dict("os.environ", {"READ_ONLY": "true"}):
            fake.sent.clear()
            op = svc.replacement.prepare(ADMIN, target)
            with self.assertRaisesRegex(Blocked, "READ_ONLY"):
                svc.replacement.run(ADMIN, dict(op_id=op["op_id"], serial=TARGET, password=secret,
                                                commands_hash=op["commands_hash"]), "lab")
        self.assertEqual(fake.sent, [])
        self.assertTrue(all(c.startswith("show ") for c in fake.commands))
        self.assertFalse(op["executable"])


class Http(TestCase):
    def test_only_admin_and_no_release_route(self):
        svc = base.laboratory()
        target = maintenance_lab(svc)
        api, headers = Api(svc), {}
        for role in ("admin", "operator"):
            secret = account(svc, role)["password"]
            reply = api.handle("POST", "login", {"content-type": "application/json"}, "lab",
                               body=json.dumps(dict(username=role, password=secret)).encode())
            headers[role] = {"content-type": "application/json", "cookie": f"{COOKIE}={reply.cookie}",
                             "x-csrf-token": reply.data["csrf"]}
        body = json.dumps(dict(target, kind="reprovision", params={}, source="")).encode()
        self.assertEqual(api.handle("POST", "replace_start", headers["operator"], "lab", body=body).status, 403)
        self.assertEqual(api.handle("GET", "replacements", headers["operator"], "lab").status, 403)
        self.assertEqual(api.handle("GET", "replacement_jobs", headers["operator"], "lab").status, 403)
        started = api.handle("POST", "replace_start", headers["admin"], "lab", body=body)
        self.assertEqual(started.status, 200, started.data)
        job = wait(svc.replacement, started.data)
        self.assertEqual(job["state"], "done", job)
        status = api.handle("GET", "replacement_job", headers["admin"], "lab", {"job_id": job["job_id"]})
        self.assertEqual(status.data["op_id"], job["op_id"])
        self.assertEqual(api.handle("POST", "release", headers["admin"], "lab", body=b"{}").status, 404)
        self.assertEqual(api.handle("POST", "replace_release", headers["admin"], "lab", body=b"{}").status, 404)


@base.skipUnless(base._DSN, "PostgreSQL isolado não configurado")
class Postgres(Cases, Flow):
    make_service = base.Postgres.make_service


@base.skipUnless(base._DSN, "PostgreSQL isolado não configurado")
class PostgresBackground(Background):
    """A tarefa grava de outra thread; repetir o pedido consulta o banco real."""

    def setUp(self):
        self.svc = base.Postgres.make_service(self)
        self.target = maintenance_lab(self.svc)
        self.flow = self.svc.replacement
        self.channel = self.svc.provisioning.channel("amaro")
