"""Retenção, consolidação, eventos e recuperação do histórico de Rx.

RetentionCases é independente do banco. SQLite roda sempre. PostgreSQL só roda contra o banco
descartável indicado por PREMIUM_TEST_POSTGRES_URL (ver tests/test_db_pg.py)."""
import json
import os
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from urllib.parse import quote

from premium import backup, retention
from premium.db import Database
from premium.inventory import Inventory
from premium.zte import fixture

NOW = datetime(2026, 12, 15, 12, 30, tzinfo=timezone.utc)
OLT = dict(id="lab", name="lab", interval=900, optical_interval=1800, max_onus=128, enabled=True,
           rx_limit=-27.0, delta_limit=3.0)


def iso(moment):
    return moment.isoformat(timespec="microseconds")


def count(db, table):
    with db.transaction() as tx:
        return tx.one(f"SELECT COUNT(*) AS n FROM {table}")["n"]


def batch_only(rx, state="working", serial_index=0):
    sample = fixture()
    for key in ("onu_rx", "onu_tx", "olt_rx", "olt_tx", "up_loss", "down_loss", "optical_at"):
        for onu in sample["onus"]:
            onu.pop(key, None)
    sample["onus"][serial_index]["state"] = state
    if rx is not None:
        sample["onus"][serial_index]["rx_dbm"] = rx
    return sample


