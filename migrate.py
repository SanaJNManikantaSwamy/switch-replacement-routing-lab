"""Switch replacement: migrate an old switch's running-config to a new switch.

    python migration/migrate.py migration/samples/ACC-SW03_2960_running-config.txt \
           --map migration/mapping.yaml --before checks/before --out migration/out

Produces, for the replacement switch:
  <host>_c9200.cfg          Cisco Catalyst 9200 config
  <host>_aruba-cx.cfg       HPE Aruba CX 6100 config (AOS-CX)
  <host>_aruba-2930f.cfg    HP / HPE Aruba 2930F config (ArubaOS-Switch, ex-ProCurve)
  <host>_patching.csv/.md   port-by-port patching schedule with cable labels (the cut-over sheet)
  <host>_review.md          everything that was NOT carried over automatically, and why
"""
from __future__ import annotations

import argparse
import csv
import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml


# ---------------------------------------------------------------- model
@dataclass
class Port:
    name: str
    description: str = ""
    mode: str = "access"
    access_vlan: int = 1
    voice_vlan: int | None = None
    native_vlan: int | None = None
    allowed: str | None = None
    shutdown: bool = False
    port_security: bool = False
    sticky: bool = False
    violation: str | None = None
    portfast: bool = False
    bpduguard: bool = False
    qos_trust_phone: bool = False
    leftovers: list[str] = field(default_factory=list)

    @property
    def patch_panel(self) -> str:
        m = re.search(r"\b(PP\d+-\d+|FP\d+-\d+)\b", self.description)
        return m.group(1) if m else ""

    @property
    def needs_poe(self) -> bool:
        return bool(re.search(r"\b(CAM|AP|Phone)\b", self.description, re.I)) or self.voice_vlan is not None

    @property
    def vlans(self) -> str:
        if self.mode == "trunk":
            return f"trunk native {self.native_vlan or 1} allowed {self.allowed or 'all'}"
        return f"{self.access_vlan}" + (f" + voice {self.voice_vlan}" if self.voice_vlan else "")


@dataclass
class Switch:
    hostname: str = ""
    vlans: dict[int, str] = field(default_factory=dict)
    ports: dict[str, Port] = field(default_factory=dict)
    mgmt_vlan: int | None = None
    mgmt_ip: str | None = None
    mgmt_mask: str | None = None
    gateway: str | None = None
    domain: str | None = None
    ntp: list[str] = field(default_factory=list)
    logging: list[str] = field(default_factory=list)
    review: list[tuple[str, str]] = field(default_factory=list)   # (line, reason)


# Lines we understand and deliberately do not carry over, with the reason
DROP_GLOBAL = {
    r"^version ": "IOS version line - set by the new switch",
    r"^mls qos$": "2960 QoS model (mls qos) does not exist on Catalyst 9000; replaced by 'auto qos voip cisco-phone' on phone ports",
    r"^enable secret": "Password hash not copied - set a new type 9 secret on the new switch",
    r"^username .* secret": "Local user re-created with a new type 9 secret (hash not copied)",
    r"^snmp-server community": "SNMP v1/v2c community found - replaced with SNMPv3 (security finding on the old switch)",
    r"^service ": None, r"^spanning-tree ": None, r"^ip ssh version": None, r"^hostname": None,
    r"^vlan \d+": None, r"^ip domain-name": None, r"^ip default-gateway": None, r"^ntp server": None,
    r"^logging host": None, r"^line ": None, r"^end$": None, r"^interface": None, r"^!": None,
}
DROP_PORT = {
    r"^mls qos trust (cos|dscp)": "2960 QoS trust - Catalyst 9000 trusts DSCP by default",
    r"^srr-queue": "2960 egress queue tuning - not applicable on Catalyst 9000 (auto qos applied instead)",
    r"^priority-queue out": "2960 priority queue - handled by auto qos on Catalyst 9000",
}


