# Switch Replacement & Routing Lab

Tools and a tested lab for the two most common onsite network jobs: **replacing an access switch** without losing a single device, and keeping **multi-site routing** up when a WAN link fails.

**Stack:** Cisco IOS / IOS-XE · HPE Aruba AOS-CX · HP ArubaOS-Switch (ProCurve) · OSPF (FRRouting) · Python · Bash · Linux network namespaces · GitHub Actions

| Part | What it does |
|---|---|
| [`migration/`](migration/) | Converts an old switch's running-config (Catalyst 2960) into configs for the replacement (**Catalyst 9200**, **HPE Aruba CX 6100** or **HP / Aruba 2930F**), and builds the **port-by-port patching schedule with cable labels** for the cut-over. |
| [`checks/`](checks/) | Compares `show` outputs captured **before and after** the swap and finds missing devices, **leads patched into the wrong port**, VLAN mismatches and lost uplinks / phones / APs. |
| [`routing-lab/`](routing-lab/) | Three sites (HQ, Galway, Limerick) running **OSPF** on real routing software (FRRouting), with a default route to an ISP, backup path, verification and a **WAN failover drill**. |
| [`docs/`](docs/) | [Switch replacement runbook](docs/switch-replacement-runbook.md) (bench → site → swap → verify → rollback) and [cabling and labelling standard](docs/cabling-standard.md). |

---

## 1. Switch replacement

```bash
pip install -r requirements.txt
python migration/migrate.py migration/samples/ACC-SW03_2960_running-config.txt --before checks/before
```
```
ACC-SW03: 26 ports, 6 VLANs migrated; 15 leads to move; 19 items to review
```

Outputs in [`migration/out/`](migration/out/):
- **`ACC-SW03_c9200.cfg` / `ACC-SW03_aruba-cx.cfg` / `ACC-SW03_aruba-2930f.cfg`**: three vendor syntaxes (Cisco IOS-XE, AOS-CX, and HP's VLAN-centric ArubaOS-Switch / ProCurve with ports listed as tagged / untagged per VLAN). interfaces renamed (Fa0/x → Gi1/0/x or 1/1/x, Gi0/1 uplink → 10G SFP+), VLANs, voice VLANs, trunks, port-security, PortFast / BPDU guard, **PoE enabled on phone, camera and AP ports**, unused ports shut down, management IP, NTP, syslog, SNMPv3.
- **`ACC-SW03_patching.md`**: the cut-over sheet. One row per port: patch panel port, old port, new port, device, VLAN, PoE, **cable label** (`ACC-SW03-Gi1/0/5 / PP1-05`) and the action ("move patch lead", "nothing connected, patch only if expected", "remove PoE injector").
- **`ACC-SW03_review.md`**: everything **not** copied automatically, with the reason: 2960 QoS commands replaced by auto QoS, password hashes, an SNMP v2c community (security finding), and **the uplink needs an SFP matching the fibre and the core port speed**.

## 2. Pre- and post-change checks

Capture `show interfaces status`, `show mac address-table` and `show cdp neighbors` from the old switch before, and from the new switch after, then:

```bash
python checks/compare.py checks/before checks/after --patching migration/out/ACC-SW03_patching.csv
```

The sample "after" captures contain two classic cut-over mistakes: a camera lead that was never moved, and two phone leads swapped. Each device's **MAC address is tracked from its old port to where it actually turned up**, so the swap is caught even though both ports are "up":

| | Port | Finding |
|---|---|---|
| FAIL | Gi1/0/11 | was connected on Fa0/11 (CAM Rear door), now notconnect |
| FAIL | Gi1/0/7 | MAC 0000.5e08.a008 was on Fa0/8 so expected on Gi1/0/8, found on Gi1/0/7 - lead patched into the wrong port |
| FAIL | Gi1/0/8 | CDP neighbour SEP001122334407 expected on Gi1/0/7, seen on Gi1/0/8 |

Full report: [`checks/post_change_report.md`](checks/post_change_report.md). Exit code 1 while anything fails, so the change isn't closed early.

## 3. OSPF routing lab with WAN failover

```
                 ISP (default route)
                  |
                 R1  HQ           LAN 10.1.0.0/24
          cost 10 /  \ cost 10
                 /    \
   Galway  R2 ------------ R3  Limerick
   LAN 10.2.0.0/24  cost 50   LAN 10.3.0.0/24      (R2-R3 = backup path)
```

Three FRRouting routers and a PC at each site, built in Linux network namespaces on one machine. OSPF area 0 with point-to-point WAN links, passive LAN interfaces, link costs that keep the Galway–Limerick link as a backup, and a static default route on HQ shared to the sites with `default-information originate`.

```bash
sudo apt install frr iputils-ping traceroute
sudo routing-lab/up.sh
sudo python3 routing-lab/lab.py verify     # 22 checks: adjacencies, routes, PC-to-PC and internet reachability, path
sudo python3 routing-lab/lab.py failover   # cut the HQ-Galway link two ways, measure, restore
sudo routing-lab/down.sh
```

Failover drill results ([`routing-lab/results/failover.txt`](routing-lab/results/failover.txt)):

| Fault on the HQ–Galway WAN link | How OSPF detects it | Galway–HQ traffic restored | Path during the fault |
|---|---|---|---|
| Link down (fibre cut / port failure) | interface goes down at both ends | **0.4 s** | Galway → Limerick → HQ |
| Silent failure (link up, provider drops traffic) | hellos stop, dead interval expires (4 s here) | **3.7 s** | Galway → Limerick → HQ |

In both cases traffic returns to the primary path once the link is restored. With OSPF's default timers (10 s hello / 40 s dead) a silent failure would take about 40 s, which is why the WAN links here use tuned timers (and why BFD is used on real WANs).

## Tests and CI
`python -m unittest -v`: 12 tests (config parsing, interface mapping, Cisco, Aruba CX and ArubaOS-Switch output, review flags, patching schedule, show-output parsers, planted faults found, clean cut-over passes). GitHub Actions also builds the routing lab on every push and runs the verification and failover drill.
