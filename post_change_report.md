# Post-change check

| | Before (old switch) | After (new switch) |
|---|---|---|
| Connected ports | 15 | 14 |
| MAC addresses | 22 | 21 |

**Result: 8 problem(s) to fix before closing the change**

| | Port | Finding |
|---|---|---|
| FAIL | Gi1/0/11 | was connected on Fa0/11 (CAM Rear door - PP), now notconnect |
| FAIL | Gi1/0/11 | MAC 0000.5e0b.a00b (VLAN 20, was on Fa0/11) not seen on new switch - device not back |
| FAIL | Gi1/0/7 | MAC 0000.5e08.a008 was on Fa0/8 so expected on Gi1/0/8, found on Gi1/0/7 - lead patched into the wrong port |
| FAIL | Gi1/0/7 | MAC 0030.5e08.a008 was on Fa0/8 so expected on Gi1/0/8, found on Gi1/0/7 - lead patched into the wrong port |
| FAIL | Gi1/0/7 | CDP neighbour SEP001122334408 expected on Gi1/0/8, seen on Gi1/0/7 |
| FAIL | Gi1/0/8 | MAC 0000.5e07.a007 was on Fa0/7 so expected on Gi1/0/7, found on Gi1/0/8 - lead patched into the wrong port |
| FAIL | Gi1/0/8 | MAC 0030.5e07.a007 was on Fa0/7 so expected on Gi1/0/7, found on Gi1/0/8 - lead patched into the wrong port |
| FAIL | Gi1/0/8 | CDP neighbour SEP001122334407 expected on Gi1/0/7, seen on Gi1/0/8 |
