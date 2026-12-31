#!/usr/bin/env bash
# Apply or remove a tc netem profile on the egress interface of a test container.
set -euo pipefail
cd "$(dirname "$0")/.."

usage() {
    echo "Usage: $0 apply SERVICE P0|P1|P2 | $0 clear|show SERVICE" >&2
    exit 2
}

[[ $# -ge 2 ]] || usage
action=$1
service=$2
profile=${3:-}

case "$action:$profile" in
    apply:P0) rule="" ;;
    apply:P1) rule="delay 50ms" ;;
    apply:P2) rule="delay 50ms loss 1%" ;;
    clear:|show:) rule="" ;;
    *) usage ;;
esac

docker compose exec -T "$service" sh -es -- "$action" "$rule" <<'REMOTE'
# Clients talk to the portal, sensors talk to the broker.
target=${PORTAL:-${MQTT_HOST:?no target host}}
address=$(getent hosts "$target" | awk '{print $1; exit}')
iface=$(ip route get "$address" | awk '{for (i = 1; i < NF; i++) if ($i == "dev") {print $(i + 1); exit}}')
[ -n "$iface" ] || { echo "No route to $target" >&2; exit 1; }

if [ "$1" != show ]; then
    if tc qdisc show dev "$iface" | grep -q netem; then
        tc qdisc del dev "$iface" root
    fi
    if [ -n "$2" ]; then
        # $2 is split into separate netem arguments on purpose.
        tc qdisc add dev "$iface" root netem $2
    fi
fi
echo "target=$target address=$address interface=$iface"
tc -s qdisc show dev "$iface"
REMOTE
