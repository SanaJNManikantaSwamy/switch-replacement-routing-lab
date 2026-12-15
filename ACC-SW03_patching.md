# ACC-SW03 cut-over patching schedule
Cisco Catalyst 2960-24TC-L → Cisco Catalyst 9200-24P / HPE Aruba CX 6100 24G. 15 leads to move, 8 PoE ports.

Label each lead at **both ends** before unplugging (format `<switch>-<port> / <panel port>`). Tick each row as it is moved.

| ✓ | Panel | Old port | New port | Device | VLAN | PoE | Cable label | Action |
|---|---|---|---|---|---|---|---|---|
| ☐ | PP1-01 | Fa0/1 | Gi1/0/1 | PC Reception - PP1-01 | 10 |  | ACC-SW03-Gi1/0/1 / PP1-01 | Move patch lead from Fa0/1 to Gi1/0/1 |
| ☐ | PP1-02 | Fa0/2 | Gi1/0/2 | PC Reception 2 - PP1-02 | 10 |  | ACC-SW03-Gi1/0/2 / PP1-02 | Move patch lead from Fa0/2 to Gi1/0/2 |
| ☐ | PP1-03 | Fa0/3 | Gi1/0/3 | PC Office 1 - PP1-03 | 10 |  | ACC-SW03-Gi1/0/3 / PP1-03 | Move patch lead from Fa0/3 to Gi1/0/3 |
| ☐ | PP1-04 | Fa0/4 | Gi1/0/4 | PC Office 2 - PP1-04 | 10 |  | ACC-SW03-Gi1/0/4 / PP1-04 | Configured but nothing connected on old switch - patch only if a device is expected |
| ☐ | PP1-05 | Fa0/5 | Gi1/0/5 | Phone+PC Office 3 - PP1-05 | 10 + voice 30 | yes | ACC-SW03-Gi1/0/5 / PP1-05 | Move patch lead from Fa0/5 to Gi1/0/5; PoE device - remove any PoE injector (new switch supplies power) |
| ☐ | PP1-06 | Fa0/6 | Gi1/0/6 | Phone+PC Office 4 - PP1-06 | 10 + voice 30 | yes | ACC-SW03-Gi1/0/6 / PP1-06 | Move patch lead from Fa0/6 to Gi1/0/6; PoE device - remove any PoE injector (new switch supplies power) |
| ☐ | PP1-07 | Fa0/7 | Gi1/0/7 | Phone+PC Office 5 - PP1-07 | 10 + voice 30 | yes | ACC-SW03-Gi1/0/7 / PP1-07 | Move patch lead from Fa0/7 to Gi1/0/7; PoE device - remove any PoE injector (new switch supplies power) |
| ☐ | PP1-08 | Fa0/8 | Gi1/0/8 | Phone+PC Office 6 - PP1-08 | 10 + voice 30 | yes | ACC-SW03-Gi1/0/8 / PP1-08 | Move patch lead from Fa0/8 to Gi1/0/8; PoE device - remove any PoE injector (new switch supplies power) |
| ☐ | PP1-09 | Fa0/9 | Gi1/0/9 | CAM Entrance - PP1-09 | 20 | yes | ACC-SW03-Gi1/0/9 / PP1-09 | Move patch lead from Fa0/9 to Gi1/0/9; PoE device - remove any PoE injector (new switch supplies power) |
| ☐ | PP1-10 | Fa0/10 | Gi1/0/10 | CAM Car park - PP1-10 | 20 | yes | ACC-SW03-Gi1/0/10 / PP1-10 | Move patch lead from Fa0/10 to Gi1/0/10; PoE device - remove any PoE injector (new switch supplies power) |
| ☐ | PP1-11 | Fa0/11 | Gi1/0/11 | CAM Rear door - PP1-11 | 20 | yes | ACC-SW03-Gi1/0/11 / PP1-11 | Move patch lead from Fa0/11 to Gi1/0/11; PoE device - remove any PoE injector (new switch supplies power) |
| ☐ | PP1-12 | Fa0/12 | Gi1/0/12 | AP Ground floor - PP1-12 | trunk native 99 allowed 10,30,99 | yes | ACC-SW03-Gi1/0/12 / PP1-12 | Move patch lead from Fa0/12 to Gi1/0/12; PoE device - remove any PoE injector (new switch supplies power) |
| ☐ | PP1-13 | Fa0/13 | Gi1/0/13 | Printer Office - PP1-13 | 40 |  | ACC-SW03-Gi1/0/13 / PP1-13 | Move patch lead from Fa0/13 to Gi1/0/13 |
| ☐ | PP1-14 | Fa0/14 | Gi1/0/14 | Printer Reception - PP1-14 | 40 |  | ACC-SW03-Gi1/0/14 / PP1-14 | Move patch lead from Fa0/14 to Gi1/0/14 |
| ☐ | PP1-15 | Fa0/15 | Gi1/0/15 | PC Meeting room - PP1-15 | 10 |  | ACC-SW03-Gi1/0/15 / PP1-15 | Configured but nothing connected on old switch - patch only if a device is expected |
| ☐ | PP1-16 | Fa0/16 | Gi1/0/16 | PC Meeting room 2 - PP1-16 | 10 |  | ACC-SW03-Gi1/0/16 / PP1-16 | Move patch lead from Fa0/16 to Gi1/0/16 |
| ☐ |  | Fa0/17 | Gi1/0/17 | UNUSED | 999 |  |  | No cable - port unused, left shut down |
| ☐ |  | Fa0/18 | Gi1/0/18 | UNUSED | 999 |  |  | No cable - port unused, left shut down |
| ☐ |  | Fa0/19 | Gi1/0/19 | UNUSED | 999 |  |  | No cable - port unused, left shut down |
| ☐ |  | Fa0/20 | Gi1/0/20 | UNUSED | 999 |  |  | No cable - port unused, left shut down |
| ☐ |  | Fa0/21 | Gi1/0/21 | UNUSED | 999 |  |  | No cable - port unused, left shut down |
| ☐ |  | Fa0/22 | Gi1/0/22 | UNUSED | 999 |  |  | No cable - port unused, left shut down |
| ☐ |  | Fa0/23 | Gi1/0/23 | UNUSED | 999 |  |  | No cable - port unused, left shut down |
| ☐ |  | Fa0/24 | Gi1/0/24 | UNUSED | 999 |  |  | No cable - port unused, left shut down |
| ☐ | FP1-01 | Gi0/1 | Te1/1/1 | UPLINK to CORE-SW01 Gi1/0/23 - FIBRE FP1-01 | trunk native 999 allowed 10,20,30,40,99 |  | ACC-SW03-Te1/1/1 / FP1-01 | Move patch lead from Gi0/1 to Te1/1/1 |
| ☐ |  | Gi0/2 | Te1/1/2 | UNUSED uplink | 1 |  |  | No cable - port unused, left shut down |
