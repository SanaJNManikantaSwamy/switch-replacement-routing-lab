# ACC-SW03 migration review

Lines from the old config that were **not** copied as-is. Each one needs a decision before go-live.

| Old config | Why / what was done instead |
|---|---|
| `version 15.0` | IOS version line - set by the new switch |
| `enable secret <hash removed>` | Password hash not copied - set a new type 9 secret on the new switch |
| `username netadmin privilege 15 secret <hash removed>` | Local user re-created with a new type 9 secret (hash not copied) |
| `mls qos` | 2960 QoS model (mls qos) does not exist on Catalyst 9000; replaced by 'auto qos voip cisco-phone' on phone ports |
| Fa0/5, Fa0/6, Fa0/7, Fa0/8: `mls qos trust cos` | 2960 QoS trust - Catalyst 9000 trusts DSCP by default |
| Fa0/5, Fa0/6, Fa0/7, Fa0/8: `srr-queue bandwidth share 1 30 35 5` | 2960 egress queue tuning - not applicable on Catalyst 9000 (auto qos applied instead) |
| Fa0/5, Fa0/6, Fa0/7, Fa0/8: `priority-queue out` | 2960 priority queue - handled by auto qos on Catalyst 9000 |
| Gi0/1: `mls qos trust dscp` | 2960 QoS trust - Catalyst 9000 trusts DSCP by default |
| `snmp-server community Publ1c RO` | SNMP v1/v2c community found - replaced with SNMPv3 (security finding on the old switch) |
| Gi0/1: `UPLINK to CORE-SW01 Gi1/0/23 - FIBRE FP1-01` | Uplink moves to an SFP+ port: fit an SFP that matches the fibre type and the core switch port speed (1G vs 10G) before the window |
