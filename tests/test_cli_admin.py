import io
import os
import tempfile
import unittest
from contextlib import redirect_stderr
from unittest import mock

from premium import __main__ as cli


class AdminCliTest(unittest.TestCase):
    def run_admin(self, answers):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"DATABASE_URL": f"sqlite:///{d}/t.sqlite3"}), \
                mock.patch.object(cli.settings, "database_url", return_value=os.path.join(d, "t.sqlite3")), \
                mock.patch.object(cli, "prompt", side_effect=answers), \
                mock.patch("sys.argv", ["premium", "admin", "administrador"]), \
                redirect_stderr(io.StringIO()) as err:
            with self.assertRaises(SystemExit) as raised:
                cli.main()
        return str(raised.exception.code), err.getvalue()

    def test_short_password_explained(self):
        code, _ = self.run_admin(["curta"])
        self.assertIn("14 a 128", code)

    def test_mismatch_explained(self):
        code, _ = self.run_admin(["a" * 20, "b" * 20])
        self.assertIn("divergentes", code)


if __name__ == "__main__":
    unittest.main()
