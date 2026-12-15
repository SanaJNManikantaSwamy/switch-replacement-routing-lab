import tempfile
import unittest
from pathlib import Path

import yaml

from checks.compare import compare, parse_cdp, parse_macs, parse_status, short
from migration.migrate import _ranges, build_map, parse, patching_schedule, render_aruba, render_cisco, render_procurve

ROOT = Path(__file__).resolve().parent.parent
OLD = (ROOT / "migration/samples/ACC-SW03_2960_running-config.txt").read_text()
MAPPING = yaml.safe_load((ROOT / "migration/mapping.yaml").read_text())


class MigrationTests(unittest.TestCase):
    def setUp(self):
        self.sw = parse(OLD)
        self.pmap = build_map(self.sw, MAPPING)
        self.cisco = render_cisco(self.sw, self.pmap, MAPPING)
        self.aruba = render_aruba(self.sw, self.pmap, MAPPING)

    def test_parse(self):
        self.assertEqual(self.sw.hostname, "ACC-SW03")
        self.assertEqual(set(self.sw.vlans), {10, 20, 30, 40, 99, 999})
        self.assertEqual(len(self.sw.ports), 26)
        p5 = self.sw.ports["FastEthernet0/5"]
        self.assertEqual((p5.access_vlan, p5.voice_vlan), (10, 30))
        self.assertTrue(self.sw.ports["FastEthernet0/9"].port_security)

    def test_interface_mapping(self):
        self.assertEqual(self.pmap["FastEthernet0/7"], {"cisco": "GigabitEthernet1/0/7", "aruba": "1/1/7"})
        self.assertEqual(self.pmap["GigabitEthernet0/1"], {"cisco": "TenGigabitEthernet1/1/1", "aruba": "1/1/25"})

    def test_cisco_output(self):
        self.assertIn("interface GigabitEthernet1/0/5\n description Phone+PC Office 3 - PP1-05", self.cisco)
        self.assertIn(" auto qos voip cisco-phone", self.cisco)
        self.assertNotIn("srr-queue", self.cisco)
        self.assertNotIn("mls qos", self.cisco)
        self.assertNotIn("snmp-server community", self.cisco)
        self.assertNotIn("FastEthernet", self.cisco)
        self.assertEqual(self.cisco.count(" power inline auto"), 8)   # 4 phones, 3 cameras, 1 AP

    def test_aruba_output(self):
        self.assertIn("interface 1/1/9\n    no shutdown\n    description CAM Entrance - PP1-09", self.aruba)
        self.assertIn("    vlan trunk allowed 10,30", self.aruba)          # phone port: data + voice
        self.assertIn("interface vlan 99\n    ip address 10.99.0.13/24", self.aruba)

    def test_procurve_output(self):
        pc = render_procurve(self.sw, self.pmap, MAPPING)
        self.assertIn('hostname "ACC-SW03"', pc)
        self.assertIn('vlan 10\n   name "USERS"\n   untagged 1-8,15-16\n   tagged 12,25', pc)   # users + AP/uplink trunks
        self.assertIn('vlan 30\n   name "VOICE"\n   tagged 5-8,12,25\n   voice', pc)              # phones tagged in voice VLAN
        self.assertIn("vlan 999\n   name \"BLACKHOLE\"\n   untagged 17-26", pc)   # unused 17-24, 26 + uplink 25 native
        self.assertIn("spanning-tree 1-11,13-16 bpdu-protection", pc)
        self.assertIn("port-security 9 learn-mode static address-limit 1", pc)
        self.assertIn("interface 9\n   name \"CAM Entrance - PP1-09\"\n   power-over-ethernet", pc)
        self.assertIn("no telnet-server", pc)

    def test_ranges(self):
        self.assertEqual(_ranges([1, 2, 3, 5, 7, 8]), "1-3,5,7-8")
        self.assertEqual(_ranges([4]), "4")

    def test_review_flags(self):
        reasons = " ".join(r for _, r in self.sw.review)
        self.assertIn("SNMPv3", reasons)
        self.assertIn("SFP", reasons)

    def test_patching_schedule(self):
        status = {k: v["status"] for k, v in parse_status((ROOT / "checks/before/show_interfaces_status.txt").read_text()).items()}
        rows = {r["old_port"]: r for r in patching_schedule(self.sw, self.pmap, status)}
        self.assertTrue(rows["Fa0/1"]["action"].startswith("Move patch lead from Fa0/1 to Gi1/0/1"))
        self.assertIn("nothing connected", rows["Fa0/4"]["action"])
        self.assertIn("unused", rows["Fa0/20"]["action"])
        self.assertIn("PoE injector", rows["Fa0/9"]["action"])
        self.assertEqual(rows["Fa0/9"]["cable_label"], "ACC-SW03-Gi1/0/9 / PP1-09")


