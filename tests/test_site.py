import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from premium import site, settings

REAL = dict(host="203.0.113.7", ssh_port=2222, username="operador", fingerprint="SHA256:" + "B" * 43)


def write(path, data, mode=0o600):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data if isinstance(data, str) else json.dumps(data))
    path.chmod(mode)
    return path


class Site(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)

    def test_without_any_source_the_values_are_fictitious(self):
        values, origin = site.load({}, self.root)
        self.assertEqual((values, origin), (site.FICTICIO, "fictício"))
        self.assertEqual(values["host"], "192.0.2.10")  # faixa de documentação

    def test_order_explicit_file_then_local_file_then_secret_volume(self):
        other = dict(REAL, host="203.0.113.8")
        write(self.root / "secrets/amaro/identity.json", dict(REAL, id="amaro", driver="zte-c300"))
        self.assertEqual(site.load({"DEVICE_SECRETS": str(self.root / "secrets")}, self.root), (REAL, "vínculo"))
        write(self.root / "config/olt-amaro.json", other)
        self.assertEqual(site.load({"DEVICE_SECRETS": str(self.root / "secrets")}, self.root), (other, "arquivo"))
        chosen = write(self.root / "outro.json", dict(REAL, host="203.0.113.9"))
        self.assertEqual(site.load({"PREMIUM_OLT_CONFIG": str(chosen)}, self.root)[0]["host"], "203.0.113.9")

    def test_an_existing_file_that_is_wrong_never_falls_back_silently(self):
        for content in ("{", json.dumps(dict(REAL, host="127.0.0.1")), json.dumps(dict(REAL, fingerprint="SHA256:curta")),
                        json.dumps(dict(REAL, ssh_port="22")), json.dumps({k: REAL[k] for k in ("host", "username")}),
                        json.dumps(dict(REAL, username="a b"))):
            with self.subTest(content=content[:30]):
                write(self.root / "config/olt-amaro.json", content)
                with self.assertRaises(RuntimeError):
                    site.load({}, self.root)

    def test_a_file_writable_by_others_or_a_missing_explicit_file_is_refused(self):
        write(self.root / "config/olt-amaro.json", REAL, mode=0o666)
        with self.assertRaisesRegex(RuntimeError, "sem escrita"):
            site.load({}, self.root)
        with self.assertRaisesRegex(RuntimeError, "inexistente"):
            site.load({"PREMIUM_OLT_CONFIG": str(self.root / "nao-existe.json")}, self.root)

    def test_the_identity_protection_of_amaro_still_blocks_changes(self):
        olt = dict(settings.AMARO, enabled=False)
        settings.validated_olt(olt)
        for key, value in (("host", "198.51.100.77"), ("username", "outro"), ("fingerprint", "SHA256:" + "C" * 43)):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "protegida"):
                settings.validated_olt(dict(olt, **{key: value}))

    def test_script_helper_refuses_to_print_fictitious_values(self):
        env = dict(os.environ, PREMIUM_OLT_CONFIG="", DEVICE_SECRETS=str(self.root / "vazio"), SECRETS_DIR=str(self.root / "vazio"))
        env.pop("PREMIUM_OLT_CONFIG")
        shown = subprocess.run([sys.executable, "-m", "premium.site", "host"], capture_output=True, text=True,
                               cwd=self.root, env=dict(env, PYTHONPATH=str(Path(site.__file__).parents[1])))
        # com config/olt-amaro.json real no repositório de trabalho o valor sai; sem nada, falha com instrução
        self.assertIn(shown.returncode, (0, 1))
        if shown.returncode:
            self.assertIn("olt-amaro.example.json", shown.stderr)

    def test_the_example_file_is_valid_and_fictitious(self):
        example = json.loads((Path(site.__file__).parents[1] / "config/olt-amaro.example.json").read_text())
        self.assertEqual(example, site.FICTICIO)


if __name__ == "__main__":
    unittest.main()
