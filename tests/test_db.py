"""Only temporary SQLite databases. The GPON fixture never opens SSH."""

import secrets
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest.mock import patch

from premium.auth import Auth, IDLE_SECONDS, RateLimited, SESSION_SECONDS
from premium.db import Conflict, Database, DatabaseError
from premium.inventory import Inventory
from premium.zte import fixture


def olt(name="lab"):
    return {
        "id": name, "name": name, "interval": 600, "max_onus": 128,
        "enabled": True, "rx_limit": -25.0, "delta_limit": 3.0,
    }


class StorageTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name, "lab.db")
        self.db = Database(self.path)
        self.db.init()
        self.auth = Auth(self.db)
        self.inv = Inventory(self.db)
        self.inv.save_olt(olt())

    def test_private_file_restart_migrations_and_rollback(self):
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        self.db.audit("test", "retained", "ok")
        with self.assertRaises(DatabaseError):
            with self.db.transaction(write=True) as tx:
                tx.audit("test", "rolled.back")
                tx.execute("SELECT * FROM missing_table")
        restarted = Database(self.path)
        restarted.init()
        self.assertEqual([a["action"] for a in restarted.audits()], ["retained"])
        with restarted.transaction(write=True) as tx:
            tx.execute("UPDATE schema_changes SET checksum=?", "invalid")
        with self.assertRaises(DatabaseError):
            restarted.init()

    def test_sensitive_fields_never_retained(self):
        secret = secrets.token_urlsafe(32)
        self.db.audit("test", "sync", "password=" + secret)
        self.inv.save_olt(dict(olt(), enable_password=secret))
        batch = fixture()
        batch["onus"][0]["raw"] = secret
        batch["onus"][0]["services"][0]["raw"] = secret
        self.inv.merge("lab", batch)
        self.inv.failure("lab", "password " + secret)
        self.assertNotIn(secret.encode(), self.path.read_bytes())

    def test_identity_and_duplicate_management_endpoint(self):
        original = dict(olt("site"), host="192.0.2.1", ssh_port=22)
        self.inv.save_olt(original)
        with self.assertRaises(Conflict):
            self.inv.save_olt(dict(original, id="other"))
        with self.assertRaises(Conflict):
            self.inv.save_olt(dict(original, host="192.0.2.2"))
        self.inv.save_olt(dict(original, id="other", ssh_port=2222))
        self.assertEqual(len(self.inv.olts()), 3)

    def test_session_digest_expiration_and_revocation(self):
        password = secrets.token_urlsafe(21)
        self.auth.create("Noc.test", password, "viewer")
        token = self.auth.login("Noc.test", password, "local")
        self.assertNotIn(password.encode(), self.path.read_bytes())
        self.assertNotIn(token.encode(), self.path.read_bytes())
        self.assertEqual(self.auth.user(token), {"username": "noc.test", "role": "viewer"})
        self.assertEqual(self.auth.users(), [{"username": "noc.test", "role": "viewer", "active": True}])
        self.assertIsNone(self.auth.user(secrets.token_urlsafe(32)))
        at = int(time.time())
        with patch("premium.auth.time.time", return_value=at + IDLE_SECONDS + 1):
            self.assertIsNone(self.auth.user(token))
        with patch("premium.auth.time.time", return_value=at + 60):
            self.assertIsNotNone(self.auth.user(token))
        with self.db.transaction(write=True) as tx:
            tx.execute("UPDATE sessions SET last_seen=?", at + SESSION_SECONDS - 5)
        with patch("premium.auth.time.time", return_value=at + SESSION_SECONDS + 1):
            self.assertIsNone(self.auth.user(token))
        self.auth.logout(token)
        self.assertIsNone(self.auth.user(token))
        token = self.auth.login("noc.test", password, "local")
        self.auth.disable("noc.test")
        self.assertIsNone(self.auth.user(token))
        with self.assertRaises(PermissionError):
            self.auth.login("noc.test", password, "local")

    def test_admin_guard_and_validation(self):
        value = secrets.token_urlsafe(24)
        for user, password, role in [("ab", value, "admin"), ("one", "x", "admin"),
                                     ("one", value, "root"), ("test!", value, "viewer")]:
            with self.assertRaises(ValueError):
                self.auth.create(user, password, role)
        self.auth.create("one", value, "admin")
        with self.assertRaises(Conflict):
            self.auth.disable("one")
        with self.assertRaises(Conflict):
            self.auth.create("ONE", value, "viewer")

    def test_limit_by_name_and_peer_is_persistent_and_reversible(self):
        # Password hashing covered above. Exercise both buckets independently.
        with patch("premium.auth._hash", return_value="invalid"):
            for i in range(5):
                with self.assertRaises(PermissionError):
                    self.auth.login("unknown", "", f"peer{i}")
            restarted = Auth(Database(self.path))
            with self.assertRaises(RateLimited):
                restarted.login("UNKNOWN", "", "peer-other")
            for i in range(25):
                with self.assertRaises(PermissionError):
                    restarted.login(f"other-{i}", "", "common")
            with self.assertRaises(RateLimited):
                restarted.login("user", "", "common")
            later = int(time.time()) + 901
            with patch("premium.auth.time.time", return_value=later):
                with self.assertRaises(PermissionError) as caught:
                    restarted.login("unknown", "", "common")
                self.assertNotIsInstance(caught.exception, RateLimited)
        self.assertEqual(len(self.db.audits()), 31)

    def test_catalog_incremental_details_and_distinct_vlan_tags(self):
        before = fixture()
        before["onus"][0].update(user_vlan=17, services=[
            {"service_port": 1, "user_vlan": 17, "vlan": 10},
            {"service_port": 2, "user_vlan": 19, "vlan": 908},
        ])
        self.inv.merge("lab", before, 1)
        self.inv.merge("lab", before, 1)
        next_cycle = fixture()
        next_cycle["onus"][0] = {
            "serial": "INVP0000A002", "pon": "1/8/1", "onu_id": 48, "state": "working",
            "model": "HGU-MITRA/ASKY",
        }
        next_cycle["onus"][1]["download"] = None
        self.inv.merge("lab", next_cycle, 2)
        result = self.inv.snapshot("lab")
        self.assertEqual(self.inv.olts()[0]["cursor"], 2)
        self.assertEqual([len(result[key]) for key in ("onus", "cards", "ports", "models", "profiles")],
                         [2, 7, 16, 2, 2])
        self.assertEqual(result["onus"][0]["onu_rx"], -17.774)
        self.assertEqual(result["onus"][0]["user_vlan"], 17)
        self.assertEqual(result["onus"][0]["vlan"], 10)
        self.assertEqual(len(result["onus"][0]["services"]), 2)
        self.assertIsNone(result["onus"][1]["download"])
        self.assertEqual({v["vlan"] for v in result["vlans"] if v["used"]}, {10, 908})
        self.assertEqual([e["kind"] for e in self.inv.history("lab", "INVP0000A002")].count("optical"), 1)

    def test_missing_onu_and_communication_fault_preserve_last_details(self):
        batch = fixture()
        self.inv.merge("lab", batch)
        prior = self.inv.olts()[0]["last_sync"]
        self.inv.failure("lab", "timeout", offline=True)
        self.inv.failure("lab", "interrupted", offline=True)
        self.assertEqual(self.inv.olts()[0]["last_sync"], prior)
        result = self.inv.snapshot("lab")
        self.assertEqual(len(result["alarms"]), 1)
        self.assertEqual(result["alarms"][0]["kind"], "communication")
        self.assertEqual(result["onus"][0]["state"], "unknown")
        self.assertEqual(result["onus"][0]["last_state"], "working")
        self.assertEqual(result["onus"][0]["onu_rx"], -17.774)
        self.assertTrue(result["pending"][0]["stale"])
        self.assertFalse(self.inv.available("lab", "1/8/1"))
        batch["onus"].pop()
        self.inv.merge("lab", batch)
        result = self.inv.snapshot("lab")
        self.assertTrue(result["alarms"][0]["resolved_at"])
        self.assertFalse(result["onus"][0]["stale"])
        self.assertTrue(result["onus"][1]["stale"])
        self.assertNotIn(52, self.inv.available("lab", "1/8/1"))

    def test_rollback_on_bad_last_onu_and_duplicate_or_incomplete_snapshot(self):
        self.inv.merge("lab", fixture())
        before = self.inv.snapshot("lab")
        for key, value in [("serial", "INVP0000A002"), ("onu_id", 48), ("vlan", 4095)]:
            batch = fixture()
            batch["onus"][0]["state"] = "LOS"
            batch["onus"][1][key] = value
            with self.assertRaises(ValueError):
                self.inv.merge("lab", batch)
            self.assertEqual(self.inv.snapshot("lab"), before)
        with self.assertRaises(ValueError):
            self.inv.merge("lab", {"onus": []})

    def test_alarm_transitions_and_optical_history(self):
        self.inv.merge("lab", fixture())
        bad = fixture()
        bad["onus"][0].update(onu_rx=-29, state="DyingGasp")
        bad["onus"][1].update(state="LOS")
        self.inv.merge("lab", bad)
        self.inv.merge("lab", bad)
        alarms = self.inv.snapshot("lab")["alarms"]
        self.assertEqual(len(alarms), 4)
        self.assertEqual({a["kind"] for a in alarms}, {"DyingGasp", "LOS", "signal", "degradation"})
        self.assertFalse(any(a["resolved_at"] for a in alarms))
        self.inv.merge("lab", fixture())
        self.assertTrue(all(a["resolved_at"] for a in self.inv.snapshot("lab")["alarms"]))
        points = self.inv.history("lab", "INVP0000A002")
        self.assertEqual({p["onu_rx"] for p in points if p["kind"] == "optical"}, {-29, -17.774})

    def test_stale_sync_and_disabled_port_are_not_candidates(self):
        batch = fixture()
        self.inv.merge("lab", batch)
        self.assertFalse(self.inv.available("lab", "1/8/11"))
        old = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
        with self.db.transaction(write=True) as tx:
            tx.execute("UPDATE olts SET last_sync=?", old)
        self.assertEqual(self.inv.olts()[0]["status"], "unknown")
        self.assertFalse(self.inv.available("lab", "1/8/1"))
        self.assertEqual(self.inv.snapshot("lab")["onus"][0]["state"], "unknown")

    def test_no_measurement_on_own_turn_marks_previous_sample_stale(self):
        self.inv.merge("lab", fixture())
        batch = fixture()
        for key in ("onu_rx", "onu_tx", "olt_rx", "olt_tx", "up_loss", "down_loss", "optical_at"):
            del batch["onus"][0][key]
        self.inv.merge("lab", batch)
        onu = self.inv.snapshot("lab")["onus"][0]
        self.assertEqual(onu["onu_rx"], -17.774)
        self.assertTrue(onu["optical_stale"])
        self.inv.merge("lab", fixture())
        self.assertFalse(self.inv.snapshot("lab")["onus"][0]["optical_stale"])

    def test_null_optical_measurements_retain_the_last_complete_reading_and_alert_once(self):
        self.inv.merge("lab", fixture())
        before = self.inv.snapshot("lab")["onus"][0]
        batch = fixture()
        for key in ("onu_rx", "onu_tx", "olt_rx", "olt_tx", "up_loss", "down_loss", "optical_at"):
            batch["onus"][0][key] = None
        self.inv.merge("lab", batch)
        self.inv.merge("lab", batch)
        stale = self.inv.snapshot("lab")
        self.assertTrue(stale["onus"][0]["optical_stale"])
        self.assertEqual(stale["onus"][0]["optical_at"], before["optical_at"])
        self.assertEqual(stale["onus"][0]["onu_rx"], before["onu_rx"])
        self.assertEqual([a["kind"] for a in stale["alarms"]], ["optical_stale"])
        self.assertEqual([s["kind"] for s in self.inv.history("lab", before["serial"])].count("optical"), 1)
        self.inv.merge("lab", fixture())
        self.assertTrue(self.inv.snapshot("lab")["alarms"][0]["resolved_at"])

    def test_id_and_serial_reservations_expire_and_isolate_olts(self):
        self.inv.save_olt(olt("lab2"))
        for name in ("lab", "lab2"):
            self.inv.merge(name, fixture())
        for number, serial in [(48, "TEST00000001"), (1, "INVP0000A002"), (2, "TEST00000002")]:
            with self.assertRaises(Conflict):
                self.inv.reserve("lab", "1/8/1", number, serial, "noc")
        for _ in range(2):
            self.inv.reserve("lab", "1/8/1", 1, "TEST00000001", "noc")
        self.assertIn(1, self.inv.available("lab2", "1/8/1"))
        self.assertNotIn(1, self.inv.available("lab", "1/8/1"))
        with self.assertRaises(Conflict):
            self.inv.reserve("lab2", "1/8/1", 1, "TEST00000001", "other")
        with patch("premium.inventory.time.time", return_value=int(time.time()) + 301):
            self.inv.reserve("lab2", "1/8/1", 1, "TEST00000001", "other")

    def test_concurrent_different_actors_cannot_claim_same_id(self):
        batch = fixture()
        batch["pending"].append(dict(batch["pending"][0], serial="TEST00000002"))
        self.inv.merge("lab", batch)
        barrier = Barrier(2)

        def claim(index):
            independent = Inventory(Database(self.path))
            barrier.wait(timeout=5)
            try:
                independent.reserve("lab", "1/8/1", 1, f"TEST0000000{index}", f"user{index}")
                return True
            except Conflict:
                return False

        with ThreadPoolExecutor(max_workers=2) as executor:
            self.assertEqual(sum(executor.map(claim, [1, 2])), 1)
        self.assertEqual(len(self.db.audits()), 1)
