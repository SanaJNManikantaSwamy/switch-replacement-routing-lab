"""Pre- / post-change checks for a switch replacement.

Before the swap, capture from the OLD switch into checks/before/:
    show interfaces status      > show_interfaces_status.txt
    show mac address-table      > show_mac_address-table.txt
    show cdp neighbors          > show_cdp_neighbors.txt
After the swap, capture the same from the NEW switch into checks/after/, then:

    python checks/compare.py checks/before checks/after --patching migration/out/ACC-SW03_patching.csv

Every device seen before must be back, on the port the patching schedule says, in the same VLAN.
Finds: devices missing, leads patched into the wrong port (by tracking each MAC address),
VLAN mismatches, lost CDP neighbours (uplink, phones, APs) and unexpected new devices.
"""
from __future__ import annotations

import argparse
import csv
import re
import sys
from pathlib import Path

ABBR = [("TenGigabitEthernet", "Te"), ("GigabitEthernet", "Gi"), ("FastEthernet", "Fa"),
        ("Ten ", "Te"), ("Gig ", "Gi"), ("Fas ", "Fa")]


def short(name: str) -> str:
    for long, s in ABBR:
        if name.startswith(long):
            return s + name[len(long):].strip()
    return name.strip()


def parse_status(text: str) -> dict[str, dict]:
    lines = text.splitlines()
    head_i = next(i for i, l in enumerate(lines) if l.startswith("Port"))
    head = lines[head_i]
    cols = {c: head.index(c) for c in ("Port", "Name", "Status", "Vlan", "Duplex")}
    out = {}
    for l in lines[head_i + 1:]:
        if not l.strip():
            continue
        port = l[:cols["Name"]].strip()
        out[short(port)] = {"name": l[cols["Name"]:cols["Status"]].strip(),
                            "status": l[cols["Status"]:cols["Vlan"]].strip(),
                            "vlan": l[cols["Vlan"]:cols["Duplex"]].strip()}
    return out


def parse_macs(text: str) -> dict[str, tuple[str, str]]:
    """mac -> (vlan, port)"""
    out = {}
    for l in text.splitlines():
        m = re.match(r"\s*(\d+)\s+([0-9a-f]{4}\.[0-9a-f]{4}\.[0-9a-f]{4})\s+\S+\s+(\S+)", l)
        if m:
            out[m.group(2)] = (m.group(1), short(m.group(3)))
    return out


def parse_cdp(text: str) -> dict[str, str]:
    """device id -> local port"""
    out = {}
    for l in text.splitlines():
        m = re.match(r"(\S+)\s+(Fas|Gig|Ten)\s+(\d+/\d+(?:/\d+)?)\s", l)
        if m:
            out[m.group(1)] = short(f"{m.group(2)} {m.group(3)}")
    return out


def load_map(path: Path) -> dict[str, str]:
    with path.open() as f:
        return {r["old_port"]: r["new_port_cisco"] for r in csv.DictReader(f)}


def compare(before: Path, after: Path, pmap: dict[str, str]) -> list[tuple[str, str, str]]:
    """Returns (severity, port, message) findings."""
    b_st = parse_status((before / "show_interfaces_status.txt").read_text())
    a_st = parse_status((after / "show_interfaces_status.txt").read_text())
    b_mac = parse_macs((before / "show_mac_address-table.txt").read_text())
    a_mac = parse_macs((after / "show_mac_address-table.txt").read_text())
    b_cdp = parse_cdp((before / "show_cdp_neighbors.txt").read_text())
    a_cdp = parse_cdp((after / "show_cdp_neighbors.txt").read_text())
    rev = {v: k for k, v in pmap.items()}
    f: list[tuple[str, str, str]] = []

    for old, info in b_st.items():
        if info["status"] != "connected":
            continue
        new = pmap.get(old)
        if not new:
            f.append(("FAIL", old, "in use on old switch but has no port on the new switch"))
            continue
        now = a_st.get(new, {})
        if now.get("status") != "connected":
            f.append(("FAIL", new, f"was connected on {old} ({info['name']}), now {now.get('status', 'missing')}"))
        elif now.get("vlan") != info["vlan"]:
            f.append(("FAIL", new, f"VLAN {now.get('vlan')} but {old} was VLAN {info['vlan']}"))

    for mac, (vlan, old) in b_mac.items():
        want = pmap.get(old)
        got = a_mac.get(mac)
        if got is None:
            f.append(("FAIL", want or old, f"MAC {mac} (VLAN {vlan}, was on {old}) not seen on new switch - device not back"))
        elif got[1] != want:
            f.append(("FAIL", got[1], f"MAC {mac} was on {old} so expected on {want}, found on {got[1]} - "
                                      f"lead patched into the wrong port"))
        elif got[0] != vlan:
            f.append(("FAIL", got[1], f"MAC {mac} moved from VLAN {vlan} to VLAN {got[0]}"))

    for dev, old in b_cdp.items():
        want = pmap.get(old)
        got = a_cdp.get(dev)
        if got is None:
            f.append(("FAIL", want or old, f"CDP neighbour {dev} (was on {old}) missing"))
        elif got != want:
            f.append(("FAIL", got, f"CDP neighbour {dev} expected on {want}, seen on {got}"))

    for new, info in a_st.items():
        old = rev.get(new)
        if info["status"] == "connected" and (old is None or b_st.get(old, {}).get("status") != "connected"):
            f.append(("WARN", new, "device connected that was not there before - confirm it is expected"))

    # one fault often shows up several ways: keep order, drop duplicates
    seen, out = set(), []
    for x in f:
        if x not in seen:
            seen.add(x)
            out.append(x)
    return sorted(out, key=lambda x: (x[0] != "FAIL", x[1]))


def summary(before: Path, after: Path, pmap: dict[str, str], findings) -> str:
    b_st = parse_status((before / "show_interfaces_status.txt").read_text())
    a_st = parse_status((after / "show_interfaces_status.txt").read_text())
    n_b = sum(v["status"] == "connected" for v in b_st.values())
    n_a = sum(v["status"] == "connected" for v in a_st.values())
    n_mac_b = len(parse_macs((before / "show_mac_address-table.txt").read_text()))
    n_mac_a = len(parse_macs((after / "show_mac_address-table.txt").read_text()))
    fails = sum(x[0] == "FAIL" for x in findings)
    L = ["# Post-change check", "",
         f"| | Before (old switch) | After (new switch) |", "|---|---|---|",
         f"| Connected ports | {n_b} | {n_a} |", f"| MAC addresses | {n_mac_b} | {n_mac_a} |", "",
         f"**Result: {'PASS - all devices back on the right ports' if not fails else f'{fails} problem(s) to fix before closing the change'}**",
         ""]
    if findings:
        L += ["| | Port | Finding |", "|---|---|---|"] + [f"| {s} | {p} | {m} |" for s, p, m in findings]
    return "\n".join(L) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("before", type=Path)
    ap.add_argument("after", type=Path)
    ap.add_argument("--patching", type=Path, required=True, help="patching CSV from migrate.py")
    ap.add_argument("--report", type=Path, help="write the markdown report here")
    a = ap.parse_args(argv)
    pmap = load_map(a.patching)
    findings = compare(a.before, a.after, pmap)
    rep = summary(a.before, a.after, pmap, findings)
    print(rep)
    if a.report:
        a.report.write_text(rep)
    return 1 if any(x[0] == "FAIL" for x in findings) else 0


if __name__ == "__main__":
    sys.exit(main())
