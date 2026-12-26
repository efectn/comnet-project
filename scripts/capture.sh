#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if ! command -v tshark >/dev/null; then
    echo "Install tshark to inspect packet captures." >&2
    exit 1
fi

mkdir -p evidence
out=$(mktemp -d "evidence/$(date -u +%Y%m%dT%H%M%SZ)-XXXXXX")
echo "$out"

for trace in dns https; do
    docker compose exec -T client1 sh -es -- "$trace" > "$out/$trace.pcap" <<'CAPTURE'
target=$(dig +short "$PORTAL" A)
iface=$(ip route get "$target" | awk '{print $3; exit}')
if [ "$1" = dns ]; then
    tcpdump -p -i any -U -w - 'udp and host 127.0.0.11' &
else
    tcpdump -p -i "$iface" -U -w - "arp or (host $target and tcp port 443)" &
fi
pid=$!
trap 'kill -INT "$pid"; wait "$pid"' EXIT
sleep 1
if [ "$1" = dns ]; then
    dig "$PORTAL" A >&2
else
    arping -I "$iface" -c 1 -w 3 "$target" >&2
    curl -fsS --http1.1 --max-time 5 "https://$PORTAL/" >&2
fi
sleep 1
CAPTURE
    tshark -n -r "$out/$trace.pcap" > "$out/$trace.txt"
    cat "$out/$trace.txt"
done
grep -q 'Standard query response' "$out/dns.txt"
grep -q 'ARP' "$out/https.txt"
grep -q 'SYN, ACK' "$out/https.txt"
grep -q 'Client Hello' "$out/https.txt"
grep -q 'Server Hello' "$out/https.txt"