class RetentionCases:
    def make_db(self):
        raise NotImplementedError

    def setUp(self):
        self.db = self.make_db()
        self.inv = Inventory(self.db)
        self.inv.save_olt(OLT)

    def put(self, serial, moment, rx, source="batch"):
        with self.db.transaction(write=True) as tx:
            retention.sample(tx, "lab", serial, iso(moment), rx, source)

    # --- gravação ---
    def test_same_instant_is_never_stored_twice(self):
        self.put("AAAA00000001", NOW, -20.0)
        self.put("AAAA00000001", NOW, -20.0)
        self.put("AAAA00000001", NOW, -21.0)
        self.assertEqual(count(self.db, "rx_samples"), 1)

    def test_one_cycle_writes_one_sample_per_onu_and_a_repeat_adds_nothing_for_detail(self):
        self.inv.merge("lab", batch_only(-20.0), cursor=0)
        self.assertEqual(count(self.db, "rx_samples"), 1)
        detailed = fixture()  # leitura individual com optical_at fixo
        self.inv.merge("lab", detailed, cursor=0)
        first = count(self.db, "rx_samples")
        self.inv.merge("lab", detailed, cursor=0)
        self.assertEqual(count(self.db, "rx_samples"), first)

    # --- consolidação ---
    def test_hourly_and_daily_aggregates_are_exact(self):
        day = datetime(2026, 12, 10, tzinfo=timezone.utc)
        for hour, values in {3: [-20.0, -22.0, -24.0], 4: [-30.0], 5: [-18.0, -19.0]}.items():
            for i, v in enumerate(values):
                self.put("AAAA00000001", day.replace(hour=hour, minute=i * 10), v)
        done = retention.consolidate(self.db, NOW)
        self.assertEqual(done["hourly"], 3)
        with self.db.transaction() as tx:
            rows = {r["hour"]: r for r in tx.all("SELECT * FROM rx_hourly ORDER BY hour")}
            daily = tx.one("SELECT * FROM rx_daily")
        h = rows["2026-12-10T03"]
        self.assertEqual((h["n"], round(h["rx_avg"], 3), h["rx_min"], h["rx_max"]), (3, -22.0, -24.0, -20.0))
        self.assertEqual((daily["day"], daily["n"], daily["rx_min"], daily["rx_max"]), ("2026-12-10", 6, -30.0, -18.0))
        self.assertAlmostEqual(daily["rx_avg"], (-20 - 22 - 24 - 30 - 18 - 19) / 6, places=3)

    def test_current_hour_and_day_are_not_consolidated_early(self):
        self.put("AAAA00000001", NOW.replace(minute=5), -20.0)
        retention.consolidate(self.db, NOW)
        self.assertEqual((count(self.db, "rx_hourly"), count(self.db, "rx_daily")), (0, 0))

    def test_consolidation_is_idempotent(self):
        for i in range(48):
            self.put("AAAA00000001", NOW - timedelta(hours=60) + timedelta(minutes=30 * i), -20.0 - i % 5)
        retention.consolidate(self.db, NOW)
        first = (count(self.db, "rx_hourly"), count(self.db, "rx_daily"))
        retention.consolidate(self.db, NOW)
        retention.consolidate(self.db, NOW + timedelta(minutes=20))
        self.assertEqual((count(self.db, "rx_hourly"), count(self.db, "rx_daily")), first)

    # --- retenção ---
    def test_retention_windows(self):
        old = lambda days: NOW - timedelta(days=days)
        for days in (1, 6, 8, 40, 100, 400):
            self.put("AAAA00000001", old(days), -20.0)
        with self.db.transaction(write=True) as tx:
            for days in (10, 200, 364, 366, 500):
                retention.event(tx, "lab", "AAAA00000001", "1/8/1", iso(old(days)), "los")
            tx.execute("INSERT INTO rx_hourly VALUES(?,?,?,?,?,?,?)", "lab", "AAAA00000001", "2026-01-01T00", 1, -20.0, -20.0, -20.0)
            tx.execute("INSERT INTO rx_hourly VALUES(?,?,?,?,?,?,?)", "lab", "AAAA00000001", "2026-12-01T00", 1, -20.0, -20.0, -20.0)
            tx.execute("INSERT INTO rx_daily VALUES(?,?,?,?,?,?,?)", "lab", "AAAA00000001", "2025-10-01", 1, -20.0, -20.0, -20.0)
            tx.execute("INSERT INTO rx_daily VALUES(?,?,?,?,?,?,?)", "lab", "AAAA00000001", "2026-06-01", 1, -20.0, -20.0, -20.0)
        retention.maintain(self.db, NOW)
        with self.db.transaction() as tx:
            raw = [r["at"][:10] for r in tx.all("SELECT at FROM rx_samples ORDER BY at")]
            events = tx.all("SELECT at FROM rx_events")
            hourly = [r["hour"] for r in tx.all("SELECT hour FROM rx_hourly ORDER BY hour")]
            daily = [r["day"] for r in tx.all("SELECT day FROM rx_daily ORDER BY day")]
        # bruto: só 7 dias. Os mais antigos viraram hora/dia antes de sair.
        self.assertEqual(len(raw), 2)
        self.assertEqual(len(events), 3)          # 10, 200 e 364 dias; 366 e 500 expiraram
        self.assertNotIn("2026-01-01T00", hourly)  # além de 90 dias
        self.assertIn("2026-12-01T00", hourly)
        self.assertNotIn("2025-10-01", daily)      # além de 365 dias
        self.assertIn("2026-06-01", daily)

    def test_raw_is_never_purged_before_it_is_consolidated(self):
        self.put("AAAA00000001", NOW - timedelta(days=30), -20.0)
        retention.purge(self.db, NOW)  # nada consolidado ainda
        self.assertEqual(count(self.db, "rx_samples"), 1)
        retention.maintain(self.db, NOW)
        self.assertEqual(count(self.db, "rx_samples"), 0)
        with self.db.transaction() as tx:
            self.assertEqual(tx.one("SELECT n FROM rx_hourly")["n"], 1)

    def test_year_long_simulation_reaches_a_steady_size(self):
        serials = [f"AAAA0000000{i}" for i in range(3)]
        start = NOW - timedelta(days=400)
        sizes = {}
        step = 0
        day = start
        while day <= NOW:
            with self.db.transaction(write=True) as tx:
                for hour in range(0, 24, 2):  # 12 amostras por dia por ONU
                    for serial in serials:
                        retention.sample(tx, "lab", serial, iso(day.replace(hour=hour, minute=7)), -20.0 - (step % 7), "batch")
            retention.maintain(self.db, day.replace(hour=23, minute=50))
            step += 1
            if step in (100, 250, 400):
                sizes[step] = {t: count(self.db, t) for t in ("rx_samples", "rx_hourly", "rx_daily")}
            day += timedelta(days=1)
        final = {t: count(self.db, t) for t in ("rx_samples", "rx_hourly", "rx_daily")}
        self.assertLessEqual(final["rx_samples"], 3 * 12 * 8)
        self.assertGreaterEqual(final["rx_samples"], 3 * 12 * 7)
        self.assertLessEqual(final["rx_hourly"], 3 * 12 * 91)    # 12 horas com dado por dia
        self.assertGreaterEqual(final["rx_hourly"], 3 * 12 * 89)
        self.assertLessEqual(final["rx_daily"], 3 * 366)
        self.assertGreaterEqual(final["rx_daily"], 3 * 364)
        # Estável: de 250 a 400 dias as tabelas deixam de crescer.
        self.assertEqual(sizes[250]["rx_samples"], sizes[400]["rx_samples"])
        self.assertLessEqual(abs(sizes[250]["rx_hourly"] - sizes[400]["rx_hourly"]), 3 * 12)
        # Nenhuma leitura se perde: a soma de n por dia é a quantidade bruta ingerida.
        with self.db.transaction() as tx:
            row = tx.one("SELECT n FROM rx_daily WHERE serial=? AND day=?", serials[0],
                         (NOW - timedelta(days=30)).strftime("%Y-%m-%d"))
        self.assertEqual(row["n"], 12)

    # --- eventos ---
    def test_events_for_loss_recovery_critical_and_change(self):
        for rx, state in ((-20.0, "working"), (-30.0, "working"), (-20.0, "working"), (None, "LOS"), (-21.0, "working")):
            self.inv.merge("lab", batch_only(rx, state), cursor=0)
        with self.db.transaction() as tx:
            kinds = [r["kind"] for r in tx.all(
                "SELECT kind FROM rx_events WHERE serial=? ORDER BY at, event_id", fixture()["onus"][0]["serial"])]
        self.assertEqual(sorted(kinds), sorted(["critical", "change", "critical_recovered", "change", "los", "recovery"]))
        self.assertEqual(count(self.db, "rx_samples"), 4)  # o LOS não gera amostra: ausência de leitura

    # --- consulta ---
    def test_series_periods_resolutions_and_unconsolidated_tail(self):
        for hours in range(0, 24 * 100, 3):
            self.put("AAAA00000001", NOW - timedelta(hours=hours), -20.0 - (hours % 5))
        retention.maintain(self.db, NOW)
        self.put("AAAA00000001", NOW - timedelta(minutes=5), -25.0)  # ainda sem consolidar
        got = {p: retention.series(self.db, "lab", "AAAA00000001", p, 1800, NOW) for p in retention.PERIODS}
        self.assertEqual({p: g["resolution"] for p, g in got.items()},
                         {"24h": "raw", "7d": "raw", "30d": "hour", "90d": "6h", "1y": "day"})
        self.assertEqual(len(got["24h"]["points"]), 10)  # 9 pontos a cada 3 h (inclui a borda de 24 h) + a recente
        for g in got.values():
            times = [p["t"] for p in g["points"]]
            self.assertEqual(times, sorted(times))
            self.assertTrue(all(p["min"] <= p["avg"] <= p["max"] for p in g["points"]))
        self.assertIn(-25.0, [p["avg"] for p in got["24h"]["points"]])
        self.assertTrue(any(p["min"] == -25.0 for p in got["30d"]["points"]))
        self.assertTrue(any(p["min"] == -25.0 for p in got["1y"]["points"]))
        with self.assertRaises(ValueError):
            retention.series(self.db, "lab", "AAAA00000001", "2d", 1800, NOW)

    def test_loss_of_signal_is_distinct_from_missing_reading(self):
        with self.db.transaction(write=True) as tx:
            retention.event(tx, "lab", "AAAA00000001", "1/8/1", iso(NOW - timedelta(hours=10)), "los")
            retention.event(tx, "lab", "AAAA00000001", "1/8/1", iso(NOW - timedelta(hours=6)), "recovery")
            retention.event(tx, "lab", "AAAA00000001", "1/8/1", iso(NOW - timedelta(hours=2)), "dying_gasp")
        self.put("AAAA00000001", NOW - timedelta(hours=20), -20.0)
        self.put("AAAA00000001", NOW - timedelta(hours=1), -20.0)
        got = retention.series(self.db, "lab", "AAAA00000001", "24h", 1800, NOW)
        self.assertEqual([(o["kind"], o["to"] is None) for o in got["outages"]], [("los", False), ("dying_gasp", True)])
        # 19 h sem pontos entre as duas leituras: é lacuna (gap_seconds) e não perda de sinal.
        self.assertGreater(Datetime.parse(got["points"][1]["t"]) - Datetime.parse(got["points"][0]["t"]), got["gap_seconds"])
        # Outro ONU sem eventos e sem leitura: nenhuma interrupção.
        self.assertEqual(retention.series(self.db, "lab", "BBBB00000002", "24h", 1800, NOW)["outages"], [])

    def test_outage_started_before_the_window_still_explains_it(self):
        with self.db.transaction(write=True) as tx:
            retention.event(tx, "lab", "AAAA00000001", "1/8/1", iso(NOW - timedelta(days=3)), "los")
        got = retention.series(self.db, "lab", "AAAA00000001", "24h", 1800, NOW)
        self.assertEqual((got["outages"][0]["kind"], got["outages"][0]["to"]), ("los", None))

    # --- backfill ---
    def test_backfill_imports_existing_history_once_without_removing_anything(self):
        with self.db.transaction(write=True) as tx:
            for i, rx in enumerate((-20.0, -21.0)):
                tx.execute("INSERT INTO history(event_id,olt_id,serial,at,kind,payload) VALUES(?,?,?,?,?,?)",
                           secrets.token_hex(8), "lab", "AAAA00000001", iso(NOW - timedelta(hours=i + 1)), "optical",
                           json.dumps(dict(serial="AAAA00000001", onu_rx=rx)))
            for i, state in enumerate(("LOS", "working")):
                tx.execute("INSERT INTO history(event_id,olt_id,serial,at,kind,payload) VALUES(?,?,?,?,?,?)",
                           secrets.token_hex(8), "lab", "AAAA00000001", iso(NOW - timedelta(hours=5 - i)), "state",
                           json.dumps(dict(serial="AAAA00000001", pon="1/8/1", state=state)))
        before = count(self.db, "history")
        self.assertEqual(retention.backfill(self.db)["samples"], 2)
        self.assertTrue(retention.backfill(self.db)["done"])
        self.assertEqual((count(self.db, "rx_samples"), count(self.db, "rx_events"), count(self.db, "history")), (2, 2, before))

    # --- medição ---
    def test_storage_report_and_growth(self):
        self.put("AAAA00000001", NOW - timedelta(hours=2), -20.0)
        retention.record_storage(self.db, NOW - timedelta(days=2))
        for i in range(50):
            self.put("AAAA00000002", NOW - timedelta(minutes=i * 30), -20.0)
        retention.record_storage(self.db, NOW)
        report = retention.storage(self.db, onus=279, optical_interval=1800)
        self.assertEqual(report["tables"]["rx_samples"]["rows"], 51)
        self.assertEqual(report["estimate"]["rows"]["rx_samples"], round(279 * 48 * 7))
        self.assertEqual(report["growth"]["days_observed"], 2)
        self.assertGreater(report["database_bytes"], 0)


