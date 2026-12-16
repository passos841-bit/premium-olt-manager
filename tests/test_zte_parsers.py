"""Testes herméticos do protocolo com medições históricas e terminal simulado."""
import unittest

from premium.zte import fixture, parsers as p
from premium.zte.collector import _read_inventory
from premium.zte.simulator import SimulatedOLT


class Parsers(unittest.TestCase):
    def test_historical_references(self):
        data = fixture()
        self.assertEqual(len(data["cards"]), 7)
        self.assertEqual(data["cards"][1]["status"], "NOPOWER")
        self.assertEqual(data["cards"][2]["actual"], "GTGHG")
        self.assertEqual(len(data["ports"]), 16)
        self.assertEqual([r["pon"] for r in data["ports"] if r["admin"] == "disabled"],
                         [f"1/8/{port}" for port in range(11, 16)])
        for onu, expected in zip(data["onus"], (
            (48, "INVP0000A002", -20.557, 2.609, 23.166, 6.664, -17.774, 24.438),
            (52, "MSTC0000A003", -24.430, 1.917, 26.347, 6.660, -18.478, 25.138),
        ), strict=True):
            keys = ("onu_id", "serial", "olt_rx", "onu_tx", "up_loss", "olt_tx", "onu_rx", "down_loss")
            self.assertEqual(tuple(onu[k] for k in keys), expected)
            self.assertAlmostEqual(onu["up_loss"], onu["onu_tx"] - onu["olt_rx"])
            self.assertAlmostEqual(onu["down_loss"], onu["olt_tx"] - onu["onu_rx"])
            self.assertEqual(onu["state"], "working")
            self.assertEqual(onu["template"], "veip-v1")
            self.assertEqual((onu["upload"], onu["download"]), ("SMARTOLT-1G-UP", "SMARTOLT-1G-DOWN"))
            self.assertEqual((onu["vlan"], onu["user_vlan"]), (10, 10))

    def test_pending_empty_is_explicit(self):
        self.assertEqual(p.pending("%Code 62310-GPONSRV : No related information to show."), [])
        for wrong in ("", "%Code 62310", "%Code 123 : error", "gpon-onu_1/8/1:1 TEST00000001"):
            with self.subTest(wrong=wrong), self.assertRaises(p.Incomplete):
                p.pending(wrong)

    def test_new_models(self):
        source = SimulatedOLT()
        source.responses["show onu-type gpon"] = "ONU type name: TEST-HGU"
        models = _read_inventory(source, {}, 0, 2)["models"]
        self.assertEqual(models, [{"name": "TEST-HGU"}, {"name": "HGU-MITRA/ASKY"}])
        self.assertEqual(p.models("Name Type\nZTE-F600 gpon"), [{"name": "ZTE-F600"}])

    def test_states_with_and_without_o7(self):
        raw = """OnuIndex Admin State OMCC State Phase State Channel
1/8/1:1 enable disable LOS 1
1/8/1:2 enable disable DyingGasp 1
1/8/1:3 enable disable syncMib 1
1/8/1:4 enable disable offline 1
ONU Number: 0/4"""
        self.assertEqual([r["state"] for r in p.states(raw, "1/8/1").values()],
                         ["LOS", "DyingGasp", "unknown", "offline"])
        self.assertEqual(p.states("1/8/1:1 enable enable operation working", "1/8/1")[1]["state"],
                         "working")
        for text in (raw.replace("0/4", "0/5"), raw.replace("1/8/1:1", "1/8/2:1"),
                     raw.replace("1/8/1:2", "1/8/1:1"), raw + "\n1/8/1:5 enable"):
            with self.assertRaises(p.Incomplete):
                p.states(text, "1/8/1")

    def test_baseinfo_wrapped_type_column(self):
        raw = ("OnuIndex            Type        Mode    AuthInfo                State\n"
               "-------------------------------------------------------------------\n"
               "gpon-onu_1/8/1:1    HGU-MITRA   sn      SN:ZTEGC0000001         ready\n"
               "gpon-onu_1/8/1:2    HGU-MITRA/A sn      SN:ZTEGC0000002         ready\n"
               "                    SKY                                         \n"
               "gpon-onu_1/8/1:3    HGU-MITRA/A sn      SN:ZTEGC0000003         ready\n \n"
               "                             SKY                                         \n"
               "gpon-onu_1/8/1:4    HGU-MITRA/A sn      SN:ZTEGC0000004         ready\n"
               "SKY\n")
        result = p.baseinfo(raw, "1/8/1")
        self.assertEqual((result[1]["model"], result[2]["model"]), ("HGU-MITRA", "HGU-MITRA/ASKY"))
        self.assertEqual(result[3]["model"], "HGU-MITRA/ASKY")
        self.assertEqual(result[4]["model"], "HGU-MITRA/ASKY")

    def test_tcont_v48_six_columns(self):
        raw = ("Profile name :default  \n Type           FBW(kbps)   ABW(kbps)   MBW(kbps)   PRIORITY   WEIGHT    \n"
               " 1              10000       0           0           N/A         N/A         \n \n"
               "Profile name :SMARTOLT-IPTV-10M-UP  \n Type           FBW(kbps)   ABW(kbps)   MBW(kbps)   PRIORITY   WEIGHT    \n"
               " 5              512         1024        11264       N/A         N/A         \n")
        profiles = p.profiles(raw, "up")
        self.assertEqual([x["name"] for x in profiles], ["default", "SMARTOLT-IPTV-10M-UP"])
        self.assertEqual((profiles[1]["type"], profiles[1]["fbw"], profiles[1]["mbw"]), (5, 512, 11264))

    def test_profiles_and_units(self):
        sample = fixture()
        self.assertEqual(sample["profiles"][0]["mbw"], 1048064)
        self.assertEqual(sample["profiles"][1]["pbs"], 1023)
        raw = """Profile name: default
 SIR: 9953280(kbps)
 PIR: 9953280(kbps)
 CBS: default
 PBS: default
Profile name: TEST
 SIR: 4048(kbps)
 PIR: 5056(kbps)
 CBS: 99(bytes)
 PBS: 100(bytes)"""
        profiles = p.profiles(raw, "down")
        self.assertEqual(profiles[0]["pbs"], "default")
        self.assertEqual(profiles[1]["sir"], 4048)
        self.assertEqual(p.profiles("Name Type FBW ABW MBW\ntest 5 64 64 209664", "up")[0]["type"], 5)
        with self.assertRaises(p.Incomplete):
            p.profiles(raw.rsplit("\n", 1)[0], "down")

    def test_config_whitelists_and_service_mapping(self):
        raw = """interface gpon-onu_1/8/1:3
 name Cliente ABC
 tcont 1 profile TEST-200M-UP
 gemport 1 traffic-limit downstream
   TEST-200M-DOWN
 service-port 1 vport 1 user-vlan 10
   vlan 908
 service-port 2 vport 2 user-vlan 10 vlan 1108
 private-data never-store
!"""
        details = p.interface(raw, "1/8/1:3")
        self.assertEqual(details["download"], "TEST-200M-DOWN")
        self.assertEqual(details["name"], "Cliente ABC")
        self.assertEqual((details["user_vlan"], details["vlan"]), (10, 908))
        self.assertEqual(details["services"][1]["vlan"], 1108)
        self.assertNotIn("never-store", str(details))
        with self.assertRaises(p.Incomplete):
            p.interface(raw, "1/8/1:33")
        self.assertEqual(p.vlans("vlan database\n vlan 10,908,1107-1112\n" + raw),
                         {10, 908, 1107, 1108, 1109, 1110, 1111, 1112})
        for invalid in ("service-port 1 vport 1 user-vlan 10 vlan 908", "vlan 0", "vlan 10-4095"):
            with self.assertRaises(p.Incomplete):
                p.vlans(invalid)

    def test_omci_does_not_guess_from_serial(self):
        raw = """pon-onu-mng gpon-onu_1/8/1:3
 switchport-bind switch_0/1 iphost 1
 switchport-bind switch_0/1 veip 1
 gemport 1 flow 1
 dhcp-ip ethuni eth_0/1 from-onu"""
        self.assertEqual(p.omci(raw, "1/8/1:3"), "flow-1ge-v1")
        raw += "\n dhcp-ip ethuni eth_0/2 from-onu"
        self.assertIsNone(p.omci(raw, "1/8/1:3"))
        raw += "\n dhcp-ip ethuni eth_0/3 from-onu\n dhcp-ip ethuni eth_0/4 from-onu"
        self.assertEqual(p.omci(raw, "1/8/1:3"), "flow-v1")

    def test_impossible_power_is_discarded_and_the_attenuation_is_never_taken_as_power(self):
        # Formato observado na C300 AMARO; o +8.164 é o valor devolvido logo após um reprovisionamento.
        raw = (" up      Rx :-19.004(dbm)      Tx:2.640(dbm)        21.644(dB)\n\n"
               " down    Tx :6.446(dbm)        Rx:-17.472(dbm)      23.918(dB)\n")
        good = p.optical(raw)
        self.assertEqual((good["olt_rx"], good["onu_tx"], good["olt_tx"], good["onu_rx"]),
                         (-19.004, 2.64, 6.446, -17.472))
        bad = p.optical(raw.replace("-17.472", "8.164"))
        self.assertNotIn("onu_rx", bad)
        self.assertNotIn("down_loss", bad)
        self.assertEqual((bad["olt_rx"], bad["olt_tx"], bad["up_loss"]), (-19.004, 6.446, 21.644))
        port = ("Onu                 Rx power\n------------------------------------\n"
                "gpon-onu_1/8/16:1   8.164(dbm)\ngpon-onu_1/8/16:2   -17.448(dbm)\n")
        self.assertEqual(p.rx_power(port, "1/8/16"), {1: None, 2: -17.448})

    def test_incomplete_optical_reading(self):
        raw = "up Rx : -20.557(dbm) Tx:2.609(dbm) 23.166(dB)"
        with self.assertRaises(p.Incomplete):
            p.optical(raw)
        self.assertEqual(p.optical("up Rx:N/A"), {})

    def test_snapshot_is_atomic_across_queries(self):
        for command, needle in [
            ("show running-config interface gpon-olt_1/8/1", "sn MSTC0000A003"),
            ("show gpon onu baseinfo gpon-olt_1/8/1", "SN:MSTC0000A003"),
            ("show gpon onu state gpon-olt_1/8/1", "2/2"),
        ]:
            source = SimulatedOLT()
            source.responses[command] = source.responses[command].replace(needle, "invalid")
            with self.assertRaises(p.Incomplete):
                _read_inventory(source, {}, 0, 2)

    def test_incremental_reads_do_not_clear_unsampled_data(self):
        source = SimulatedOLT()
        snapshot = _read_inventory(source, fixture(), 1, 1)
        self.assertNotIn("show running-config", source.commands)
        self.assertNotIn("show pon power attenuation gpon-onu_1/8/1:48", source.commands)
        self.assertNotIn("optical_at", snapshot["onus"][0])
        self.assertNotIn("vlan", snapshot["onus"][0])
        self.assertIn("optical_at", snapshot["onus"][1])
        self.assertTrue(snapshot["vlans"][0]["used"])
        self.assertFalse(snapshot["vlans"][1]["used"])
        self.assertFalse(any("gpon-olt_1/8/11" in c and "baseinfo" in c for c in source.commands))
        previous = fixture()
        previous["ports"].append(dict(pon="1/9/1"))
        with self.assertRaises(p.Incomplete):
            _read_inventory(SimulatedOLT(), previous, 1, 1)