def parse(text: str) -> Switch:
    sw = Switch()
    block, cur_vlan, port = None, None, None
    for raw in text.splitlines():
        line = raw.rstrip()
        if not line.strip() or line.strip().startswith("!"):
            continue
        indented = line.startswith(" ")
        s = line.strip()
        if not indented:
            block, port, cur_vlan = None, None, None
            if m := re.match(r"hostname (\S+)", s):
                sw.hostname = m.group(1)
            elif m := re.match(r"vlan (\d+)$", s):
                cur_vlan, block = int(m.group(1)), "vlan"
                sw.vlans[cur_vlan] = f"VLAN{cur_vlan:04d}"
            elif m := re.match(r"interface Vlan(\d+)", s):
                block, sw.mgmt_vlan = "svi", int(m.group(1))
            elif m := re.match(r"interface (\S+)", s):
                port = sw.ports.setdefault(m.group(1), Port(m.group(1)))
                block = "port"
            elif m := re.match(r"ip default-gateway (\S+)", s):
                sw.gateway = m.group(1)
            elif m := re.match(r"ip domain-name (\S+)", s):
                sw.domain = m.group(1)
            elif m := re.match(r"ntp server (\S+)", s):
                sw.ntp.append(m.group(1))
            elif m := re.match(r"logging host (\S+)", s):
                sw.logging.append(m.group(1))
            else:
                _classify_global(sw, s)
            continue

        if block == "vlan" and (m := re.match(r"name (\S+)", s)):
            sw.vlans[cur_vlan] = m.group(1)
        elif block == "svi":
            if m := re.match(r"ip address (\S+) (\S+)", s):
                sw.mgmt_ip, sw.mgmt_mask = m.group(1), m.group(2)
            elif s in ("no ip address", "shutdown"):
                if sw.mgmt_ip is None:
                    sw.mgmt_vlan = None   # Vlan1 shut / unused
        elif block == "port":
            _port_line(sw, port, s)
    return sw


def _classify_global(sw: Switch, s: str) -> None:
    for pat, reason in DROP_GLOBAL.items():
        if re.match(pat, s):
            if reason:
                sw.review.append((s if "secret" not in s else re.sub(r"secret.*", "secret <hash removed>", s), reason))
            return
    sw.review.append((s, "Not recognised - check manually whether the new switch needs it"))


def _port_line(sw: Switch, p: Port, s: str) -> None:
    rules = [
        (r"description (.*)", lambda m: setattr(p, "description", m.group(1))),
        (r"switchport mode (access|trunk)", lambda m: setattr(p, "mode", m.group(1))),
        (r"switchport access vlan (\d+)", lambda m: setattr(p, "access_vlan", int(m.group(1)))),
        (r"switchport voice vlan (\d+)", lambda m: setattr(p, "voice_vlan", int(m.group(1)))),
        (r"switchport trunk native vlan (\d+)", lambda m: setattr(p, "native_vlan", int(m.group(1)))),
        (r"switchport trunk allowed vlan (\S+)", lambda m: setattr(p, "allowed", m.group(1))),
        (r"shutdown$", lambda m: setattr(p, "shutdown", True)),
        (r"switchport port-security$", lambda m: setattr(p, "port_security", True)),
        (r"switchport port-security mac-address sticky", lambda m: setattr(p, "sticky", True)),
        (r"switchport port-security violation (\S+)", lambda m: setattr(p, "violation", m.group(1))),
        (r"spanning-tree portfast", lambda m: setattr(p, "portfast", True)),
        (r"spanning-tree bpduguard enable", lambda m: setattr(p, "bpduguard", True)),
        (r"mls qos trust device cisco-phone", lambda m: setattr(p, "qos_trust_phone", True)),
    ]
    for pat, act in rules:
        if m := re.match(pat, s):
            act(m)
            return
    for pat, reason in DROP_PORT.items():
        if re.match(pat, s):
            sw.review.append((f"{p.name}: {s}", reason))
            return
    p.leftovers.append(s)
    sw.review.append((f"{p.name}: {s}", "Not recognised - check manually"))


