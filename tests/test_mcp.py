import io
import json
from unittest import TestCase
from unittest.mock import patch

from premium.mcp import Server, INPUTS
from tests.helpers import laboratory, account, plan


class LocalMCP(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.service = laboratory()
        cls.tokens = {r: cls.service.auth.login(**account(cls.service, r), ip="test")
                      for r in ("operator", "viewer")}

    def start(self, role):
        self.server = Server(self.service, self.tokens[role])
        self.assertIn("error", self.rpc("tools/list"))
        result = self.rpc("initialize", protocolVersion="2025-06-18")["result"]
        self.assertEqual(result["protocolVersion"], "2025-06-18")
        self.assertIsNone(self.server.respond({"jsonrpc":"2.0","method":"notifications/initialized"}))

    def rpc(self, method, **params):
        return self.server.respond({"jsonrpc":"2.0", "id":1, "method":method, "params":params})

    def test_all_tools_no_connection_or_reservation(self):
        self.start("operator")
        listed = self.rpc("tools/list")["result"]["tools"]
        self.assertEqual(len(listed), 17)
        with patch("premium.zte.driver._Session._connect", side_effect=AssertionError):
            for item in listed:
                name = item["name"]
                params = dict(plan(), serial="INVP0000A002", period="7d") if name != "simulate_provisioning" else plan()
                args = {k: params[k] for k in INPUTS[name]}
                reply = self.rpc("tools/call", name=name, arguments=args)["result"]
                self.assertFalse(reply.get("isError"), name)
                self.assertIsNotNone(json.loads(reply["content"][0]["text"]))
        self.assertIn(1, self.service.inventory.available("amaro", "1/8/1"))
        invalid = self.rpc("tools/call", name="list_olts", arguments={"shell":"anything"})
        self.assertTrue(invalid["result"]["isError"])

    def test_no_mutations_or_admin_operations(self):
        self.start("viewer")
        for name in ("ssh", "write", "sync", "create_user", "simulate_provisioning"):
            self.assertIn("error", self.rpc("tools/call", name=name, arguments=plan()))
        self.assertEqual(len(self.rpc("tools/list")["result"]["tools"]), 16)
        self.server.token = ""
        self.assertIn("error", self.rpc("tools/list"))

    def test_stdio(self):
        stream = io.StringIO()
        Server(self.service, "").serve(io.StringIO('invalid\n{"jsonrpc":"2.0","method":"ping","id":4}\n'),stream)
        result = [json.loads(line) for line in stream.getvalue().splitlines()]
        self.assertEqual(result[0]["error"]["code"], -32700)
        self.assertEqual(result[1]["id"], 4)
