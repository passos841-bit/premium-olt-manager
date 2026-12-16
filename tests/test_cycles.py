"""Ciclos de estado e óptico, Rx em lote, progresso e impacto. Sem rede nem SSH."""
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock

from premium import settings
from premium.db import Conflict, Database
from premium.inventory import Inventory, signal_class
from premium.service import Service
from premium.sync import Scheduler, BATCH
from premium.zte import Preempted, driver, fixture, parsers
from premium.zte.collector import _read_inventory
from premium.zte.simulator import SimulatedOLT
from tests.helpers import laboratory

RX = """Onu                 Rx power   
------------------------------------
gpon-onu_1/8/1:1    N/A       
gpon-onu_1/8/1:2    -20.088(dbm)
gpon-onu_1/8/1:3    -23.980(dbm)
gpon-onu_1/8/1:4    -99.000(dbm)
"""


class BatchCommand(TestCase):
    def test_rx_parser_real_format(self):
        self.assertEqual(parsers.rx_power(RX, "1/8/1"), {1: None, 2: -20.088, 3: -23.98, 4: None})
        with self.assertRaises(parsers.Incomplete):
            parsers.rx_power(RX, "1/8/2")
        with self.assertRaises(parsers.Incomplete):
            parsers.rx_power(RX + "gpon-onu_1/8/1:5    lixo\n", "1/8/1")
        with self.assertRaises(parsers.Incomplete):
            parsers.rx_power(RX + "gpon-onu_1/8/1:2    -20.088(dbm)\n", "1/8/1")

    def test_executor_allows_only_the_exact_batch_read(self):
        driver.allow("show pon power onu-rx gpon-olt_1/8/6")
        for bad in ("show pon power onu-rx", "show pon power onu-rx gpon-olt_1/8/6;reload",
                    "show pon power onu-rx gpon-onu_1/8/6:1", "show pon power attenuation gpon-olt_1/8/6",
                    "show pon power onu-rx gpon-olt_1/8/6 \nwrite", "configure terminal"):
            with self.subTest(bad), self.assertRaises(PermissionError):
                driver.allow(bad)


class Collection(TestCase):
    def test_state_cycle_skips_rx_and_detail(self):
        sim = SimulatedOLT()
        result = _read_inventory(sim, {}, 0, 0, rx=False)
        self.assertFalse([c for c in sim.commands if "onu-rx" in c or "gpon-onu_" in c.split("show ")[1][:20]
                          and "baseinfo" not in c])
        self.assertTrue(all("rx_dbm" not in o for o in result["onus"]))
        self.assertTrue(all("services" not in o for o in result["onus"]))

    def test_optical_cycle_reads_rx_once_per_port_with_onus(self):
        sim = SimulatedOLT()
        result = _read_inventory(sim, {}, 0, 5, rx=True)
        self.assertEqual([c for c in sim.commands if "onu-rx" in c], ["show pon power onu-rx gpon-olt_1/8/1"])
        self.assertEqual({o["serial"]: o["rx_dbm"] for o in result["onus"]},
                         {"INVP0000A002": -20.557, "MSTC0000A003": -24.43})


def batch_only(sample, rx):
    """Primeira ONU sem leitura individual, só o Rx em lote."""
    for key in ("onu_rx", "onu_tx", "olt_rx", "olt_tx", "up_loss", "down_loss", "optical_at"):
        sample["onus"][0].pop(key, None)
    sample["onus"][0].update(rx_dbm=rx, state="working")
    return sample


def service():
    tmp = TemporaryDirectory()
    db = Database(Path(tmp.name, "t.db"))
    svc = Service(db, simulated=True)
    svc.initialize()
    svc._tmp = tmp
    return svc