# ---------------------------------------------------------------- interface mapping
def build_map(sw: Switch, mapping: dict) -> dict[str, dict[str, str]]:
    """old port -> {'cisco': new name, 'aruba': new name} using the regex rules in mapping.yaml."""
    out = {}
    for old in sw.ports:
        for rule in mapping["interfaces"]:
            m = re.fullmatch(rule["old"], old)
            if m:
                n = int(m.group(1))
                if "TenGigabit" in rule["cisco"] and not sw.ports[old].shutdown:
                    sw.review.append((f"{old}: {sw.ports[old].description}",
                                      "Uplink moves to an SFP+ port: fit an SFP that matches the fibre type and the "
                                      "core switch port speed (1G vs 10G) before the window"))
                out[old] = {"cisco": rule["cisco"].format(n=n),
                            "aruba": rule["aruba"].format(n=n + rule.get("aruba_offset", 0))}
                break
        else:
            sw.review.append((old, "No mapping rule for this interface - not migrated"))
    return out


# ---------------------------------------------------------------- renderers
def render_cisco(sw: Switch, pmap: dict, mapping: dict) -> str:
    L = [f"! {sw.hostname} - replacement {mapping['new_model_cisco']}",
         f"! Migrated from {mapping['old_model']} by migrate.py - review {sw.hostname}_review.md before loading",
         f"hostname {sw.hostname}", "service timestamps log datetime msec localtime", "service password-encryption",
         "no ip http server", "no ip http secure-server"]
    if sw.domain:
        L.append(f"ip domain-name {sw.domain}")
    L += ["ip ssh version 2", "username netadmin privilege 15 algorithm-type scrypt secret <SET-ON-INSTALL>",
          "spanning-tree mode rapid-pvst", "spanning-tree portfast bpduguard default", "!"]
    for vid, name in sorted(sw.vlans.items()):
        L += [f"vlan {vid}", f" name {name}"]
    L.append("!")
    for old, p in sw.ports.items():
        if old not in pmap:
            continue
        L.append(f"interface {pmap[old]['cisco']}")
        L.append(f" description {p.description}" if p.description else " no description")
        if p.mode == "trunk":
            L += [" switchport mode trunk", f" switchport trunk native vlan {p.native_vlan or 1}"]
            if p.allowed:
                L.append(f" switchport trunk allowed vlan {p.allowed}")
            L.append(" switchport nonegotiate")
        else:
            L += [" switchport mode access", f" switchport access vlan {p.access_vlan}"]
            if p.voice_vlan:
                L += [f" switchport voice vlan {p.voice_vlan}", " auto qos voip cisco-phone"]
        if p.port_security:
            L += [" switchport port-security", " switchport port-security maximum 1"]
            if p.sticky:
                L.append(" switchport port-security mac-address sticky")
            if p.violation:
                L.append(f" switchport port-security violation {p.violation}")
        if p.portfast:
            L.append(" spanning-tree portfast")
        if p.bpduguard:
            L.append(" spanning-tree bpduguard enable")
        if p.needs_poe and not p.shutdown:
            L.append(" power inline auto")
        L.append(" shutdown" if p.shutdown else " no shutdown")
        L.append("!")
    if sw.mgmt_vlan and sw.mgmt_ip:
        L += [f"interface Vlan{sw.mgmt_vlan}", f" ip address {sw.mgmt_ip} {sw.mgmt_mask}", " no shutdown", "!",
              "interface Vlan1", " no ip address", " shutdown", "!"]
    if sw.gateway:
        L.append(f"ip default-gateway {sw.gateway}")
    L += [f"ntp server {n}" for n in sw.ntp] + [f"logging host {h}" for h in sw.logging]
    L += ["snmp-server group NETMON v3 priv", "snmp-server user netmon NETMON v3 auth sha <SET> priv aes 128 <SET>",
          "line vty 0 15", " transport input ssh", " login local", " exec-timeout 10 0", "!", "end"]
    return "\n".join(L) + "\n"


