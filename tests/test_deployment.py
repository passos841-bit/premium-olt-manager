import io
import json
import os
import secrets
import ssl
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from premium import bootstrap, settings
from premium.__main__ import write_private
from premium.enroll import enroll_device
from tests.helpers import laboratory, account


class DeploymentTests(unittest.TestCase):
    def test_private_bootstrap_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("premium", "devices", "bootstrap", "backups", "backup-auth", "mcp-auth"):
                (root/name).mkdir()
            previous = os.umask(0o077)
            try:
                # The workspace user namespace only maps UID 0.
                with patch("premium.bootstrap.os.chown") as chown:
                    bootstrap.initialize(root)
                    app = root / "premium"
                    before = settings.secret(app / "app_db")
                    bootstrap.initialize(root)
                    chown.assert_any_call(app, 10001, 10001)
                    chown.assert_any_call(root / "bootstrap", 999, 999)
                    self.assertEqual(before, settings.secret(app / "app_db"))
                    self.assertEqual(before, settings.secret(root / "backup-auth/app_db"))
                    self.assertNotEqual(before, settings.secret(root / "bootstrap/postgres_admin"))
                    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
                    ctx.load_cert_chain(app/"localhost.crt",app/"localhost.key")
                    subprocess.run(["openssl", "verify", "-CAfile", app/"localhost.crt",
                                    "-verify_hostname", "localhost", app/"localhost.crt"],
                                   check=True,stdout=subprocess.DEVNULL)
                    (root/"bootstrap/app_db").unlink()
                    with self.assertRaises(RuntimeError):
                        bootstrap.initialize(root)
            finally:
                os.umask(previous)

    def test_local_enrollment_does_not_contact_device(self):
        import base64
        import hashlib
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Synthetic, local-only public-key line, never an auth attempt.
            blob = os.urandom(50)
            public_key = root/"public"
            public_key.write_text("192.0.2.1 ssh-rsa "+base64.b64encode(blob).decode()+"\n")
            pin = "SHA256:"+base64.b64encode(hashlib.sha256(blob).digest()).decode().rstrip("=")
            olt = dict(settings.AMARO, id="test", host="192.0.2.1", fingerprint=pin)
            with patch("premium.enroll.prompt", side_effect=lambda label: secrets.token_urlsafe(16)):
                enroll_device(olt, public_key, root)
            settings.credentials(olt, root)
            with self.assertRaises(FileExistsError):
                enroll_device(olt, public_key, root)

    def test_mcp_subprocess(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "lab.db"
            svc = laboratory(db)
            write_private(Path(tmp)/"mcp.json", json.dumps(account(svc,"viewer")))
            env = dict(os.environ, PREMIUM_SQLITE=str(db), PREMIUM_POSTGRES="0",
                       SECRETS_DIR=tmp, READ_ONLY="true")
            msgs = [{"id":1,"method":"initialize"}, {"method":"notifications/initialized"},
                    {"id":2,"method":"tools/call","params":{"name":"list_olts"}}]
            payload = "".join(json.dumps(dict(r,jsonrpc="2.0"))+"\n" for r in msgs)
            res = subprocess.run([sys.executable, "-m", "premium.mcp"], text=True, input=payload,
                                 capture_output=True,env=env,timeout=20,check=True)
            self.assertFalse(res.stderr)
            output = [json.loads(line) for line in res.stdout.splitlines()]
            self.assertEqual(len(output), 2)
            self.assertEqual(json.loads(output[1]["result"]["content"][0]["text"])[0]["id"],"amaro")
            self.assertEqual(svc.db.audits()[0]["action"],"logout")

    def test_docker_mounts_and_bindings(self):
        import yaml
        compose = yaml.safe_load((settings.ROOT/"compose.yaml").read_text())
        services = compose["services"]
        self.assertTrue(compose["networks"]["database"]["internal"])
        self.assertEqual(services["prepare"]["network_mode"], "none")
        for name, service in services.items():
            if name != "panel":
                self.assertNotIn("ports", service)
            else:
                self.assertTrue(service["ports"][0].startswith("127.0.0.1:"))
            self.assertFalse(service.get("privileged"))
            self.assertNotIn("docker.sock", str(service))
        self.assertFalse(any("devices:" in v for v in services["mcp"]["volumes"]))
        self.assertFalse(any("devices:" in v for v in services["backup"]["volumes"]))
        self.assertTrue(services["panel"]["read_only"])
        self.assertEqual(services["db"]["networks"],["database"])

    def test_reconciliation_never_reports_a_fixture_as_production(self):
        from premium.reconcile import report, PONS, MODELS
        svc = laboratory()
        self.assertEqual(sum(PONS), sum(MODELS.values()))
        self.assertEqual(sum(PONS),279)
        with self.assertRaises(ValueError):
            report(svc)
        svc.inventory.failure("amaro", "coleta indisponível")
        svc.simulated = False
        with self.assertRaises(ValueError):
            report(svc)
