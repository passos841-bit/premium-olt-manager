"""O transporte roda contra PTY local ou doubles. Nenhum soquete SSH é aberto."""
import base64
import hashlib
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock
from unittest.mock import Mock, patch

import pexpect

from premium.zte import driver, DeviceError, TransportError, collect
from premium.zte.simulator import SimulatedOLT


def _fake_keys(path):
    public_blob = secrets.token_bytes(64)
    path.write_text("192.0.2.1 ssh-rsa " + base64.b64encode(public_blob).decode() + "\n")
    return "SHA256:" + base64.b64encode(hashlib.sha256(public_blob).digest()).decode().rstrip("=")


def _pty(script):
    spawn = pexpect.spawn

    def fake(command, args, **options):
        if command != "/usr/bin/ssh":
            raise AssertionError("Executável inesperado")
        return spawn(sys.executable, ["-u", "-c", script], **options)
    return fake


class Terminal(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        file = Path(directory.name) / "known_hosts"
        self.olt = dict(host="192.0.2.1", username="test", timeout=2, driver="zte-c300",
                        ssh_port=22, legacy=True, enabled=True, known_hosts=file,
                        fingerprint=_fake_keys(file))
        self.login, self.enable = secrets.token_hex(), secrets.token_hex()

    def test_whitelist_rejects_mutations_before_connect(self):
        for command in SimulatedOLT().responses:
            driver.allow(command)
        with patch("premium.zte.driver.pexpect.spawn") as ssh:
            with driver.session(self.olt, self.login, self.enable) as terminal:
                for command in [
                    "configure terminal", "write", "enable", "exit", "show version",
                    "show card;write", "show card\n", "show gpon onu baseinfo gpon-olt_1/8/-1",
                    "show running-config interface gpon-olt_1/8/1:1",
                    "show pon power attenuation gpon-onu_1/8/1:1\rwrite", "show card | foo",
                    "show ssh\x00", "", None,
                ]:
                    with self.subTest(command=command), self.assertRaises(PermissionError):
                        terminal.read(command)
            ssh.assert_not_called()
            with self.assertRaises(ValueError):
                collect(dict(self.olt, enabled=False), self.login, self.enable, {})
            ssh.assert_not_called()

    def test_strict_pin_and_compatibility_scoped_to_one_olt(self):
        args = driver._options(self.olt, "/tmp/keys")
        self.assertIn("-oStrictHostKeyChecking=yes", args)
        self.assertIn("-oUpdateHostKeys=no", args)
        self.assertIn("-oUserKnownHostsFile=/tmp/keys", args)
        self.assertIn("-oHostKeyAlgorithms=+ssh-rsa", args)
        self.assertIn("-oCiphers=+aes128-cbc", args)
        self.assertIn("-oKexAlgorithms=diffie-hellman-group14-sha256", args)
        args = driver._options(dict(self.olt, legacy=False), "/tmp/keys")
        self.assertFalse([a for a in args if a.startswith("-oKexAlgorithms")])
        self.assertNotIn("-oHostKeyAlgorithms=+ssh-rsa", args)
        self.assertNotIn("-oCiphers=+aes128-cbc", args)
        self.assertNotIn(self.login, args)
        self.assertNotIn(self.enable, args)
        with patch("premium.zte.driver.pexpect.spawn") as ssh:
            for olt in [dict(self.olt, fingerprint="mismatch"), dict(self.olt, host="test -O"),
                        dict(self.olt, username="-oSomething"), dict(self.olt, ssh_port="22")]:
                with driver.session(olt, self.login, self.enable) as terminal:
                    with self.assertRaises(DeviceError):
                        terminal.read("show card")
            file = self.olt["known_hosts"]
            file.write_text(file.read_text() * 2)
            with driver.session(self.olt, self.login, self.enable) as terminal:
                with self.assertRaises(DeviceError):
                    terminal.read("show card")
            ssh.assert_not_called()

    def test_local_interactive_pty_enable_and_pagination(self):
        fake = _pty("""
import sys, tty, time
input("test@192.0.2.1's password: ")
assert input("\\nZXAN>") == "enable"
input("\\nPassword: ")
assert input("\\nZXAN#") == "show card"
tty.setraw(0)
print("\\r\\nshow card\\r\\n1 1 8 GTGH GTGHG 16 INSERVICE\\r\\n--More--", end="")
assert sys.stdin.read(1) == " "
print("\\r\\n1 1 10 SCXN SCXN 4 STANDBY\\r\\nZXAN#", end="")
time.sleep(1)
""")
        with patch("premium.zte.driver.pexpect.spawn", side_effect=fake) as ssh:
            with driver.session(self.olt, self.login, self.enable) as terminal:
                result = terminal.read("show card")
            self.assertEqual(ssh.call_count, 1)
        self.assertIn("INSERVICE", result)
        self.assertIn("STANDBY", result)
        self.assertNotIn("More", result)
        self.assertNotIn("show card", result)
        self.assertNotIn(self.login, result)

    def test_bad_login_no_replay_or_buffer_exposure(self):
        fake = _pty("""
value = input("Password: ")
print(value)
print("Permission denied")
""")
        with patch("premium.zte.driver.pexpect.spawn", side_effect=fake) as ssh:
            with driver.session(self.olt, self.login, self.enable) as terminal:
                with self.assertRaises(DeviceError) as failure:
                    terminal.read("show card")
            self.assertNotIn(self.login, str(failure.exception))
            self.assertNotIsInstance(failure.exception, TransportError)
            self.assertEqual(ssh.call_count, 1)

    def test_only_explicit_connection_errors_mean_transport_failure(self):
        for message, expected in (
            ("ssh: connect to host 192.0.2.1 port 22: Connection refused", TransportError),
            ("ssh: connect to host 192.0.2.1 port 22: Connection timed out", TransportError),
            ("ssh: connect to host 192.0.2.1 port 22: Network is unreachable", TransportError),
            ("ssh: connect to host 192.0.2.1 port 22: Operation not permitted", DeviceError),
            ("ssh: connect to host 192.0.2.2 port 22: Connection refused", DeviceError),
            ("Host key verification failed.", DeviceError),
            ("Permission denied", DeviceError),
        ):
            with self.subTest(message=message), patch("premium.zte.driver.pexpect.spawn") as ssh:
                ssh.return_value.before = message + "\r\n"
                ssh.return_value.expect.side_effect = pexpect.EOF(self.login)
                with driver.session(self.olt, self.login, self.enable) as terminal:
                    with self.assertRaises(DeviceError) as failure:
                        terminal.read("show card")
                    self.assertIs(type(failure.exception), expected)
                    self.assertNotIn(message, str(failure.exception))

    def test_transport_confirmed_only_after_failed_read_retry(self):
        with driver.session(self.olt, self.login, self.enable) as terminal, patch(
            "premium.zte.driver.time.sleep"
        ), patch("premium.zte.driver.pexpect.spawn") as ssh:
            first, second = Mock(), Mock()
            first.read_nonblocking.side_effect = ["partial", pexpect.TIMEOUT(self.login)]
            terminal._term = first
            second.expect.side_effect = [0, 1]
            second.read_nonblocking.side_effect = [
                "Connection to 192.0.2.1 closed by remote host.\r\n", pexpect.EOF(self.login)]
            ssh.return_value = second
            with self.assertRaises(TransportError):
                terminal.read("show card")
            self.assertEqual(ssh.call_count, 1)

    def test_fragmented_prompt_and_paging(self):
        with driver.session(self.olt, self.login, self.enable) as terminal:
            terminal._term = Mock()
            terminal._term.read_nonblocking.side_effect = [
                "show card\r\n1 1 8 GTGH GTGHG 16 INSER", "VICE\r\n--Mo", "re--",
                "\x08\x08\r\n1 1 10 SCXN SCXN 4 STANDBY\r\n", *list("ZXAN#")]
            result = terminal.read("show card")
            terminal._term.send.assert_called_once_with(" ")
            self.assertEqual(result.split(), "1 1 8 GTGH GTGHG 16 INSERVICE 1 1 10 SCXN SCXN 4 STANDBY".split())

    def test_pager_erase_keeps_the_indentation_of_the_next_line(self):
        # Formato observado na C300: --More--, sequência "\b \b" e a linha seguinte indentada.
        with driver.session(self.olt, self.login, self.enable) as terminal:
            terminal._term = Mock()
            terminal._term.read_nonblocking.side_effect = [
                "show running-config\r\ninterface gpon-olt_1/8/2\r\n  onu 1 type A sn TEST00000001\r\n --More--",
                "\x08 \x08" * 9 + "  onu 2 type A sn TEST00000002\r\n!\r\nZXAN#"]
            result = terminal.read("show running-config")
        self.assertEqual(result.split("\n")[1:3], ["  onu 1 type A sn TEST00000001", "  onu 2 type A sn TEST00000002"])

    def test_prompt_on_same_line_after_pager_erase(self):
        # Última página termina no --More--: a OLT apaga e imprime o prompt na mesma linha.
        with driver.session(self.olt, self.login, self.enable) as terminal:
            terminal._term = Mock()
            terminal._term.read_nonblocking.side_effect = [
                "show card\r\n1 1 8 GTGH GTGHG 16 INSERVICE\r\n --More--",
                " \x08\x08 \x08\x08 \x08\x08 \x08\x08 \x08\x08 \x08\x08 \x08ZXAN#"]
            result = terminal.read("show card")
            terminal._term.send.assert_called_once_with(" ")
            self.assertEqual(result.split(), "1 1 8 GTGH GTGHG 16 INSERVICE".split())

    def test_wrong_mode_or_error_never_treated_as_success(self):
        for response in ("ZXAN(config)#", "ZXAN>", "ZXAN#", "%Code 123-X: invalid\r\nZXAN#",
                         "%Code 62310-GPONSRV : No related information to show.\r\nZXAN#"):
            with self.subTest(response=response), driver.session(self.olt, self.login, self.enable) as terminal:
                terminal._term = Mock()
                terminal._term.read_nonblocking.return_value = response
                with self.assertRaises(DeviceError):
                    terminal.read("show card")
                terminal._term.sendline.assert_called_once_with("show card")
        with driver.session(self.olt, self.login, self.enable) as terminal:
            terminal._term = Mock()
            terminal._term.read_nonblocking.return_value = (
                "%Code 62310-GPONSRV : No related information to show.\r\nZXAN#")
            self.assertIn("62310", terminal.read("show gpon onu uncfg"))

    def test_one_read_retry_after_timeout_or_disconnect(self):
        for error in (pexpect.TIMEOUT, pexpect.EOF):
            for recover in (True, False):
                with self.subTest(error=error, recover=recover), driver.session(
                    self.olt, self.login, self.enable
                ) as terminal, patch("premium.zte.driver.time.sleep"):
                    first, second = Mock(), Mock()
                    first.read_nonblocking.side_effect = ["incomplete\r\n", error(self.login)]
                    terminal._term = first
                    if recover:
                        second.read_nonblocking.return_value = "complete\r\nZXAN#"
                    else:
                        second.read_nonblocking.side_effect = error(self.login)
                    with patch.object(terminal, "_connect", side_effect=lambda: setattr(terminal, "_term", second)) as reconnect:
                        if recover:
                            self.assertEqual(terminal.read("show card"), "complete")
                        else:
                            with self.assertRaises(DeviceError) as exc:
                                terminal.read("show card")
                            self.assertNotIn(self.login, str(exc.exception))
                            self.assertNotIsInstance(exc.exception, TransportError)
                        self.assertEqual(reconnect.call_count, 1)
                    first.sendline.assert_called_once_with("show card")
                    second.sendline.assert_called_once_with("show card")
                    first.close.assert_called_once()

    def test_same_device_queue_and_global_bound(self):
        order = []
        entered = threading.Event()

        def worker(device):
            with driver._turn(device):
                order.append(device)
                entered.set()

        with driver._turn("one"):
            first = threading.Thread(target=worker, args=("one",))
            first.start()
            self.assertFalse(entered.wait(0.02))
            with driver._turn("two"):
                second = threading.Thread(target=worker, args=("three",))
                second.start()
                self.assertFalse(entered.wait(0.02))
            self.assertTrue(entered.wait(1))
        first.join(1)
        second.join(1)
        self.assertEqual(order, ["three", "one"])


class CrossProcessLock(unittest.TestCase):
    """Outro processo com sessão aberta no mesmo equipamento: esperar, nunca conectar junto."""

    HOLD = ("import sys, time\nfrom pathlib import Path\nfrom premium.zte import driver\n"
            "driver._LOCK_DIR = Path(sys.argv[1])\n"
            "with driver._turn(('192.0.2.1', 22)):\n    print('presa', flush=True)\n    sys.stdin.readline()\n")

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        patcher = mock.patch.object(driver, "_LOCK_DIR", Path(folder.name))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.other = subprocess.Popen([sys.executable, "-c", self.HOLD, folder.name], stdin=subprocess.PIPE,
                                      stdout=subprocess.PIPE, text=True, cwd=Path(__file__).parents[1])
        self.addCleanup(self.other.communicate, "\n", 10)
        self.assertEqual(self.other.stdout.readline().strip(), "presa")

    def test_waits_for_the_other_process_and_then_proceeds(self):
        def release():
            self.other.stdin.write("\n")
            self.other.stdin.flush()

        threading.Timer(0.6, release).start()
        started = time.monotonic()
        with driver._turn(("192.0.2.1", 22)):
            self.assertGreaterEqual(time.monotonic() - started, 0.5)

    def test_gives_up_without_connecting_and_other_devices_are_free(self):
        with mock.patch.object(driver, "_LOCK_WAIT", 0.4):
            with self.assertRaisesRegex(driver.DeviceError, "não terminou"):
                with driver._turn(("192.0.2.1", 22)):
                    self.fail("abriu sessão simultânea")
            with driver._turn(("192.0.2.2", 22)):
                pass