def render_aruba(sw: Switch, pmap: dict, mapping: dict) -> str:
    L = [f"! {sw.hostname} - replacement {mapping['new_model_aruba']} (AOS-CX)",
         f"! Migrated from {mapping['old_model']} by migrate.py - review {sw.hostname}_review.md before loading",
         f"hostname {sw.hostname}", "user admin group administrators password plaintext <SET-ON-INSTALL>",
         "ssh server vrf default", "spanning-tree", "spanning-tree mode rpvst"]
    if sw.ntp:
        L += [f"ntp server {n} iburst" for n in sw.ntp] + ["ntp enable"]
    L += [f"logging {h}" for h in sw.logging]
    L.append("!")
    for vid, name in sorted(sw.vlans.items()):
        L += [f"vlan {vid}", f"    name {name}"]
    L.append("!")
    for old, p in sw.ports.items():
        if old not in pmap:
            continue
        L.append(f"interface {pmap[old]['aruba']}")
        L.append("    shutdown" if p.shutdown else "    no shutdown")
        if p.description:
            L.append(f"    description {p.description}")
        L.append("    no routing")
        if p.mode == "trunk":
            L += [f"    vlan trunk native {p.native_vlan or 1}", f"    vlan trunk allowed {p.allowed or 'all'}"]
        elif p.voice_vlan:
            # AOS-CX: data VLAN untagged (native), voice VLAN tagged
            L += [f"    vlan trunk native {p.access_vlan}", f"    vlan trunk allowed {p.access_vlan},{p.voice_vlan}"]
        else:
            L.append(f"    vlan access {p.access_vlan}")
        if p.portfast:
            L.append("    spanning-tree port-type admin-edge")
        if p.bpduguard:
            L.append("    spanning-tree bpdu-guard")
        if p.port_security:
            L += ["    port-access port-security enable", "    port-access port-security client-limit 1"]
            if p.sticky:
                L.append("    port-access port-security mac-address sticky")
        L.append("!")
    if sw.mgmt_vlan and sw.mgmt_ip:
        prefix = sum(bin(int(o)).count("1") for o in sw.mgmt_mask.split("."))
        L += [f"interface vlan {sw.mgmt_vlan}", f"    ip address {sw.mgmt_ip}/{prefix}", "!"]
    if sw.gateway:
        L.append(f"ip route 0.0.0.0/0 {sw.gateway}")
    L += ["snmp-server vrf default", "snmpv3 user netmon auth sha auth-pass plaintext <SET> priv aes priv-pass plaintext <SET>"]
    return "\n".join(L) + "\n"


def _ranges(nums: list[int]) -> str:
    """[1,2,3,5,7,8] -> '1-3,5,7-8' (ArubaOS-Switch port list syntax)"""
    nums, out, i = sorted(set(nums)), [], 0
    while i < len(nums):
        j = i
        while j + 1 < len(nums) and nums[j + 1] == nums[j] + 1:
            j += 1
        out.append(str(nums[i]) if i == j else f"{nums[i]}-{nums[j]}")
        i = j + 1
    return ",".join(out)


