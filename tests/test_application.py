import json
import os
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
        dummy = mock.Mock(side_effect=[{"partial": True}, RuntimeError("sensitive"), zte.fixture()])
        scheduler = Scheduler(inv, svc.db, collect=dummy, load=lambda o: (o, None, None))
        with mock.patch("premium.sync.time.time", return_value=4_000_000_000):
            scheduler.request("amaro", "lab").join(5)
        self.assertEqual(inv.olts()[0]["status"], "offline")
        with self.assertRaises(Conflict):
            scheduler.request("amaro", "lab")
        scheduler.run(olt)
        self.assertEqual(len(inv.snapshot("amaro")["onus"]), 2)
        self.assertNotIn("sensitive", str(inv.olts()))
        scheduler.run(olt)
        self.assertEqual(inv.olts()[0]["status"], "online")
        self.assertTrue(all(a["resolved_at"] for a in inv.snapshot("amaro")["alarms"]))
        self.assertEqual(dummy.call_count, 3)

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