class CompareTests(unittest.TestCase):
    pmap = {f"Fa0/{i}": f"Gi1/0/{i}" for i in range(1, 25)} | {"Gi0/1": "Te1/1/1", "Gi0/2": "Te1/1/2"}

    def test_short_names(self):
        self.assertEqual(short("GigabitEthernet1/0/3"), "Gi1/0/3")
        self.assertEqual(short("Fas 0/5"), "Fa0/5")

    def test_parsers(self):
        st = parse_status((ROOT / "checks/before/show_interfaces_status.txt").read_text())
        self.assertEqual(st["Fa0/1"]["status"], "connected")
        self.assertEqual(st["Fa0/4"]["status"], "notconnect")
        self.assertEqual(st["Gi0/1"]["vlan"], "trunk")
        macs = parse_macs((ROOT / "checks/before/show_mac_address-table.txt").read_text())
        self.assertEqual(len(macs), 22)
        cdp = parse_cdp((ROOT / "checks/before/show_cdp_neighbors.txt").read_text())
        self.assertEqual(cdp["CORE-SW01"], "Gi0/1")

    def test_sample_cutover_finds_planted_faults(self):
        f = compare(ROOT / "checks/before", ROOT / "checks/after", self.pmap)
        text = "\n".join(m for _, _, m in f)
        self.assertIn("now notconnect", text)                       # camera lead on port 11 not moved
        self.assertIn("patched into the wrong port", text)          # leads 7 and 8 swapped
        self.assertEqual({p for s, p, _ in f if s == "FAIL"}, {"Gi1/0/7", "Gi1/0/8", "Gi1/0/11"})

    def test_clean_cutover_passes(self):
        # fix the two planted faults in the 'after' captures -> no findings at all
        with tempfile.TemporaryDirectory() as d:
            after = Path(d)
            src = ROOT / "checks/after"
            st = (src / "show_interfaces_status.txt").read_text().splitlines()
            st = [l.replace("notconnect   ", "connected    ") if l.startswith("Gi1/0/11 ") else l for l in st]
            (after / "show_interfaces_status.txt").write_text("\n".join(st) + "\n")
            swap = lambda t, a, b: t.replace(a, "@@").replace(b, a).replace("@@", b)
            macs = (src / "show_mac_address-table.txt").read_text()
            macs = "\n".join(swap(l, "Gi1/0/7", "Gi1/0/8") if l.rstrip().endswith(("Gi1/0/7", "Gi1/0/8")) else l
                             for l in macs.splitlines())
            macs += "\n  20    0000.5e0b.a00b    DYNAMIC     Gi1/0/11\n"
            (after / "show_mac_address-table.txt").write_text(macs)
            cdp = swap((src / "show_cdp_neighbors.txt").read_text(), "Gig 1/0/7 ", "Gig 1/0/8 ")
            (after / "show_cdp_neighbors.txt").write_text(cdp)
            self.assertEqual(compare(ROOT / "checks/before", after, self.pmap), [])

if __name__ == "__main__":
    unittest.main()
