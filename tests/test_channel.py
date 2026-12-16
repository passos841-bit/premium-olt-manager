"""Canal de escrita controlada contra uma C300 de mentira em PTY. Nunca há rede nem SSH."""
import json
import os
import sys
import tempfile
import time
import types
from contextlib import contextmanager
from pathlib import Path
from unittest import TestCase, mock

import pexpect

from premium import fingerprint, settings
from premium.db import Conflict
from premium.provisioning import Blocked
from premium.service import Service
from premium.zte import channel, replacer, writer

from tests.helpers import account, laboratory, maintenance_lab, plan
from tests.test_zte_driver import _fake_keys

ROOT = Path(__file__).resolve().parents[1]
ADMIN = dict(username="admin", role="admin")
TARGET = "TEST00000007"
PORTS = {f"1/8/{n}" for n in range(1, 17)}
SPAWN = pexpect.spawn  # o original, antes de qualquer substituição
NO_PACE = types.SimpleNamespace(sleep=lambda s: None, monotonic=time.monotonic)


class Gate(TestCase):
    def test_closed_unless_read_only_is_exactly_false(self):
        grant = channel.Grant("TEST00000007", "1/8/2", 7, frozenset({"configure terminal"}))
        for value in ("true", "TRUE", "", "0", "no", "off", None):
            env = {"PREMIUM_WRITE_TARGET": "TEST00000007,1/8/2,7"}
            if value is not None:
                env["READ_ONLY"] = value
            with mock.patch.dict(os.environ, env, clear=True), \
                    mock.patch("premium.zte.driver.pexpect.spawn") as ssh:
                with self.assertRaises(channel.Closed):
                    channel.ControlledChannel({}, "x", "y", grant)
                with self.assertRaises(channel.Closed):
                    with channel.open_channel(dict(host="192.0.2.1", ssh_port=22), "x", "y", grant):
                        self.fail("abriu")
                ssh.assert_not_called()

    def test_read_only_false_alone_is_not_enough(self):
        with mock.patch.dict(os.environ, {"READ_ONLY": "false"}, clear=True):
            self.assertFalse(channel.enabled())

    def test_application_refuses_to_start_with_writing_enabled(self):
        with mock.patch.dict(os.environ, {"READ_ONLY": "false"}), \
                self.assertRaisesRegex(RuntimeError, "READ_ONLY=true"):
            settings.database_url()

    def test_no_grant_no_channel(self):
        with mock.patch.dict(os.environ, {"READ_ONLY": "false"}), self.assertRaises(channel.Closed):
            channel.ControlledChannel({}, "x", "y", None)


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

        for patcher in (mock.patch.dict(os.environ, {"READ_ONLY": "false"}),
                        mock.patch.dict(os.environ, {"PREMIUM_WRITE_TARGET": f"{TARGET},1/8/2,7"}),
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
        self.svc.release(op["op_id"], op["serial"])
        with mock.patch.dict(os.environ, {"PREMIUM_WRITE_TARGET": "TEST00000001,1/8/1,1"}):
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

    def test_only_the_server_target_can_be_written(self):
        op = self.approved()
        self.svc.release(op["op_id"], op["serial"])
        for other in ("TEST00000008,1/8/2,8", f"{TARGET},1/8/2,8", "TEST00000008,1/8/2,7", "", "x"):
            with mock.patch.dict(os.environ, {"PREMIUM_WRITE_TARGET": other}), self.assertRaises(Blocked):
                self.svc.replacement.execute(ADMIN, op["op_id"])
        self.assertEqual((self.fake_state()["received"], self.sessions >= 1), ([], True))
        done = self.svc.replacement.execute(ADMIN, op["op_id"])
        self.assertEqual(done["state"], "completed")
        self.assertIn(("liberação temporária", "consumida"), [(e["step"], e["outcome"]) for e in done["events"]])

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
        grant = channel.Grant(TARGET, "1/8/2", 7, commands, removal=True)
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
        self.svc.release(other["op_id"], other["serial"])
        with self.assertRaisesRegex(Conflict, "Sem liberação"):
            self.svc.replacement.execute(ADMIN, op["op_id"])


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