class Storage(TestCase):
    def setUp(self):
        self.svc = service()
        self.addCleanup(self.svc._tmp.cleanup)
        self.inv = self.svc.inventory
        self.inv.save_olt(dict(settings.AMARO, enabled=True))

    def test_batch_rx_updates_power_and_alarms_without_touching_optical_sample(self):
        sample = batch_only(fixture(), -28.0)
        self.inv.merge("amaro", sample, cursor=0, optical=True)
        first = next(o for o in self.inv.snapshot("amaro")["onus"] if o["serial"] == sample["onus"][0]["serial"])
        self.assertEqual(first["rx_dbm"], -28.0)
        self.assertIsNotNone(first["rx_at"])
        self.assertEqual(first["signal_class"], "critical")
        kinds = [a["kind"] for a in self.inv.snapshot("amaro")["alarms"] if a["serial"] == first["serial"]]
        self.assertIn("signal", kinds)
        # Segundo ciclo com potência normal e queda anterior: o alarme de sinal resolve.
        sample2 = batch_only(fixture(), -20.0)
        self.inv.merge("amaro", sample2, cursor=0, optical=True)
        again = next(o for o in self.inv.snapshot("amaro")["onus"] if o["serial"] == first["serial"])
        self.assertEqual(again["signal_class"], "normal")
        self.assertEqual(again["rx_dbm"], -20.0)
        self.assertIsNone(again.get("onu_tx"))  # o lote não inventa os demais campos

    def test_state_cycle_keeps_cursor_and_optical_mark(self):
        self.inv.merge("amaro", fixture(), cursor=7, optical=True)
        olt = self.inv.olts()[0]
        mark = olt["last_optical"]
        self.assertEqual((olt["cursor"], bool(mark)), (7, True))
        time.sleep(0.01)
        self.inv.merge("amaro", fixture(), cursor=99, optical=False)
        olt = self.inv.olts()[0]
        self.assertEqual((olt["cursor"], olt["last_optical"]), (7, mark))
        self.assertNotEqual(olt["last_sync"], mark)

    def test_signal_classes(self):
        self.assertEqual(signal_class({"state": "working"}, -27.0), "not_queried")
        self.assertEqual(signal_class({"state": "working", "rx_dbm": -20.0}, -27.0), "normal")
        self.assertEqual(signal_class({"state": "working", "onu_rx": -27.0}, -27.0), "critical")
        self.assertEqual(signal_class({"state": "LOS"}, -27.0), "critical")
        for state in ("DyingGasp", "offline", "unknown"):
            self.assertEqual(signal_class({"state": state, "rx_dbm": -10.0}, -27.0), "unavailable")

    def test_runs_and_impact(self):
        self.inv.record_run("amaro", "optical", 100.0, 60, 279, True)
        self.inv.record_run("amaro", "optical", 80.0, 50, 279, True)
        self.inv.record_run("amaro", "state", 30.0, 35, 279, True)
        self.inv.record_run("amaro", "state", 5.0, 0, 0, False)
        impact = self.inv.impact("amaro")
        self.assertEqual(impact["optical"]["avg_seconds"], 90.0)
        self.assertEqual(impact["optical"]["avg_commands"], 55)
        self.assertEqual((impact["state"]["runs"], impact["state"]["failed"]), (1, 1))
        self.assertEqual(impact["busy_percent"], round(215 / 86400 * 100, 2))
        with self.assertRaises(ValueError):
            self.inv.record_run("amaro", "full", 1, 1, 1, True)

    def test_progress_counts_pending_details(self):
        self.inv.merge("amaro", fixture(), cursor=0, optical=True)
        olt = self.inv.olts()[0]
        progress = self.svc.progress(olt, self.inv.snapshot("amaro")["onus"])
        self.assertEqual(progress["total"], 2)
        self.assertEqual(progress["detailed"] + progress["remaining"], 2)
        self.assertEqual(progress["eta_seconds"], -(-progress["remaining"] // BATCH) * olt["optical_interval"])
        self.assertEqual(sum(progress["signal"].values()), 2)

    def test_legacy_registration_without_optical_interval_gets_a_default(self):
        legacy = {k: v for k, v in settings.AMARO.items() if k != "optical_interval"}
        self.inv.save_olt(dict(legacy, id="velha", name="velha", host="10.9.9.9", legacy=False))
        self.assertEqual(next(o for o in self.inv.olts() if o["id"] == "velha")["optical_interval"], 1800)


class Scheduling(TestCase):
    def setUp(self):
        self.svc = service()
        self.addCleanup(self.svc._tmp.cleanup)
        self.inv = self.svc.inventory
        self.inv.save_olt(dict(settings.AMARO, enabled=True))

    def test_kind_follows_optical_interval(self):
        now = time.time()
        stamp = lambda ago: datetime.fromtimestamp(now - ago, timezone.utc).isoformat()
        olt = dict(settings.AMARO)
        self.assertEqual(Scheduler._kind(dict(olt, last_optical=None)), "optical")
        self.assertEqual(Scheduler._kind(dict(olt, last_optical=stamp(300))), "state")
        self.assertEqual(Scheduler._kind(dict(olt, last_optical=stamp(1900))), "optical")

    def test_state_cycle_uses_no_detail_and_no_rx_and_is_measured(self):
        collect = mock.Mock(return_value=dict(fixture(), metrics=dict(seconds=12.5, commands=40)))
        scheduler = Scheduler(self.inv, self.svc.db, collect=collect, load=lambda o: (o, None, None))
        scheduler.run(settings.AMARO, "state")
        self.assertEqual(collect.call_args.kwargs["batch"], 0)
        self.assertIs(collect.call_args.kwargs["rx"], False)
        scheduler.run(settings.AMARO, "optical")
        self.assertEqual((collect.call_args.kwargs["batch"], collect.call_args.kwargs["rx"]), (BATCH, True))
        impact = self.inv.impact("amaro")
        self.assertEqual((impact["state"]["runs"], impact["optical"]["runs"]), (1, 1))
        self.assertEqual(impact["state"]["avg_seconds"], 12.5)
        # Só o ciclo óptico avança o rodízio e a marca.
        self.assertIsNotNone(self.inv.olts()[0]["last_optical"])

    def test_failed_run_is_recorded_without_leaking_details(self):
        collect = mock.Mock(side_effect=driver.DeviceError("segredo"))
        scheduler = Scheduler(self.inv, self.svc.db, collect=collect, load=lambda o: (o, None, None))
        scheduler.run(settings.AMARO, "optical")
        self.assertEqual(self.inv.impact("amaro")["optical"]["failed"], 1)
        self.assertNotIn("segredo", str(self.inv.olts()))


class Validation(TestCase):
    def setUp(self):
        self.svc = service()
        self.addCleanup(self.svc._tmp.cleanup)
        self.inv = self.svc.inventory
        self.inv.save_olt(dict(settings.AMARO, enabled=True))

    def test_fixture_is_consistent_and_anomalies_are_located_without_identities(self):
        from premium.validate import report
        self.inv.merge("amaro", fixture(), cursor=0, optical=True)
        olt = self.inv.olts()[0]
        clean = report(self.inv.snapshot("amaro"), olt)
        self.assertEqual((clean["onus"], clean["com_detalhes"]), (2, 2))
        self.assertEqual(clean["problemas"], {}, clean["problemas"])
        bad = fixture()
        bad["onus"][0].update(name="  Fulano ", upload="NAO-EXISTE", services=[dict(service_port=1, user_vlan=10, vlan=4000)])
        bad["onus"][1].update(name="  Fulano ", model="MODELO-NOVO")
        bad["onus"][0]["rx_dbm"] = None
        self.inv.merge("amaro", bad, cursor=0, optical=True)
        found = report(self.inv.snapshot("amaro"), olt)
        self.assertIn("nome_repetido_em_mais_de_uma_onu", found["avisos"])
        for kind in ("nome_com_espaco_nas_pontas", "perfil_upload_inexistente",
                     "vlan_de_rede_nao_configurada", "modelo_fora_do_catalogo"):
            self.assertIn(kind, found["problemas"], kind)
        self.assertFalse(found["aprovado"])
        text = str(found)
        self.assertNotIn("Fulano", text)
        self.assertNotIn("INVP0000A002", text)


class Priority(TestCase):
    """Uma operação do administrador interrompe a coleta automática, sem contar como falha."""

    def test_collection_yields_to_the_administrator(self):
        svc = laboratory()
        started, failures = threading.Event(), []

        def collect(device, *args, **kwargs):
            started.set()
            for _ in range(500):
                if device["yield_to"]():
                    raise Preempted("cedeu")
                time.sleep(0.01)
            return {}

        svc.inventory.failure = lambda *a, **k: failures.append(a)
        scheduler = Scheduler(svc.inventory, svc.db, collect=collect, load=lambda o: (o, None, None))
        olt = svc.lookup("amaro")
        scheduler.active.add("amaro")
        thread = threading.Thread(target=scheduler.run, args=(olt,))
        thread.start()
        started.wait(2)
        with scheduler.exclusive("amaro"):
            self.assertNotIn("amaro", scheduler.collecting)
            with self.assertRaisesRegex(Conflict, "em andamento"):  # outra operação não é interrompida
                with scheduler.exclusive("amaro"):
                    pass
        thread.join(2)
        self.assertEqual((failures, scheduler.active, scheduler.urgent), ([], set(), {"amaro": 0}))
