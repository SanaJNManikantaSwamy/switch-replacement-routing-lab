"""Verify the OSPF lab and run the WAN link failover drill.

    sudo python3 lab.py verify      # neighbours, routes, end-to-end pings, path taken
    sudo python3 lab.py failover    # cut the R1-R2 WAN link, measure convergence, restore it

Results are written to results/ as text so they can be attached to a change or ticket.
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

OUT = Path(__file__).resolve().parent / "results"
ROUTERS = ["r1", "r2", "r3"]
PCS = {"pc1": "10.1.0.10", "pc2": "10.2.0.10", "pc3": "10.3.0.10"}
INTERNET = "198.51.100.1"
log_lines: list[str] = []


def sh(cmd: str) -> str:
    return subprocess.run(cmd, shell=True, capture_output=True, text=True).stdout


def vty(router: str, command: str) -> str:
    return sh(f"vtysh -N {router} -c '{command}'")


def vty_json(router: str, command: str) -> dict:
    out = vty(router, command + " json")
    return json.loads(out) if out.strip() else {}


def ping(src_ns: str, dst: str, count: int = 1, wait: float = 1) -> bool:
    r = subprocess.run(["ip", "netns", "exec", src_ns, "ping", "-c", str(count), "-W", str(wait), "-q", dst],
                       capture_output=True)
    return r.returncode == 0


def path(src_ns: str, dst: str) -> list[str]:
    out = sh(f"ip netns exec {src_ns} traceroute -n -q 1 -w 1 {dst} 2>/dev/null")
    hops = []
    for line in out.splitlines()[1:]:
        parts = line.split()
        if len(parts) >= 2:
            hops.append(parts[1])
    return hops


def say(line: str = "") -> None:
    print(line)
    log_lines.append(line)


def check(name: str, ok: bool, detail: str = "") -> bool:
    say(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f"  ({detail})" if detail else ""))
    return ok


def wait_converged(timeout: float = 40) -> float:
    """Wait until every router has its OSPF neighbours FULL and routes to all three LANs."""
    start = time.monotonic()
    while time.monotonic() - start < timeout:
        ready = True
        for r in ROUTERS:
            routes = vty_json(r, "show ip route")
            if not all(p in routes for p in ("10.1.0.0/24", "10.2.0.0/24", "10.3.0.0/24", "0.0.0.0/0")):
                ready = False
        if ready:
            return round(time.monotonic() - start, 1)
        time.sleep(0.5)
    return -1


def verify() -> int:
    ok = True
    t = wait_converged()
    say(f"Converged after {t} s" if t >= 0 else "Did not converge within 40 s")
    say("OSPF adjacencies")
    expected = {"r1": 2, "r2": 2, "r3": 2}
    for r in ROUTERS:
        nbrs = vty_json(r, "show ip ospf neighbor").get("neighbors", {})
        full = [n for n, v in nbrs.items() if any("Full" in x.get("nbrState", x.get("state", "")) for x in v)]
        ok &= check(f"{r.upper()} has {expected[r]} FULL neighbours", len(full) == expected[r], ", ".join(sorted(full)))

    say("Routing tables")
    for r in ROUTERS:
        routes = vty_json(r, "show ip route")
        for prefix in ("10.1.0.0/24", "10.2.0.0/24", "10.3.0.0/24", "0.0.0.0/0"):
            ok &= check(f"{r.upper()} has a route to {prefix}", prefix in routes,
                        routes.get(prefix, [{}])[0].get("protocol", "missing") if prefix in routes else "missing")

    say("End-to-end reachability")
    for a in PCS:
        for b, ip in PCS.items():
            if a < b:
                ok &= check(f"{a} -> {b} ({ip})", ping(a, ip, 2))
        ok &= check(f"{a} -> internet ({INTERNET})", ping(a, INTERNET, 2))

    say("Path check (primary links preferred over the backup R2-R3 link)")
    p = path("pc2", PCS["pc3"])
    ok &= check("Galway -> Limerick goes via HQ (R1)", "172.16.12.1" in p, " > ".join(p))
    save("verify.txt")
    say(f"\nRESULT: {'all checks passed' if ok else 'FAILURES - see above'}")
    return 0 if ok else 1


def measure(src: str, dst: str, timeout: float = 30) -> float | None:
    start = time.monotonic()
    while time.monotonic() - start < timeout:
        if ping(src, dst, 1, 0.3):
            return round(time.monotonic() - start, 1)
        time.sleep(0.1)
    return None


def scenario(title: str, fault_cmds: list[str], restore_cmds: list[str]) -> tuple[bool, bool, float | None]:
    say(f"\n=== {title} ===")
    say(f"  before: {' > '.join(path('pc2', PCS['pc1']))}   [{route_line('r2', '10.1.0.0/24')}]")
    for c in fault_cmds:
        sh(c)
    t = measure("pc2", PCS["pc1"])
    time.sleep(1)
    now = path("pc2", PCS["pc1"])
    say(f"  FAULT -> Galway-HQ traffic restored after {t} s" if t is not None else "  FAULT -> NOT restored within 30 s")
    say(f"  during: {' > '.join(now)}   [{route_line('r2', '10.1.0.0/24')}]")
    rerouted = t is not None and "172.16.23.2" in now
    for c in restore_cmds:
        sh(c)
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline and "172.16.12.1" not in path("pc2", PCS["pc1"]):
        time.sleep(0.5)
    back = path("pc2", PCS["pc1"])
    say(f"  after restore: {' > '.join(back)}")
    return rerouted, "172.16.12.1" in back, t


def failover() -> int:
    say("WAN failover drill: Galway (pc2) to HQ (pc1); primary link R1-R2, backup via R3")
    a = scenario("Scenario 1: link down (port / fibre failure, carrier lost)",
                 ["ip -n r1 link set r1-r2 down"], ["ip -n r1 link set r1-r2 up"])
    say("  -> both routers see the interface go down, so OSPF reroutes at once")
    drop = "ip netns exec r1 iptables -{op} {chain} {d} r1-r2 -j DROP"
    rules = [("INPUT", "-i"), ("OUTPUT", "-o"), ("FORWARD", "-i"), ("FORWARD", "-o")]
    b = scenario("Scenario 2: silent failure (link stays up, provider drops all traffic)",
                 [drop.format(op="A", chain=c, d=d) for c, d in rules],
                 [drop.format(op="D", chain=c, d=d) for c, d in rules])
    say("  -> the port stays up, so OSPF only reacts when hellos stop: dead interval (4 s here, 40 s by default)")
    ok = all(a[:2]) and all(b[:2])
    say(f"\nRESULT: {'failover and fail-back OK in both scenarios' if ok else 'FAILED'} "
        f"(link down {a[2]} s, silent failure {b[2]} s)")
    save("failover.txt")
    return 0 if ok else 1


def route_line(router: str, prefix: str) -> str:
    entry = vty_json(router, f"show ip route {prefix}").get(prefix, [{}])[0]
    hops = [f"via {h.get('ip')} {h.get('interfaceName')}" for h in entry.get("nexthops", []) if h.get("active")]
    return f"{entry.get('protocol', '?')} metric {entry.get('metric', '?')} " + ", ".join(hops)


def save(name: str) -> None:
    OUT.mkdir(exist_ok=True)
    (OUT / name).write_text("\n".join(log_lines) + "\n")


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in ("verify", "failover"):
        sys.exit(__doc__)
    sys.exit(verify() if sys.argv[1] == "verify" else failover())
