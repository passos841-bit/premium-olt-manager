"""Canal de escrita controlada contra uma C300 de mentira em PTY. Nunca há rede nem SSH."""
import json
import os
import re
import sys
import tempfile
import time
import types
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import TestCase, mock

import pexpect

from premium import fingerprint, settings, writegate
from premium.db import Conflict
from premium.provisioning import Blocked
from premium.service import Service
from premium.zte import channel, replacer, simulator, writer

from tests.helpers import account, laboratory, maintenance_lab, plan
from tests.test_zte_driver import _fake_keys

ROOT = Path(__file__).resolve().parents[1]
ADMIN = dict(username="admin", role="admin")
TARGET = "TEST00000007"
PORTS = {f"1/8/{n}" for n in range(1, 17)}
SPAWN = pexpect.spawn  # o original, antes de qualquer substituição
LAB = ("amaro", TARGET, "1/8/2", 7)


def window(minutes=60):
    return (datetime.now(timezone.utc) + timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M:%SZ")


def opened(olt, serial, pon, onu_id, **extra):
    """Ambiente de uma janela de escrita para o alvo dado."""
    return dict(dict(READ_ONLY="false", PREMIUM_WRITE_TARGET=f"{olt},{serial},{pon},{onu_id}",
                     PREMIUM_WRITE_UNTIL=window()), **extra)


@contextmanager
def authorized(olt, serial, pon, onu_id):
    with mock.patch.object(writegate, "AUTHORIZED", (olt, serial, pon, onu_id)), \
            mock.patch.dict(os.environ, opened(olt, serial, pon, onu_id)):
        yield


NO_PACE = types.SimpleNamespace(sleep=lambda s: None, monotonic=time.monotonic)


class Gate(TestCase):
    REAL = writegate.AUTHORIZED

    def grant(self, olt="amaro", serial="MSTC0000A001", pon="1/8/16", onu_id=7):
        return channel.Grant(olt, serial, pon, onu_id, frozenset({"configure terminal"}))

    def refused(self, env, grant=None):
        with mock.patch.dict(os.environ, env, clear=True), mock.patch("premium.zte.driver.pexpect.spawn") as ssh:
            with self.assertRaises(channel.Closed):
                channel.ControlledChannel({}, "x", "y", grant or self.grant())
            ssh.assert_not_called()

    def test_the_authorized_equipment_is_the_test_onu(self):
        self.assertEqual(self.REAL, ("amaro", "MSTC0000A001", "1/8/16", 7))

    def test_closed_unless_read_only_is_exactly_false(self):
        for value in ("true", "TRUE", "", "0", "no", "off", None):
            env = opened(*self.REAL)
            del env["READ_ONLY"]
            if value is not None:
                env["READ_ONLY"] = value
            self.refused(env)

    def test_environment_cannot_choose_another_equipment(self):
        for other in (("amaro", "MSTC0000A005", "1/8/16", 4), ("amaro", "MSTC0000A001", "1/8/16", 4),
                      ("amaro", "MSTC0000A001", "1/8/15", 7), ("outra", "MSTC0000A001", "1/8/16", 7)):
            env = opened(*other)
            self.refused(env, self.grant(*other))
            self.refused(opened(*self.REAL), self.grant(*other))
            with mock.patch.dict(os.environ, env, clear=True), self.assertRaisesRegex(RuntimeError, "READ_ONLY"):
                settings.database_url()

    def test_window_is_mandatory_limited_and_expires(self):
        for until in ("", "amanhã", window(minutes=-1), window(minutes=5 * 60)):
            self.refused(opened(*self.REAL, PREMIUM_WRITE_UNTIL=until))
        for until, starts in ((window(), True), (window(minutes=-1), True), (window(minutes=5 * 60), False),
                              ("", False)):
            with mock.patch.dict(os.environ, opened(*self.REAL, PREMIUM_WRITE_UNTIL=until,
                                                    PREMIUM_SQLITE=":memory:"), clear=True):
                if starts:
                    self.assertEqual(settings.database_url(), ":memory:")
                else:
                    with self.assertRaises(RuntimeError):
                        settings.database_url()

    def test_read_only_false_alone_is_not_enough(self):
        with mock.patch.dict(os.environ, {"READ_ONLY": "false"}, clear=True):
            self.assertFalse(writegate.is_open())
            with self.assertRaisesRegex(RuntimeError, "READ_ONLY"):
                settings.database_url()

    def test_no_grant_no_channel(self):
        with mock.patch.dict(os.environ, opened(*self.REAL), clear=True), self.assertRaises(channel.Closed):
            channel.ControlledChannel({}, "x", "y", None)

    def test_context_never_leaves_the_target(self):
        """Mesmo com a lista de comandos adulterada, outra porta ou ONU é recusada."""
        line = object.__new__(channel.ControlledChannel)
        line.grant = self.grant()

        def walk(commands):
            line._context = None
            for command in commands:
                line._context = line._next_context(command)

        walk(["configure terminal", "interface gpon-olt_1/8/16", "no onu 7",
              "onu 7 type HGU-MITRA/ASKY sn MSTC0000A001", "exit", "interface gpon-onu_1/8/16:7", "name x", "exit",
              "pon-onu-mng gpon-onu_1/8/16:7", "switchport-bind switch_0/1 veip 1", "exit", "end"])
        inside_port = ["configure terminal", "interface gpon-olt_1/8/16"]
        inside_onu = ["configure terminal", "interface gpon-onu_1/8/16:7"]
        for bad in (["configure terminal", "interface gpon-olt_1/8/2"],
                    ["configure terminal", "interface gpon-onu_1/8/16:4"],
                    ["configure terminal", "pon-onu-mng gpon-onu_1/8/16:70"],
                    ["configure terminal", "no onu 7"], ["configure terminal", "name x"],
                    inside_port + ["no onu 4"], inside_port + ["name x"], inside_port + ["shutdown"],
                    inside_port + ["onu 7 type A sn MSTC0000A005"], inside_port + ["onu 4 type A sn MSTC0000A001"],
                    inside_port + ["interface gpon-olt_1/8/1"], inside_onu + ["no onu 7"],
                    inside_onu + ["interface gpon-onu_1/8/16:4"], inside_onu + ["shutdown"],
                    ["interface gpon-olt_1/8/16"], ["write"]):
            with self.assertRaises(channel.Closed, msg=bad):
                walk(bad)


class Wire(TestCase):
    """Serviço de produção (simulated=False), canal controlado real e CLI de mentira."""

    def setUp(self):
        cheap = mock.patch("premium.auth._hash", lambda password, salt: f"scrypt$1${salt}${password[::-1]}")
        self.lab = laboratory()
        self.target = maintenance_lab(self.lab)
        maintenance_lab(self.lab, "TEST00000008", "1/8/2", 8, "vizinha.lab")
        simulated = self.lab.provisioning.channel("amaro")
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.state = Path(folder.name) / "olt.json"
        self.save(dict(responses=simulated.responses, defaults=dict(interface=[], omci=[]), faults={}, received=[]))
        keys = Path(folder.name) / "known_hosts"
        device = dict(host="192.0.2.1", username="test", timeout=2, driver="zte-c300", ssh_port=22,
                      legacy=True, enabled=True, known_hosts=keys, fingerprint=_fake_keys(keys))
        self.svc = Service(self.lab.db, simulated=False)
        self.sessions = 0

        def fake(command, args, **options):
            self.assertEqual(command, "/usr/bin/ssh")
            self.sessions += 1
            options["env"] = dict(options["env"], PYTHONPATH=str(ROOT))
            return SPAWN(sys.executable, ["-u", "-m", "tests.fake_c300", str(self.state)], cwd=str(ROOT), **options)

        for patcher in (mock.patch.object(writegate, "AUTHORIZED", LAB),
                        mock.patch.dict(os.environ, opened(*LAB)),
                        mock.patch("premium.zte.driver.pexpect.spawn", fake),
                        mock.patch("premium.zte.driver.time", NO_PACE),
                        mock.patch("premium.zte.channel.time", NO_PACE),
                        mock.patch.object(self.svc.scheduler, "load", return_value=(device, "senha-a", "senha-b"))):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.secret = account(self.svc, "admin")["password"]

    def save(self, data):
        self.state.write_text(json.dumps(data))

    def fake_state(self):
        return json.loads(self.state.read_text())

    def set(self, **values):
        data = self.fake_state()
        data.update(values)
        self.save(data)

    def ids(self, pon="1/8/2"):
        text = self.fake_state()["responses"][f"show running-config interface gpon-olt_{pon}"]
        return sorted(int(x.split()[1]) for x in text.splitlines() if x.strip().startswith("onu "))

    # reprovisionamento
    def confirm(self, op):
        flow = self.svc.replacement
        return flow.approve(ADMIN, dict(op_id=op["op_id"], serial=op["serial"], onu_id=op["onu_id"],
                                        commands_hash=op["commands_hash"], password=self.secret,
                                        accept_outage=True), "lab")

    def approved(self):
        return self.confirm(self.svc.replacement.prepare(ADMIN, self.target))

    def replace(self, op=None):
        op = op or self.approved()
        self.svc.release(op["op_id"], op["serial"])
        return self.svc.replacement.execute(ADMIN, op["op_id"])

    def test_full_reprovisioning_over_the_real_channel(self):
        before = self.ids()
        done = self.replace()
        self.assertEqual(done["state"], "completed", done["result"])
        self.assertEqual(self.ids(), before)
        sent = self.fake_state()["received"]
        self.assertEqual(sent, sum(replacer.commands(done["backup"]).values(), []))
        self.assertEqual(sum(c.startswith("no ") for c in sent), 1)
        self.assertNotIn("write", sent)

    def test_without_release_nothing_is_sent(self):
        op = self.approved()
        with self.assertRaisesRegex(Conflict, "Sem liberação"):
            self.svc.replacement.execute(ADMIN, op["op_id"])
        self.assertEqual(self.fake_state()["received"], [])

    def test_read_only_blocks_even_with_release(self):
        op = self.approved()
        self.svc.release(op["op_id"], op["serial"])
        with mock.patch.dict(os.environ, {"READ_ONLY": "true"}), self.assertRaisesRegex(Blocked, "READ_ONLY"):
            self.svc.replacement.execute(ADMIN, op["op_id"])
        self.assertEqual(self.fake_state()["received"], [])

    def test_partial_failures_then_recovery_in_a_new_session(self):
        # no onu (3), exit (4), cadastro (8), dentro do serviço (14) e do OMCI (22)
        for fault, number in (("disconnect", 3), ("timeout", 4), ("error", 8), ("disconnect", 14),
                              ("prompt", 22), ("silent", 15)):
            with self.subTest(fault=fault, number=number):
                self.setUp()
                self.set(faults={number: fault})
                neighbor = [i for i in self.ids() if i != 7]
                done = self.replace()
                self.assertIn(done["state"], ("partial", "uncertain"), done["result"])
                if fault != "silent":
                    self.assertEqual(len(self.fake_state()["received"]), number)  # nada depois da falha
                self.assertEqual([i for i in self.ids() if i != 7], neighbor)
                self.set(faults={})
                restored = self.replace(self.confirm(self.svc.replacement.get(done["op_id"])))
                self.assertEqual(restored["state"], "completed", restored["result"])
                again = self.fake_state()["received"][number:]
                self.assertNotIn("no onu 7", again)

    def test_unknown_defaults_of_a_new_onu_are_tolerated_and_recorded(self):
        # Hipotéticos: os padrões reais da C300 ainda não foram observados.
        self.set(defaults=dict(interface=["name ONU-7", "padrao-hipotetico enable"], omci=["outro-padrao auto"]))
        done = self.replace()
        self.assertEqual(done["state"], "completed", done["result"])
        noted = [e["detail"] for e in done["events"] if e["outcome"] == "padrões do equipamento"]
        self.assertTrue(noted and "padrao-hipotetico" in noted[0], noted)
        self.assertEqual(self.svc.replacement.check(ADMIN, done["op_id"])["result"]["reconciliation"]["situation"],
                         "original")

    def test_default_that_carries_service_stops_before_overwriting(self):
        self.set(defaults=dict(interface=["gemport 9 tcont 9"], omci=[]))
        done = self.replace()
        self.assertEqual(done["state"], "partial", done["result"])
        self.assertFalse(any(c.startswith("interface gpon-onu_") for c in self.fake_state()["received"]))

    def test_unknown_line_before_removal_is_never_tolerated(self):
        op = self.approved()
        data = self.fake_state()
        key = "show running-config interface gpon-onu_1/8/2:7"
        data["responses"][key] = data["responses"][key].replace("\n!", "\n linha-nova x\n!")
        self.save(data)
        done = self.replace(op)
        self.assertEqual((done["state"], self.fake_state()["received"]), ("failed", []))

    def test_waits_for_the_onu_and_warns_when_it_does_not_come_back(self):
        op = self.approved()
        data = self.fake_state()
        state = "show gpon onu state gpon-olt_1/8/2"
        data["responses"]["estado"] = "offline"
        self.save(data)
        naps = []
        original = replacer.parsers.states

        def offline(raw, pon):
            result = original(raw, pon)
            if 7 in result and len(self.fake_state()["received"]) > 10:
                result[7]["state"] = "offline"
            return result

        self.svc.release(op["op_id"], op["serial"])
        with mock.patch.object(replacer.parsers, "states", offline), \
                mock.patch.object(replacer.execute, "__kwdefaults__", dict(restore_only=False, sleep=naps.append)):
            done = self.svc.replacement.execute(ADMIN, op["op_id"])
        self.assertIn(state, data["responses"])
        self.assertEqual(done["state"], "completed")
        self.assertEqual(len(naps), replacer.ONLINE_TRIES - 1)
        self.assertIn("ainda não voltou", done["result"]["message"])

    # autorização de ONU nova
    def authorize(self):
        flow = self.svc.provisioning
        op = flow.draft(ADMIN, plan())
        op = flow.approve(ADMIN, dict(op_id=op["op_id"], serial=op["serial"], commands_hash=op["commands_hash"],
                                      password=self.secret, accept_warnings=True), "lab")
        with authorized("amaro", "TEST00000001", "1/8/1", 1):
            self.svc.release(op["op_id"], op["serial"])
            return flow.execute(ADMIN, op["op_id"])

    def test_discovery_and_proof_that_the_others_did_not_change(self):
        done = self.replace()
        steps = [(e["step"], e["outcome"]) for e in done["events"]]
        self.assertLess(steps.index(("conferência da desautorização", "confirmada")),
                        steps.index(("descoberta", "ONU encontrada")))
        self.assertLess(steps.index(("descoberta", "ONU encontrada")),
                        steps.index(("conferência do cadastro", "confirmada")))
        self.assertEqual(done["result"]["preservation"]["others"], [])
        self.assertEqual(done["result"]["preservation"]["preserved"], len(self.ids()) + len(self.ids("1/8/1")) - 1)
        self.assertNotIn("fingerprint", done["result"])

    def test_not_discovered_or_on_another_port_stops_then_recovery_restores(self):
        pending = replacer.parsers.pending
        for answer, word in ((lambda raw: [], "não encontrada"),
                             (lambda raw: [dict(pon="1/8/3", serial=TARGET)], "porta diferente")):
            with self.subTest(word=word):
                self.setUp()
                op = self.approved()
                self.svc.release(op["op_id"], op["serial"])
                with mock.patch.object(replacer.parsers, "pending", answer), \
                        mock.patch.object(replacer.execute, "__kwdefaults__",
                                          dict(restore_only=False, sleep=lambda s: None)):
                    done = self.svc.replacement.execute(ADMIN, op["op_id"])
                self.assertEqual(done["state"], "partial", done["result"])
                self.assertIn(("descoberta", word), [(e["step"], e["outcome"]) for e in done["events"]])
                self.assertNotIn(7, self.ids())
                self.assertFalse(any(c.startswith("onu 7 ") for c in self.fake_state()["received"]))
                restored = self.replace(self.confirm(self.svc.replacement.get(done["op_id"])))
                self.assertEqual(restored["state"], "completed", restored["result"])
                self.assertEqual(restored["result"]["preservation"]["others"], [])

    def test_change_outside_the_target_keeps_the_operation_open(self):
        take, calls = fingerprint.take, []

        def disturbed(raw):
            calls.append(1)
            return take(raw if len(calls) == 1 else raw + "\nsnmp-server outra")

        op = self.approved()
        with mock.patch.object(fingerprint, "take", disturbed):
            done = self.replace(op)
        self.assertEqual(done["state"], "uncertain")
        self.assertEqual(done["result"]["preservation"]["others"], ["global"])
        self.assertIn("Não envie nada", done["result"]["message"])

    def test_only_the_authorized_equipment_can_be_released_or_written(self):
        neighbor = maintenance_lab(self.lab, "TEST00000009", "1/8/2", 9, "outra.lab")
        simulated = self.lab.provisioning.channel("amaro")
        data = self.fake_state()
        data["responses"] = simulated.responses
        self.save(data)
        other = self.confirm(self.svc.replacement.prepare(ADMIN, neighbor))
        with self.assertRaisesRegex(Conflict, "não autorizada"):
            self.svc.release(other["op_id"], other["serial"])
        with self.assertRaisesRegex(Blocked, "equipamento autorizado"):
            self.svc.replacement.execute(ADMIN, other["op_id"])
        self.assertFalse(self.svc.replacement.get(other["op_id"])["executable"])
        self.assertEqual(self.fake_state()["received"], [])
        with self.svc.db.transaction() as tx:
            actions = [r["action"] for r in tx.all("SELECT action FROM audit")]
        self.assertIn("maintenance.release_refused", actions)
        self.assertIn("maintenance.blocked", actions)

    def test_expired_window_blocks_even_with_release(self):
        op = self.approved()
        self.svc.release(op["op_id"], op["serial"])
        with mock.patch.dict(os.environ, {"PREMIUM_WRITE_UNTIL": window(minutes=-1)}), \
                self.assertRaisesRegex(Blocked, "READ_ONLY"):
            self.svc.replacement.execute(ADMIN, op["op_id"])
        self.assertEqual(self.fake_state()["received"], [])

    def test_startup_audits_the_window_and_drops_leftover_releases(self):
        self.svc.startup()
        op = self.approved()
        self.svc.release(op["op_id"], op["serial"])
        with mock.patch.dict(os.environ, {"READ_ONLY": "true"}):
            self.svc.startup()
            self.assertIsNone(self.svc.releases.until("replace", op))
        with self.svc.db.transaction() as tx:
            self.assertEqual(tx.one("SELECT COUNT(*) AS n FROM audit WHERE action='write.enabled'")["n"], 1)

    def test_every_other_onu_of_a_full_inventory_is_refused(self):
        rows = [("amaro", f"TEST{n:08d}", f"1/8/{n % 16 + 1}", n // 16 + 1) for n in range(1000, 1278)]
        self.assertEqual(len(rows), 278)
        self.assertEqual([r for r in rows if writegate.permitted(*r)], [])
        self.assertTrue(writegate.permitted(*LAB))

    # Exatamente como ficou na auditoria de produção (operação b2e7ad55…, comando 1).
    OBSERVED = "%Info 20272: Enter configuration commands, one per line. End with CTRL/Z."

    def test_observed_answer_is_accepted_only_for_configure_terminal(self):
        self.assertTrue(writer._accepted("configure terminal", self.OBSERVED))
        self.assertTrue(writer._accepted("configure terminal", simulator.CONFIG_BANNER))
        for command, output in (
                ("no onu 7", self.OBSERVED), ("interface gpon-olt_1/8/2", self.OBSERVED),
                ("configure terminal", self.OBSERVED.replace("20272", "20273")),
                ("configure terminal", self.OBSERVED.replace("%Info", "%Error")),
                ("configure terminal", self.OBSERVED.removeprefix("%Info 20272: ")),
                ("configure terminal", self.OBSERVED + "\n%Code 1: x"),
                ("configure terminal", "%Info 1: Configuration is locked by another user."),
                ("configure terminal", "Are you sure? [yes/no]")):
            self.assertFalse(writer._accepted(command, output), output)

    def test_real_answer_bytes_over_the_terminal(self):
        """Eco, CR LF e prompt como num terminal: o canal entrega só a mensagem e o prompt."""
        grant = channel.Grant("amaro", TARGET, "1/8/2", 7, frozenset({"configure terminal", "end"}))
        device, login, enable = self.svc.scheduler.load(None)
        with channel.open_channel(device, login, enable, grant) as line:
            self.assertEqual(line.send("configure terminal"), (simulator.CONFIG_BANNER, "ZXAN(config)#"))
            self.assertEqual(line.send("end"), ("", "ZXAN#"))

    def test_locked_configuration_still_stops_before_any_change(self):
        send = channel.ControlledChannel.send

        def locked(line, command):
            output, prompt = send(line, command)
            return ("%Info 1: Configuration is locked." if command == "configure terminal" else output), prompt

        with mock.patch.object(channel.ControlledChannel, "send", locked):
            done = self.replace()
        self.assertEqual((done["state"], self.fake_state()["received"]), ("failed", ["configure terminal"]))

    def test_omci_prompt_of_another_onu_stops_the_reprovisioning(self):
        answer = channel.ControlledChannel._answer
        for wrong in ("ZXAN(gpon-onu-mng)#", "ZXAN(gpon-onu-mng 1/8/2:8)#"):
            with self.subTest(prompt=wrong):
                self.setUp()

                def other(line, command):
                    output, prompt = answer(line, command)
                    return output, wrong if command.startswith("pon-onu-mng ") else prompt

                with mock.patch.object(channel.ControlledChannel, "_answer", other):
                    done = self.replace()
                self.assertEqual(done["state"], "partial", done["result"])
                self.assertTrue(self.fake_state()["received"][-1].startswith("pon-onu-mng "))
                restored = self.replace(self.confirm(self.svc.replacement.get(done["op_id"])))
                self.assertEqual(restored["state"], "completed", restored["result"])

    def quickly(self):
        waits = []
        patcher = mock.patch.object(replacer.execute, "__kwdefaults__", dict(restore_only=False, sleep=waits.append))
        patcher.start()
        self.addCleanup(patcher.stop)
        return waits

    def test_the_whole_manual_test_reproduced(self):
        """Pendência ausente no início, índice provisório, syncMib, potência N/A e saída sem salvar."""
        waits = self.quickly()
        self.set(delays=[3, 4])
        done = self.replace()
        self.assertEqual(done["state"], "completed", done["result"])
        self.assertEqual((done["result"]["verification"]["gpon_state"], done["result"]["verification"]["omcc"]),
                         ("working", "enable"))
        self.assertIsNotNone(done["result"]["verification"]["onu_rx"])
        self.assertEqual(len(waits), 3 + 4)  # esperou a pendência e a sincronização, sem falhar
        steps = [(e["step"], e["outcome"]) for e in done["events"]]
        self.assertLess(steps.index(("conferência do cadastro", "confirmada")),
                        steps.index(("sincronização OMCI", "concluída")))
        state = self.fake_state()
        self.assertEqual(state["closings"], ["yes"])
        self.assertNotIn("write", state["received"])
        self.assertIn("onu 7 type HGU-MITRA/ASKY sn " + TARGET, state["received"])  # ID 7, não o da pendência
        closing = [e["outcome"] for e in done["events"] if e["step"] == "sessão SSH"]
        self.assertEqual(closing, ["encerrada sem salvar (confirmação da OLT respondida com yes)"])
        self.assertEqual(done["result"]["preservation"]["others"], [])

    def test_bind_during_sync_reproduces_the_real_error_and_recovery_sends_only_it(self):
        """Operação d26ec6a3…: sem a espera, o comando 22 recebia o erro da C300."""
        self.quickly()
        self.set(delays=[0, 4])
        with mock.patch.object(replacer, "_wait_omci", lambda *a: None):
            done = self.replace()
        self.assertEqual(done["state"], "partial", done["result"])
        detail = next(e["detail"] for e in done["events"] if e["outcome"] == "resposta inesperada")
        self.assertIn("63865", detail)
        self.assertIn("comando 22", [e["step"] for e in done["events"] if e["outcome"] == "resposta inesperada"])
        sent = len(self.fake_state()["received"])
        data = self.fake_state()
        data["pending"][1] = 0  # quando o administrador retoma, a ONU já sincronizou
        self.save(data)
        restored = self.replace(self.confirm(self.svc.replacement.get(done["op_id"])))
        self.assertEqual(restored["state"], "completed", restored["result"])
        self.assertEqual(self.fake_state()["received"][sent:], [
            "configure terminal", "pon-onu-mng gpon-onu_1/8/2:7", "switchport-bind switch_0/1 veip 1",
            "exit", "end"])
        self.assertEqual(restored["result"]["preservation"]["others"], [])

    def test_service_lines_are_not_sent_while_the_onu_does_not_sync(self):
        self.quickly()
        self.set(delays=[0, 1000])
        done = self.replace()
        self.assertEqual(done["state"], "partial", done["result"])
        self.assertFalse(any(c.startswith("interface gpon-onu_") for c in self.fake_state()["received"]))
        self.assertIn("não sincronizou", done["result"]["message"])

    def test_any_other_logout_question_is_never_answered(self):
        unsaved = simulator.UNSAVED
        for question in ("Save configuration before logout? [yes/no]:", unsaved.replace("without saving", "and save"),
                         unsaved + " (y/n)", "Warning\n" + unsaved, "The configuration is changed."):
            with self.subTest(question=question):
                self.setUp()
                self.set(logout=question)
                done = self.replace()
                self.assertEqual(done["state"], "completed", done["result"])  # não vira falha
                self.assertEqual(self.fake_state()["closings"], [])
                self.assertIn("sem a resposta esperada", [e["outcome"] for e in done["events"]
                                                          if e["step"] == "sessão SSH"][0])

    def test_no_logout_dialogue_after_a_failure_or_inside_configuration(self):
        self.set(faults={8: "error"})
        done = self.replace()
        self.assertEqual(self.fake_state()["closings"], [])
        self.assertIn("sem responder nada", [e["outcome"] for e in done["events"] if e["step"] == "sessão SSH"][0])

    def test_recovery_restores_when_the_onu_is_slow_to_be_discovered(self):
        self.quickly()
        self.set(delays=[replacer.DISCOVERY_TRIES, 0])
        done = self.replace()
        self.assertEqual((done["state"], self.fake_state()["closings"]), ("partial", ["yes"]))
        self.assertEqual(self.replace(self.confirm(self.svc.replacement.get(done["op_id"])))["state"], "completed")

    def test_unexpected_answer_is_kept_for_diagnosis(self):
        self.set(faults={8: "error"})
        done = self.replace()
        detail = next(e["detail"] for e in done["events"] if e["outcome"] == "resposta inesperada")
        self.assertIn("Invalid input", detail)

    def test_new_onu_over_the_real_channel_keeps_a_port_backup(self):
        done = self.authorize()
        self.assertEqual(done["state"], "authorized", done["result"])
        self.assertEqual(done["result"]["backup"]["pon"], "1/8/1")
        self.assertNotIn("1", done["result"]["backup"]["registered"])  # o ID estava livre
        self.assertIn(1, self.ids("1/8/1"))
        self.assertEqual(self.fake_state()["received"], sum(writer.phases(plan()), []))

    def test_new_onu_with_defaults(self):
        self.set(defaults=dict(interface=["padrao-hipotetico enable"], omci=["outro-padrao auto"]))
        done = self.authorize()
        self.assertEqual(done["state"], "authorized", done["result"])

    def test_new_onu_failures(self):
        for fault, number, expected in (("disconnect", 1, "failed"), ("error", 1, "failed"),
                                        ("disconnect", 3, "uncertain"), ("error", 8, "partial"),
                                        ("timeout", 12, "uncertain")):
            with self.subTest(fault=fault, number=number):
                self.setUp()
                self.set(faults={number: fault})
                done = self.authorize()
                self.assertEqual(done["state"], expected, done["result"])
                self.assertEqual(len(self.fake_state()["received"]), number)

    def test_backup_failure_means_no_write(self):
        with mock.patch.object(self.svc.provisioning, "_backup_port", side_effect=ValueError("x")):
            done = self.authorize()
        self.assertEqual((done["state"], self.fake_state()["received"]), ("failed", []))

    # o canal em si
    def test_closed_list_single_removal_and_dead_after_failure(self):
        backup = self.svc.replacement.prepare(ADMIN, self.target)["backup"]
        commands = frozenset(sum(replacer.commands(backup).values(), []))
        grant = channel.Grant("amaro", TARGET, "1/8/2", 7, commands, removal=True)
        device, login, enable = self.svc.scheduler.load(None)
        with channel.open_channel(device, login, enable, grant) as line:
            for bad in ("write", "no onu 8", "reboot", "interface gpon-olt_1/8/1", "configure terminal\nwrite", None):
                with self.assertRaises(channel.Closed):
                    line.send(bad)
            line.broken = False
            for command in ("configure terminal", "interface gpon-olt_1/8/2", "no onu 7"):
                line.send(command)
            with self.assertRaisesRegex(channel.Closed, "uma vez"):
                line.send("no onu 7")
        self.assertEqual(self.fake_state()["received"].count("no onu 7"), 1)
        self.set(faults={len(self.fake_state()["received"]) + 1: "disconnect"})
        with channel.open_channel(device, login, enable, grant) as line:
            with self.assertRaises(Exception):
                line.send("configure terminal")
            for call in (lambda: line.send("configure terminal"), lambda: line.read("show card")):
                with self.assertRaisesRegex(channel.Closed, "interrompida"):
                    call()

    def test_one_release_across_both_flows(self):
        op = self.approved()
        self.svc.release(op["op_id"], op["serial"])
        flow = self.svc.provisioning
        other = flow.draft(ADMIN, plan())
        other = flow.approve(ADMIN, dict(op_id=other["op_id"], serial=other["serial"],
                                         commands_hash=other["commands_hash"], password=self.secret,
                                         accept_warnings=True), "lab")
        with authorized("amaro", "TEST00000001", "1/8/1", 1):
            self.svc.release(other["op_id"], other["serial"])
        with self.assertRaisesRegex(Conflict, "Sem liberação"):
            self.svc.replacement.execute(ADMIN, op["op_id"])


# Transcrição feita pelo administrador na C300 AMARO em 16/12/2026, sem alterações.
TRANSCRIPT = """ZXAN#configure terminal
%Info 20272: Enter configuration commands, one per line. End with CTRL/Z.
ZXAN(config)#interface gpon-olt_1/8/16
ZXAN(config-if)#exit
ZXAN(config)#interface gpon-onu_1/8/16:7
ZXAN(config-if)#exit
ZXAN(config)#pon-onu-mng gpon-onu_1/8/16:7
ZXAN(gpon-onu-mng 1/8/16:7)#exit
ZXAN(config)#end
ZXAN#"""
MNG = "ZXAN(gpon-onu-mng 1/8/16:7)#"


def exchanges():
    """(comando, saída, prompt seguinte) extraídos da transcrição."""
    found, lines = [], TRANSCRIPT.split("\n")
    for i, line in enumerate(lines):
        match = re.fullmatch(r"(ZXAN(?:\([^)]*\))?#)(.+)", line)
        if match:
            output = []
            for after in lines[i + 1:]:
                if after.startswith("ZXAN"):
                    found.append((match[2], "\n".join(output), re.match(r"ZXAN(?:\([^)]*\))?#", after)[0]))
                    break
                output.append(after)
    return found


class RealTranscript(TestCase):
    GRANT = ("amaro", "MSTC0000A001", "1/8/16", 7)

    def line(self, answers, size=None):
        """Canal real lendo os bytes dados, sem rede. `size` fragmenta a leitura."""
        commands = frozenset(c for c, _, _ in exchanges()) | {"end", "name copa.1"}
        with mock.patch.dict(os.environ, opened(*self.GRANT)):
            line = channel.ControlledChannel(dict(timeout=2), "a", "b", channel.Grant(*self.GRANT, commands))
        chunks = []
        for command, output, prompt in answers:
            raw = f"{command}\r\n" + (f"{output}\r\n" if output else "") + prompt
            step = size or len(raw)
            chunks += [raw[i:i + step] for i in range(0, len(raw), step)]
        line._term = mock.Mock()
        line._term.read_nonblocking.side_effect = chunks
        return line

    def test_transcript_has_every_transition(self):
        self.assertEqual([p for _, _, p in exchanges()], [
            "ZXAN(config)#", "ZXAN(config-if)#", "ZXAN(config)#", "ZXAN(config-if)#", "ZXAN(config)#",
            MNG, "ZXAN(config)#", "ZXAN#"])

    def test_parser_reads_the_transcript_whole_or_in_pieces(self):
        for size in (None, 1, 7, 23):
            with self.subTest(size=size), mock.patch.dict(os.environ, opened(*self.GRANT)), \
                    mock.patch("premium.zte.channel.time", NO_PACE):
                line = self.line(exchanges(), size)
                mode = "ZXAN#"
                for command, output, prompt in exchanges():
                    self.assertEqual(line.send(command), (output, prompt))
                    mode = writer.expected_prompt(command, "1/8/16", 7, mode)
                    self.assertEqual(prompt, mode, command)
                    self.assertTrue(writer._accepted(command, output), command)
                    self.assertFalse(line.broken)

    def test_any_other_prompt_stops_the_session_at_that_step(self):
        wrong = ("ZXAN(gpon-onu-mng)#", "ZXAN(gpon-onu-mng 1/8/16:4)#", "ZXAN(gpon-onu-mng 1/8/2:7)#",
                 "ZXAN(gpon-onu-mng1/8/16:7)#", "ZXAN(gpon-onu-mng 1/8/16:70)#", "ZXAN(config-if)#",
                 "ZXAN(config)#", "ZXAN#", "ZXAN(inesperado)#")
        real = exchanges()
        for step, (_, _, right) in enumerate(real):
            for prompt in wrong:
                if prompt == right:
                    continue
                with self.subTest(step=step, prompt=prompt), mock.patch.dict(os.environ, opened(*self.GRANT)), \
                        mock.patch("premium.zte.channel.time", NO_PACE):
                    answers = real[:step] + [(real[step][0], real[step][1], prompt)]
                    line, sent = self.line(answers), []
                    notes = []
                    plan = dict(pon="1/8/16", onu_id=7)
                    with self.assertRaises(writer.Aborted):
                        writer._send(line, plan, [c for c, _, _ in real], 1, lambda *a: notes.append(a),
                                     check=lambda c, p: None)
                    self.assertEqual(line.sent, [c for c, _, _ in real[:step + 1]])
                    self.assertTrue(line.broken)
                    self.assertIn(repr(prompt), notes[-1][2])
                    with self.assertRaisesRegex(channel.Closed, "interrompida"):
                        line.send("end")

    def test_unreadable_prompt_times_out_without_further_commands(self):
        with mock.patch.dict(os.environ, opened(*self.GRANT)), mock.patch("premium.zte.channel.time", NO_PACE):
            line = self.line([("configure terminal", "", "OUTRA>")])
            line._term.read_nonblocking.side_effect = [
                "configure terminal\r\nOUTRA>", pexpect.TIMEOUT("fim")]
            with self.assertRaises(pexpect.TIMEOUT):
                line.send("configure terminal")
            self.assertEqual((line.broken, line.sent), (True, ["configure terminal"]))


# Relatado pelo administrador no teste manual de 16/12/2026: comando, saída e prompt seguinte.
MANUAL = [
    ("configure terminal", "%Info 20272: Enter configuration commands, one per line. End with CTRL/Z.",
     "ZXAN(config)#"),
    ("interface gpon-olt_1/8/16", "", "ZXAN(config-if)#"),
    ("no onu 7", ".[Successful]", "ZXAN(config-if)#"),
    ("exit", "", "ZXAN(config)#"), ("end", "", "ZXAN#"),
    ("configure terminal", "%Info 20272: Enter configuration commands, one per line. End with CTRL/Z.",
     "ZXAN(config)#"),
    ("interface gpon-olt_1/8/16", "", "ZXAN(config-if)#"),
    ("onu 7 type HGU-MITRA/ASKY sn MSTC0000A001", ".[Successful]", "ZXAN(config-if)#"),
    ("exit", "", "ZXAN(config)#"), ("end", "", "ZXAN#"),
    ("configure terminal", "%Info 20272: Enter configuration commands, one per line. End with CTRL/Z.",
     "ZXAN(config)#"),
    ("interface gpon-onu_1/8/16:7", "", "ZXAN(config-if)#"),
    *[(c, "", "ZXAN(config-if)#") for c in (
        "name copa.1", "description none", "tcont 1 profile SMARTOLT-1G-UP", "gemport 1 tcont 1",
        "gemport 1 traffic-limit downstream SMARTOLT-1G-DOWN", "service-port 1 vport 1 user-vlan 10 vlan 10")],
    ("exit", "", "ZXAN(config)#"),
    ("pon-onu-mng gpon-onu_1/8/16:7", "", MNG),
    ("service internet gemport 1 vlan 10", "", MNG),
    ("switchport-bind switch_0/1 veip 1", "", MNG),
    ("exit", "", "ZXAN(config)#"), ("end", "", "ZXAN#"),
]


class ManualTranscript(RealTranscript):
    def test_the_real_command_sequence_is_accepted_byte_by_byte(self):
        commands = [c for c, _, _ in MANUAL]
        backup = dict(serial="MSTC0000A001", pon="1/8/16", onu_id=7, model="HGU-MITRA/ASKY",
                      registration="onu 7 type HGU-MITRA/ASKY sn MSTC0000A001",
                      interface=commands[12:18], omci=commands[20:22])
        self.assertEqual(sum(replacer.commands(backup).values(), []), commands)  # o painel envia o mesmo
        for size in (None, 1, 11):
            with self.subTest(size=size), mock.patch.dict(os.environ, opened(*self.GRANT)), \
                    mock.patch("premium.zte.channel.time", NO_PACE):
                line = self.line(MANUAL, size)
                line.grant = channel.Grant(*self.GRANT, frozenset(commands), removal=True)
                writer._send(line, backup, commands, 1, lambda *a: None, check=lambda c, b: None)
                self.assertEqual((line.sent, line.broken), (commands, False))

    def test_success_is_accepted_only_where_it_was_seen(self):
        for command in ("no onu 7", "onu 7 type HGU-MITRA/ASKY sn MSTC0000A001"):
            self.assertTrue(writer._accepted(command, ".[Successful]"))
            for output in ("", "[Successful]", ".[Successful]\n%Code 1: x", ".[Failed]", "%Code 1: x"):
                self.assertFalse(writer._accepted(command, output), (command, output))
        for command in ("name copa.1", "end", "interface gpon-olt_1/8/16", "switchport-bind switch_0/1 veip 1"):
            self.assertFalse(writer._accepted(command, ".[Successful]"), command)

    def test_real_discovery_answers(self):
        self.assertEqual(replacer.parsers.pending(simulator.NO_PENDING), [])
        raw = ("OnuIndex                 Sn                  State\n"
               "gpon-onu_1/8/16:1        MSTC0000A001        unknown")
        self.assertEqual(replacer.parsers.pending(raw), [dict(pon="1/8/16", serial="MSTC0000A001")])

    def logout(self, *chunks):
        with mock.patch.dict(os.environ, opened(*self.GRANT)), mock.patch("premium.zte.channel.time", NO_PACE):
            line = channel.ControlledChannel(dict(timeout=2), "a", "b", channel.Grant(*self.GRANT, frozenset()))
            term = line._term = mock.Mock()
            term.read_nonblocking.side_effect = list(chunks)
            line.logout()
        return line, [c.args[0] for c in term.sendline.call_args_list], term

    def test_exact_logout_question_in_one_byte_pieces_answers_yes_once(self):
        text = "exit\r\n" + simulator.UNSAVED + " "
        line, sent, term = self.logout(*text)
        self.assertEqual(sent, ["exit", "yes"])
        term.expect.assert_called_once()
        term.close.assert_called_once_with(force=True)
        self.assertIn("sem salvar", line.closing)
        self.assertIsNone(line._term)

    def test_logout_without_question_or_with_timeout(self):
        line, sent, _ = self.logout("exit\r\n", pexpect.EOF("fim"))
        self.assertEqual((sent, line.closing), (["exit"], "encerrada pela OLT"))
        line, sent, term = self.logout("exit\r\nAre you sure? [yes/no]:", pexpect.TIMEOUT("x"))
        self.assertEqual(sent, ["exit"])
        self.assertIn("sem responder nada", line.closing)
        term.close.assert_called_once_with(force=True)


class Fingerprint(TestCase):
    CONFIG = """interface gpon-olt_1/8/2
  no shutdown
  onu 7 type HGU-MITRA/ASKY sn TEST00000007
  onu 8 type HGU-MITRA/ASKY sn TEST00000008
!
interface gpon-onu_1/8/2:7
  name a
  tcont 1 profile X
!
interface gpon-onu_1/8/2:8
  name vizinho-secreto
!
pon-onu-mng gpon-onu_1/8/2:8
  switchport-bind switch_0/1 veip 1
!
"""

    def test_separates_target_changes_from_anything_else(self):
        before = fingerprint.take(self.CONFIG)
        self.assertNotIn("vizinho-secreto", json.dumps(before))
        result = lambda text: fingerprint.compare(before, fingerprint.take(text), "1/8/2", 7)
        self.assertEqual(result(self.CONFIG), dict(target=[], others=[], preserved=1))
        self.assertEqual(result(self.CONFIG.replace("no shutdown", "shutdown"))["others"], ["interface gpon-olt_1/8/2"])
        changed = result(self.CONFIG.replace("name a", "name b"))
        self.assertEqual((changed["target"], changed["others"]), (["interface gpon-onu_1/8/2:7"], []))
        for old, new in (("name vizinho-secreto", "name outro"), ("sn TEST00000008", "sn TEST00000009"),
                         ("veip 1\n", "veip 2\n")):
            self.assertTrue(result(self.CONFIG.replace(old, new))["others"], old)
        # quebra em 80 colunas dentro de um bloco não pode esconder o que vem depois
        wrapped = self.CONFIG.replace("name vizinho-secreto", "name vizinho-secr\neto\n  tcont 9 profile A")
        self.assertNotEqual(fingerprint.take(wrapped),
                            fingerprint.take(wrapped.replace("profile A", "profile B")))
        self.assertEqual(result(self.CONFIG + "snmp-server nova\n")["others"], ["global"])
        stamped = fingerprint.take(self.CONFIG + "hora_atual: 10:00:00 16/12/2026\n")
        self.assertEqual(fingerprint.compare(stamped, fingerprint.take(
            self.CONFIG + "hora_atual: 10:00:09 16/12/2026\n"), "1/8/2", 7)["others"], [])
        self.assertEqual(result(self.CONFIG.replace("  onu 7 type HGU-MITRA/ASKY sn TEST00000007\n", ""))["others"], [])