def render_procurve(sw: Switch, pmap: dict, mapping: dict) -> str:
    """HP ProCurve / ArubaOS-Switch (e.g. 2930F): VLAN-centric - ports are listed under each VLAN
    as untagged (access / native) or tagged (trunk / voice)."""
    port_no = {old: int(pmap[old]["aruba"].split("/")[-1]) for old in sw.ports if old in pmap}
    untagged: dict[int, list[int]] = {v: [] for v in sw.vlans}
    tagged: dict[int, list[int]] = {v: [] for v in sw.vlans}
    all_vlans = sorted(sw.vlans)
    for old, p in sw.ports.items():
        if old not in port_no:
            continue
        n = port_no[old]
        if p.mode == "trunk":
            native = p.native_vlan or 1
            untagged.setdefault(native, []).append(n)
            allowed = all_vlans if not p.allowed or p.allowed == "all" else \
                [int(x) for x in p.allowed.split(",") if x.isdigit()]
            for v in allowed:
                if v != native:
                    tagged.setdefault(v, []).append(n)
        else:
            vlan = p.access_vlan
            if p.shutdown and vlan == 1 and 999 in sw.vlans:
                vlan = 999                     # unused port: park it in the blackhole VLAN, never VLAN 1
            untagged.setdefault(vlan, []).append(n)
            if p.voice_vlan:
                tagged.setdefault(p.voice_vlan, []).append(n)
    L = [f"; {sw.hostname} - replacement {mapping.get('new_model_procurve', 'HPE Aruba 2930F-24G')} (ArubaOS-Switch)",
         f"; Migrated from {mapping['old_model']} by migrate.py - review {sw.hostname}_review.md before loading",
         f'hostname "{sw.hostname}"', "no telnet-server", "no web-management", "ip ssh",
         "password manager user-name netadmin plaintext <SET-ON-INSTALL>"]
    L += [f"sntp server priority {i + 1} {n}" for i, n in enumerate(sw.ntp)] + (["timesync sntp", "sntp unicast"] if sw.ntp else [])
    L += [f"logging {h}" for h in sw.logging]
    if sw.gateway:
        L.append(f"ip default-gateway {sw.gateway}")
    for old, p in sw.ports.items():
        if old not in port_no:
            continue
        L.append(f"interface {port_no[old]}")
        if p.description:
            L.append(f'   name "{p.description}"')
        if p.shutdown:
            L.append("   disable")
        if p.needs_poe and not p.shutdown:
            L.append("   power-over-ethernet")
        L.append("   exit")
    for v in all_vlans:
        L += [f"vlan {v}", f'   name "{sw.vlans[v]}"']
        if untagged.get(v):
            L.append(f"   untagged {_ranges(untagged[v])}")
        if tagged.get(v):
            L.append(f"   tagged {_ranges(tagged[v])}")
        if any(p.voice_vlan == v for p in sw.ports.values()):
            L.append("   voice")
        if v == sw.mgmt_vlan and sw.mgmt_ip:
            L.append(f"   ip address {sw.mgmt_ip} {sw.mgmt_mask}")
        else:
            L.append("   no ip address")
        L.append("   exit")
    L.append("vlan 1\n   no untagged " + _ranges(list(port_no.values())) + "\n   no ip address\n   exit")
    edge = [port_no[o] for o, p in sw.ports.items() if o in port_no and p.portfast]
    bpdu = [port_no[o] for o, p in sw.ports.items() if o in port_no and p.bpduguard]
    L += ["spanning-tree", "spanning-tree mode rapid-pvst"]
    if edge:
        L.append(f"spanning-tree {_ranges(edge)} admin-edge-port")
    if bpdu:
        L.append(f"spanning-tree {_ranges(bpdu)} bpdu-protection")
    for o, p in sw.ports.items():
        if o in port_no and p.port_security:
            mode = "static" if p.sticky else "continuous"
            L.append(f"port-security {port_no[o]} learn-mode {mode} address-limit 1 action send-alarm")
    L += ["snmpv3 enable", "snmpv3 only", "snmpv3 user netmon auth sha <SET> priv aes <SET>"]
    return "\n".join(L) + "\n"


def read_status(before_dir: Path | None) -> dict[str, str]:
    """'show interfaces status' from the old switch: which ports were actually in use."""
    if not before_dir or not (before_dir / "show_interfaces_status.txt").exists():
        return {}
    from checks.compare import parse_status  # noqa: E402
    return {k: v["status"] for k, v in parse_status((before_dir / "show_interfaces_status.txt").read_text()).items()}


def patching_schedule(sw: Switch, pmap: dict, status: dict[str, str]) -> list[dict]:
    rows = []
    for old, p in sw.ports.items():
        if old not in pmap:
            continue
        st = status.get(_short(old), "unknown")
        if p.shutdown:
            action = "No cable - port unused, left shut down"
        elif st == "notconnect":
            action = "Configured but nothing connected on old switch - patch only if a device is expected"
        else:
            action = f"Move patch lead from {_short(old)} to {_short(pmap[old]['cisco'])}"
        if p.needs_poe and not p.shutdown:
            action += "; PoE device - remove any PoE injector (new switch supplies power)"
        rows.append({
            "old_port": _short(old), "new_port_cisco": _short(pmap[old]["cisco"]), "new_port_aruba": pmap[old]["aruba"],
            "patch_panel": p.patch_panel, "description": p.description, "vlan": p.vlans,
            "poe": "yes" if p.needs_poe and not p.shutdown else "", "old_status": st,
            "cable_label": f"{sw.hostname}-{_short(pmap[old]['cisco'])} / {p.patch_panel}" if p.patch_panel else "",
            "action": action,
        })
    return rows


