import json
import os
import shutil
import tempfile
from pathlib import Path
from unittest import TestCase, mock

from premium import backup, settings, zte
from premium.api import Api, COOKIE
from premium.db import Conflict, Database, DatabaseError
from premium.service import Service
from premium.sync import Scheduler
from tests.helpers import account, laboratory, plan


class HttpTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.svc = laboratory()
        cls.api = Api(cls.svc)
        cls.headers = {}
        for role in ("admin", "operator", "viewer"):
            result = cls.api.handle("POST", "login", {"content-type": "application/json"}, "lab",
                                    body=json.dumps(account(cls.svc, role)).encode())
            assert result.status == 200
            cls.headers[role] = {"content-type": "application/json", "cookie": COOKIE+"="+result.cookie,
                                 "x-csrf-token": result.data["csrf"]}

    def invoke(self, route, data=None, role="viewer", **headers):
        return self.api.handle("GET" if data is None else "POST", route,
                               {**self.headers[role], **headers}, "lab", body=json.dumps(data).encode())

    def test_authorization(self):
        self.assertEqual(self.api.handle("GET", "overview", {}, "lab").status, 401)
        for path in ("users", "audit"):
            self.assertEqual(self.invoke(path).status, 403)
            self.assertEqual(self.invoke(path, role="admin").status, 200)
        for path in ("olts", "sync", "simulate", "users", "disable"):
            self.assertEqual(self.invoke(path, {}).status, 403)
        with mock.patch("premium.service.settings.BACKUPS", Path("/tmp/no-premium-snapshots")):
            response = self.invoke("overview", role="admin")
            self.assertEqual(response.status, 200)
            self.assertTrue(response.data["simulated"])
            self.assertEqual(len(response.data["onus"]), 2)
        for path in ("write", "ssh", "execute", "provision", "api/sync"):
            self.assertEqual(self.invoke(path, {}, "admin").status, 404)

    def test_csrf_and_security(self):
        for key, value, code in (("x-csrf-token", "x", 403), ("origin", "https://example.org", 403),
                                 ("sec-fetch-site", "cross-site", 403), ("content-type", "text/plain", 415)):
            self.assertEqual(self.invoke("logout", {}, **{key: value}).status, code)
        self.assertEqual(self.invoke("logout", {"extra": "x"*16400}).status, 413)
        with mock.patch.object(self.svc.auth, "user", side_effect=DatabaseError("private")):
            reply = self.invoke("overview")
            self.assertEqual(reply.status, 503)
            self.assertNotIn("private", str(reply.data))
        self.assertEqual(self.invoke("me").status, 200)

    def test_local_users_revocation(self):
        import secrets
        data = dict(username="control", password=secrets.token_urlsafe(15), role="operator")
        self.assertEqual(self.invoke("users", data, "admin").status, 200)
        self.assertEqual(self.invoke("users", data, "admin").status, 409)
        self.assertEqual(self.invoke("disable", {"username": "control"}, "admin").status, 200)
        self.assertNotIn(data["password"], str(self.svc.db.audits()))

    def test_simulate(self):
        result = self.invoke("simulate", plan(), "operator")
        self.assertEqual(result.status, 200, result.data)
        self.assertNotIn("write", result.data["commands"])
        conflict = self.invoke("simulate", plan(), "admin")
        self.assertEqual(conflict.status, 409)
        self.assertEqual(self.invoke("simulate", dict(plan(), execute=True), "admin").status, 422)
        headers = self.headers["viewer"]
        ids = self.api.handle("GET", "available", headers, "lab", {"olt_id":"amaro","pon":"1/8/1"})
        self.assertNotIn(1, ids.data["ids"])
        history = self.api.handle("GET", "history", headers, "lab", {"olt_id":"amaro","serial":"MSTC0000A003"})
        self.assertTrue(any(row["kind"] == "optical" for row in history.data))

    def test_olt_scope(self):
        base = settings.AMARO
        for extra in (dict(password=""), dict(host="127.0.0.1"), dict(legacy=False), dict(interval=30),
                      dict(ssh_port=True), dict(username="ssh\n"), dict(driver="unknown"), dict(enabled=True)):
            self.assertGreaterEqual(self.invoke("olts", dict(base, **extra), "admin").status, 400)
        other = dict(base, id="lab", host="192.0.2.123", legacy=False, name="Lab")
        self.assertEqual(self.invoke("olts", other, "admin").status, 200)
        self.assertEqual(self.invoke("olts", dict(other, host="192.0.2.125"), "admin").status, 409)
        self.assertEqual(self.svc.inventory.snapshot("lab")["onus"], [])

    def test_z_logout(self):
        self.assertEqual(self.invoke("logout", {}).cookie, "")
        self.assertEqual(self.invoke("me").status, 401)


