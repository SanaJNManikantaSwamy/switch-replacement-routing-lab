#!/usr/bin/env bash
# Build the 3-site OSPF lab on one Linux machine using network namespaces + FRRouting.
#
#                 ISP (203.0.113.1, "internet" 198.51.100.1)
#                  |
#                 R1  HQ Dublin      LAN 10.1.0.0/24
#          cost 10 /  \ cost 10
#                 /    \
#   Galway  R2 ------------ R3  Limerick
#   LAN 10.2.0.0/24  cost 50   LAN 10.3.0.0/24   (R2-R3 = backup path)
#   pc2 10.2.0.10              pc3 10.3.0.10      (pc1 10.1.0.10 at HQ)
#
# Needs: Linux, root, frr, iputils-ping, traceroute (apt install frr iputils-ping traceroute). Run:  sudo ./up.sh   then  sudo python3 verify.py
set -euo pipefail
cd "$(dirname "$0")"
FRR_BIN=/usr/lib/frr
ROUTERS=(r1 r2 r3)

[[ $EUID -eq 0 ]] || { echo "run with sudo"; exit 1; }
[[ -x $FRR_BIN/zebra ]] || { echo "FRRouting not found: apt install frr"; exit 1; }

./down.sh >/dev/null 2>&1 || true

for ns in "${ROUTERS[@]}" isp pc1 pc2 pc3; do
    ip netns add "$ns"
    ip -n "$ns" link set lo up
    ip netns exec "$ns" sysctl -qw net.ipv4.ip_forward=1
    ip netns exec "$ns" sysctl -qw net.ipv4.icmp_ratelimit=0   # lab only: traceroute shows every hop
done

link() {  # link <ns-a> <if-a> <ns-b> <if-b>
    ip link add "$2" netns "$1" type veth peer name "$4" netns "$3"
    ip -n "$1" link set "$2" up
    ip -n "$3" link set "$4" up
}
link r1 r1-r2  r2 r2-r1
link r1 r1-r3  r3 r3-r1
link r2 r2-r3  r3 r3-r2
link r1 r1-isp isp isp-r1

# Site LANs: one PC per site (pc1 = HQ, pc2 = Galway, pc3 = Limerick) behind its router
for i in 1 2 3; do
    link "r$i" lan0 "pc$i" eth0
    ip -n "pc$i" addr add "10.$i.0.10/24" dev eth0
    ip -n "pc$i" route add default via "10.$i.0.1"
done

# ISP side: upstream address, a test "internet" host, and routes back to the company
ip -n isp addr add 203.0.113.1/30 dev isp-r1
ip -n isp addr add 198.51.100.1/32 dev lo
ip -n isp route add 10.0.0.0/8 via 203.0.113.2
ip -n isp route add 172.16.0.0/16 via 203.0.113.2

# FRR: zebra + staticd + ospfd per router namespace, config loaded with vtysh
for r in "${ROUTERS[@]}"; do
    mkdir -p "/etc/frr/$r" "/var/run/frr/$r" "/var/log/frr"
    cp "frr/$r.conf" "/etc/frr/$r/frr.conf"
    printf 'service integrated-vtysh-config\n' > "/etc/frr/$r/vtysh.conf"
    chown -R frr:frr "/etc/frr/$r" "/var/run/frr/$r"
    for d in zebra staticd ospfd; do
        ip netns exec "$r" "$FRR_BIN/$d" -d -N "$r" -u frr -g frr -i "/var/run/frr/$r/$d.pid" 2>/dev/null
    done
done
sleep 1
for r in "${ROUTERS[@]}"; do
    vtysh -N "$r" -b >/dev/null
done
echo "Lab up. OSPF needs a few seconds to converge - then run: sudo python3 verify.py"
