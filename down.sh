#!/usr/bin/env bash
# Tear the lab down: stop FRR daemons and delete the namespaces.
[[ $EUID -eq 0 ]] || { echo "run with sudo"; exit 1; }
for r in r1 r2 r3; do
    for d in ospfd staticd zebra; do
        pid="/var/run/frr/$r/$d.pid"
        [[ -f $pid ]] && kill "$(cat "$pid")" 2>/dev/null
    done
done
sleep 1
for ns in r1 r2 r3 isp pc1 pc2 pc3; do
    ip netns del "$ns" 2>/dev/null
done
echo "Lab down."