def _short(name: str) -> str:
    return (name.replace("TenGigabitEthernet", "Te").replace("GigabitEthernet", "Gi")
            .replace("FastEthernet", "Fa"))


def write_outputs(sw: Switch, pmap: dict, rows: list[dict], mapping: dict, out: Path) -> dict[str, Path]:
    out.mkdir(parents=True, exist_ok=True)
    files = {
        "cisco": out / f"{sw.hostname}_c9200.cfg",
        "aruba": out / f"{sw.hostname}_aruba-cx.cfg",
        "procurve": out / f"{sw.hostname}_aruba-2930f.cfg",
        "csv": out / f"{sw.hostname}_patching.csv",
        "md": out / f"{sw.hostname}_patching.md",
        "review": out / f"{sw.hostname}_review.md",
    }
    files["cisco"].write_text(render_cisco(sw, pmap, mapping))
    files["aruba"].write_text(render_aruba(sw, pmap, mapping))
    files["procurve"].write_text(render_procurve(sw, pmap, mapping))
    with files["csv"].open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    used = [r for r in rows if r["action"].startswith("Move")]
    md = [f"# {sw.hostname} cut-over patching schedule",
          f"{mapping['old_model']} → {mapping['new_model_cisco']} / {mapping['new_model_aruba']}. "
          f"{len(used)} leads to move, {sum(1 for r in rows if r['poe'])} PoE ports.",
          "", "Label each lead at **both ends** before unplugging (format `<switch>-<port> / <panel port>`). "
          "Tick each row as it is moved.", "",
          "| ✓ | Panel | Old port | New port | Device | VLAN | PoE | Cable label | Action |",
          "|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        md.append(f"| ☐ | {r['patch_panel']} | {r['old_port']} | {r['new_port_cisco']} | {r['description']} | "
                  f"{r['vlan']} | {r['poe']} | {r['cable_label']} | {r['action']} |")
    files["md"].write_text("\n".join(md) + "\n")
    rv = [f"# {sw.hostname} migration review", "",
          "Lines from the old config that were **not** copied as-is. Each one needs a decision before go-live.", "",
          "| Old config | Why / what was done instead |", "|---|---|"]
    # group the same command + reason across ports, e.g. "Fa0/5-8: srr-queue ..."
    grouped: dict[tuple[str, str], list[str]] = {}
    for line, reason in sw.review:
        port, _, cmd = line.partition(": ") if re.match(r"\S+Ethernet\S+: ", line) else ("", "", line)
        grouped.setdefault((cmd, reason), []).append(_short(port) if port else "")
    for (cmd, reason), ports in grouped.items():
        where = ", ".join(p for p in ports if p)
        rv.append(f"| {where + ': ' if where else ''}`{cmd}` | {reason} |")
    files["review"].write_text("\n".join(rv) + "\n")
    return files


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("config")
    ap.add_argument("--map", default=str(Path(__file__).parent / "mapping.yaml"))
    ap.add_argument("--before", help="folder with show outputs captured from the old switch")
    ap.add_argument("--out", default=str(Path(__file__).parent / "out"))
    a = ap.parse_args(argv)
    mapping = yaml.safe_load(Path(a.map).read_text())
    sw = parse(Path(a.config).read_text())
    pmap = build_map(sw, mapping)
    rows = patching_schedule(sw, pmap, read_status(Path(a.before) if a.before else None))
    files = write_outputs(sw, pmap, rows, mapping, Path(a.out))
    print(f"{sw.hostname}: {len(sw.ports)} ports, {len(sw.vlans)} VLANs migrated; "
          f"{sum(r['action'].startswith('Move') for r in rows)} leads to move; {len(sw.review)} items to review")
    for k, p in files.items():
        print(f"  {k:7s} {p}")
    return 0


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    raise SystemExit(main())