class ServiceTests(TestCase):
    def test_olt_save_and_audit_are_atomic(self):
        svc = Service(Database(":memory:"))
        svc.initialize()
        actor = {"username": "noc", "role": "admin"}
        update = dict(settings.AMARO, enabled=True)
        with mock.patch("premium.service.settings.credentials"):
            with mock.patch("premium.db.Transaction.audit", side_effect=DatabaseError):
                with self.assertRaises(DatabaseError):
                    svc.save(actor, update)
            self.assertFalse(svc.lookup("amaro")["enabled"])
            self.assertFalse(svc.db.audits())
            svc.save(actor, update)
        self.assertTrue(svc.lookup("amaro")["enabled"])
        self.assertEqual([(e["actor"], e["action"]) for e in svc.db.audits()], [("noc","olt.save")])

    def test_startup_and_failsafe(self):
        with mock.patch.dict(os.environ, READ_ONLY="false"):
            with self.assertRaises(RuntimeError):
                settings.database_url()
        svc = Service(Database(":memory:"))
        svc.initialize()
        svc.initialize()
        self.assertEqual(svc.inventory.olts()[0]["status"], "unknown")
        self.assertFalse(svc.inventory.snapshot("amaro")["onus"])
        with self.assertRaises(Conflict):
            svc.scheduler.request("amaro", "test")

    def test_collect_failure_recovery_and_interval(self):
        svc = laboratory()
        inv = svc.inventory
        olt = dict(settings.AMARO, enabled=True)
        inv.save_olt(olt)
        dummy = mock.Mock(side_effect=[{"partial": True}, zte.DeviceError("sensitive"),
                                      zte.TransportError("sensitive"), zte.fixture()])
        scheduler = Scheduler(inv, svc.db, collect=dummy, load=lambda o: (o, None, None))
        with mock.patch("premium.sync.time.time", return_value=4_000_000_000):
            scheduler.request("amaro", "lab").join(5)
        self.assertEqual(inv.olts()[0]["status"], "unknown")
        with self.assertRaises(Conflict):
            scheduler.request("amaro", "lab")
        scheduler.run(olt)
        self.assertEqual(len(inv.snapshot("amaro")["onus"]), 2)
        self.assertEqual(inv.olts()[0]["status"], "unknown")
        self.assertNotIn("sensitive", str(inv.olts()))
        scheduler.run(olt)
        self.assertEqual(inv.olts()[0]["status"], "offline")
        self.assertNotIn("sensitive", str(inv.olts()))
        scheduler.run(olt)
        self.assertEqual(inv.olts()[0]["status"], "online")
        self.assertTrue(all(a["resolved_at"] for a in inv.snapshot("amaro")["alarms"]))
        self.assertEqual(dummy.call_count, 4)

    def test_missing_credentials_and_database_outage_never_imply_transport_failure(self):
        svc = laboratory()
        collect = mock.Mock(return_value=zte.fixture())
        inv = svc.inventory
        load = mock.Mock(side_effect=PermissionError("sensitive"))
        scheduler = Scheduler(inv, svc.db, collect=collect, load=load)
        scheduler.run(settings.AMARO)
        collect.assert_not_called()
        self.assertEqual(inv.olts()[0]["status"], "unknown")
        self.assertEqual([a["kind"] for a in inv.snapshot("amaro")["alarms"]], ["collection"])
        load.side_effect = None
        load.return_value = (settings.AMARO, None, None)
        scheduler.run(settings.AMARO)
        self.assertEqual(inv.olts()[0]["status"], "online")
        with mock.patch.object(inv,"merge",side_effect=DatabaseError("sensitive")), \
             mock.patch.object(inv,"failure",side_effect=DatabaseError("sensitive")):
            scheduler.run(settings.AMARO)
        self.assertEqual(len(scheduler.pending_failures), 1)
        scheduler.tick()
        self.assertEqual(collect.call_count, 2)
        self.assertFalse(scheduler.pending_failures)
        self.assertEqual(inv.olts()[0]["status"], "unknown")
        self.assertIn("banco de dados", inv.olts()[0]["error"])
        self.assertNotIn("sensitive", str(inv.olts()))
        self.assertFalse(any(a["kind"]=="communication" for a in inv.snapshot("amaro")["alarms"]))

    def test_secret_binding(self):
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root) / "amaro"
            folder.mkdir()
            doc = {k: settings.AMARO[k] for k in settings.IDENTITY}
            for name, value in (("identity.json", json.dumps(doc)), ("login", os.urandom(16).hex()),
                                ("enable", os.urandom(16).hex())):
                (folder / name).write_text(value)
                (folder / name).chmod(0o600)
            settings.credentials(settings.AMARO, Path(root))
            with self.assertRaises(PermissionError):
                settings.credentials(dict(settings.AMARO, host="192.0.2.99"), Path(root))
            (folder / "login").chmod(0o644)
            with self.assertRaises(PermissionError):
                settings.credentials(settings.AMARO, Path(root))

    def test_verified_backup_and_safe_restore(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            svc = laboratory(root / "source.db")
            credentials = account(svc, "viewer")
            token = svc.auth.login(**credentials, ip="lab")
            for _ in range(3):
                folder = backup.create(svc.db, root, keep=2)
            self.assertEqual(len(backup.listings(root)), 2)
            self.assertTrue(backup.verify(folder))
            dest = root / "restored.db"
            backup.restore_sqlite(folder, dest)
            restored = Service(Database(dest))
            self.assertEqual(len(restored.inventory.snapshot("amaro")["onus"]), 2)
            self.assertIsNone(restored.auth.user(token))
            self.assertFalse(restored.inventory.olts()[0]["enabled"])
            with self.assertRaises(FileExistsError):
                backup.restore_sqlite(folder, dest)
            (folder / "inventory.json").write_text("{}")
            with self.assertRaises(ValueError):
                backup.verify(folder)
            self.assertFalse(backup.listings(root)[0]["verified"])

    def test_backup_rotation_counts_only_verified_sets(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            svc = laboratory(root / "db")
            valid = backup.create(svc.db, root, keep=2)
            broken = backup.create(svc.db, root, keep=2)
            payload = broken / "inventory.json"
            original = payload.stat()
            payload.write_bytes(b" " * original.st_size)
            os.utime(payload, ns=(original.st_atime_ns, original.st_mtime_ns))
            second = backup.create(svc.db, root, keep=2)
            self.assertTrue(backup.verify(valid))
            self.assertTrue(backup.verify(second))
            with self.assertRaises(ValueError):
                backup.verify(broken)
            backup.create(svc.db, root, keep=2)
            self.assertFalse(valid.exists())
            self.assertTrue(broken.exists())
            self.assertTrue(backup.verify(second))

    def test_backup_transfer_changing_only_mtimes_can_be_verified_and_restored(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            svc = laboratory(root / "db")
            original = backup.create(svc.db, root)
            copied = root / "transfer"
            shutil.copytree(original, copied)
            for path in copied.iterdir():
                os.utime(path, (1, 1))
            self.assertTrue(backup.verify(copied))
            backup.restore_sqlite(copied, root / "restore")
            self.assertFalse(Service(Database(root / "restore")).lookup("amaro")["enabled"])