class Datetime:
    @staticmethod
    def parse(text):
        return datetime.fromisoformat(text).timestamp()


class SqliteRetention(RetentionCases, TestCase):
    def make_db(self):
        db = Database(":memory:")
        db.init()
        return db

    def test_backup_and_restore_keep_every_history_table(self):
        for i in range(30):
            self.put("AAAA00000001", NOW - timedelta(hours=i * 5), -20.0 - i % 4)
        retention.maintain(self.db, NOW)
        with self.db.transaction(write=True) as tx:
            retention.event(tx, "lab", "AAAA00000001", "1/8/1", iso(NOW), "los")
        tables = ("rx_samples", "rx_hourly", "rx_daily", "rx_events", "maintenance")
        before = {t: count(self.db, t) for t in tables}
        with TemporaryDirectory() as tmp:
            folder = backup.create(self.db, root=Path(tmp, "b"))
            restored = Database(Path(tmp, "restored.db"))
            backup.restore_sqlite(folder, Path(tmp, "restored.db"))
            self.assertEqual({t: count(restored, t) for t in tables}, before)
            # A base restaurada continua a manutenção do ponto em que parou.
            again = retention.maintain(restored, NOW + timedelta(hours=3))
            self.assertEqual(again["backfill"]["done"], True)
            got = retention.series(restored, "lab", "AAAA00000001", "7d", 1800, NOW + timedelta(hours=3))
            self.assertTrue(got["points"] and got["events"])


_DSN = os.environ.get("PREMIUM_TEST_POSTGRES_URL")


@skipUnless(_DSN, "Defina PREMIUM_TEST_POSTGRES_URL para um banco descartável.")
class PostgresRetention(RetentionCases, TestCase):
    def make_db(self):
        import psycopg
        from psycopg import sql
        from tests.test_db_pg import _validate_target
        _validate_target(_DSN)
        schema = "premium_rx_" + secrets.token_hex(10)
        admin = psycopg.connect(_DSN, autocommit=True, connect_timeout=5)
        self.addCleanup(admin.close)
        self.assertEqual(admin.execute("SELECT current_database()").fetchone(), ("premium_test",))
        admin.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        self.addCleanup(admin.execute, sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))
        db = Database(_DSN + "?options=" + quote("-csearch_path=" + schema))
        db.init()
        return db
