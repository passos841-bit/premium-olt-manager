import copy
import unittest
from unittest.mock import patch

from premium.zte import fixture, simulate, PROTECTED
from premium.zte.driver import allow
from premium.zte.parsers import interface, omci


class Simulations(unittest.TestCase):
    def setUp(self):
        self.snapshot = fixture()
        self.plan = dict(olt_id="lab", rack=1, shelf=1, slot=8, pon="1/8/1", onu_id=1,
                         serial="TEST00000001", model="HGU-MITRA/ASKY", name="Cliente-1",
                         description="", user_vlan=20, vlan=10, upload="SMARTOLT-1G-UP",
                         download="SMARTOLT-1G-DOWN", template="veip-v1")

    def test_independent_versioned_templates(self):
        for template, ports in (("veip-v1", 0), ("flow-v1", 4), ("flow-1ge-v1", 1)):
            commands = simulate(dict(self.plan, template=template), self.snapshot)
            body = "\n".join(commands)
            self.assertNotIn("security-mgmt", body)
            self.assertNotIn("write", commands)
            self.assertEqual(commands[-1], "end")
            self.assertEqual(body.count("dhcp-ip ethuni"), ports)
            self.assertIn("service-port 1 vport 1 user-vlan 20 vlan 10", commands)
            self.assertIn("vlan 20", body)
            self.assertEqual(interface(body, "1/8/1:1")["upload"], self.plan["upload"])
            self.assertEqual(omci(body, "1/8/1:1"), template)
            for line in commands:
                with self.assertRaises(PermissionError):
                    allow(line)
        with self.assertRaises(ValueError):
            simulate(dict(self.plan, model="ONT-1GE", template="flow-v1"), self.snapshot)

    def test_injection_ranges_and_catalog(self):
        for key, values in {
            "name": ["x\nwrite", "x;quit", "a b", "", True],
            "description": ["\rwrite", "a|b", "a" * 129],
            "serial": ["TEST00000001\n", "TEST00000002", "abcd"],
            "pon": ["1/8/11", "1/8/1\n", "1/9/1", "1/8/0"],
            "shelf": [True, 0, 2], "slot": [-1, 1, "8"], "rack": [2, False],
            "model": ["Unknown", "HGU?"],
            "upload": ["SMARTOLT-1G-DOWN", "SMARTOLT-1G-UP\nwrite"],
            "download": ["SMARTOLT-1G-UP", None], "template": ["unknown", {}],
            "onu_id": [True, 48, 52, 0, 129, "1"], "vlan": [4095, 0, 777, 10.0],
            "user_vlan": [0, "1;write", -1, 4095],
        }.items():
            for value in values:
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    simulate(dict(self.plan, **{key: value}), self.snapshot)

    def test_serial_collision_even_on_a_different_port(self):
        self.snapshot["onus"].append(dict(serial=self.plan["serial"], pon="1/8/2", onu_id=2))
        with self.assertRaises(ValueError):
            simulate(self.plan, self.snapshot)
        self.snapshot["onus"].clear()
        for serial in PROTECTED:
            self.snapshot["pending"][0]["serial"] = serial
            with self.assertRaises(ValueError):
                simulate(dict(self.plan, serial=serial), self.snapshot)

    def test_incomplete_or_stale_inventory(self):
        for flag in ("partial", "stale"):
            with self.assertRaises(ValueError):
                simulate(self.plan, dict(self.snapshot, **{flag: True}))
        for collection in ("pending", "ports", "models", "profiles", "vlans"):
            with self.assertRaises(ValueError):
                simulate(self.plan, dict(self.snapshot, **{collection: []}))
        self.snapshot["pending"][0]["stale"] = True
        with self.assertRaises(ValueError):
            simulate(self.plan, self.snapshot)

    def test_failure_after_each_ack_is_side_effect_free(self):
        before = copy.deepcopy(self.snapshot)
        for position in range(len(simulate(self.plan, self.snapshot))):
            with self.assertRaisesRegex(ValueError, f"após {position} confirmações"):
                simulate(self.plan, self.snapshot, fail_at=position)
            self.assertEqual(before, self.snapshot)

    def test_reconstructed_state_must_match_plan(self):
        commands = simulate(self.plan, self.snapshot)
        for prefix, invalid in (("service-port", "service-port 1 vport 1 user-vlan 20 vlan 908"),
                                ("service internet", "service internet gemport 1 vlan 10"),
                                ("tcont", "tcont 1 profile DEFAULT")):
            changed = [invalid if line.startswith(prefix) else line for line in commands]
            with patch("premium.zte.plans._render", return_value=changed), self.assertRaises(ValueError):
                simulate(self.plan, self.snapshot)
