# Runbook: like-for-like access switch replacement (onsite)

Example: ACC-SW03, Catalyst 2960-24TC-L (end of life) → Catalyst 9200-24P (or HPE Aruba CX 6100 24G).
Typical window: 60–90 minutes out of hours, one engineer on site, remote support on call.

## 1. Before the site visit
| Step | Done |
|---|---|
| Get the old switch's running-config and the 3 "before" captures (`show interfaces status`, `show mac address-table`, `show cdp neighbors`) | ☐ |
| Run `migration/migrate.py` → new config, patching schedule, review list | ☐ |
| Clear every line on the review list (passwords, QoS, SNMPv3, **SFP for the uplink**) | ☐ |
| Pre-stage the new switch on the bench: load config, check `show version`, set secrets, `write memory` | ☐ |
| Print the patching schedule; check PoE budget (8 PoE devices here: phones, cameras, AP) | ☐ |
| Confirm the window with the site contact; warn that phones, cameras and Wi-Fi on this floor drop for ~30 min | ☐ |
| Kit: console cable, laptop, patch leads (spare Cat6 of each length), label printer, cable tester, SFPs, rack screws/cage nuts, cable ties/velcro | ☐ |

## 2. On site, before touching anything
1. Sign in with the site contact; check the comms room is safe to work in.
2. Console / SSH to the old switch, re-run the 3 captures **now** (devices change), save to `checks/before/`.
3. `copy running-config tftp:` (or paste to laptop) as a final backup.
4. Photograph the front of the switch and patch panel.
5. **Label every patch lead at both ends** with the label from the schedule (`ACC-SW03-Gi1/0/5 / PP1-05`) if not already labelled.

## 3. Swap
1. Power off the old switch; unplug leads **one row of the schedule at a time**, leaving them hanging in order.
2. Remove the old switch, rack the new one (same U if possible), power, earth.
3. Fit the uplink SFP, connect the fibre (clean the connectors first), check the link LED.
4. Move each lead to the **new port in the schedule**, ticking the row. Remove PoE injectors where the schedule says.
5. Leave unused ports empty (they are shut down in the config).

## 4. Verify
1. Capture the same 3 outputs from the new switch into `checks/after/`.
2. `python checks/compare.py checks/before checks/after --patching migration/out/ACC-SW03_patching.csv`
3. Fix every FAIL before leaving:
   | Finding | Usual cause | Fix |
   |---|---|---|
   | port now `notconnect`, MAC missing | lead not moved / not seated / dead device | reseat, test cable with the tester, check PoE (`show power inline`) |
   | MAC found on a different port | two leads swapped | swap them per the schedule (wrong port = wrong VLAN or port-security violation) |
   | CDP neighbour missing on the uplink | SFP / fibre / speed mismatch | check `show interfaces Te1/1/1 transceiver`, clean fibre, check core port |
   | VLAN mismatch | wrong port or config error | compare with the patching schedule and config |
4. Ask the site contact to test a phone call, a camera view and Wi-Fi.
5. `write memory`, tidy and dress cables, photo of the finished rack.

## 5. Rollback (if not fixed within the window)
Re-rack the old switch, move leads back using the schedule (old port column), re-run the checks against `checks/before/`.

## 6. Close
Attach the before/after captures, the compare report, photos and the updated patching schedule to the change ticket.
Return the old switch for disposal / RMA with its config wiped (`write erase`).
