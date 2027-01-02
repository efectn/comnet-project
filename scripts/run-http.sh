#!/usr/bin/env bash
# Run the HTTP experiment: 3 profiles x 3 repeats x 100 requests from client1.
set -euo pipefail
cd "$(dirname "$0")/.."

client=client1
run_id="http_$(date -u +%Y%m%dT%H%M%SZ)"
raw="results/raw/$run_id"
logs="evidence/$run_id"
mkdir -p results/raw evidence
mkdir "$raw" "$logs"  # Fails instead of overwriting an earlier run.

cleanup() {
    ./scripts/netem.sh clear "$client" >>"$logs/cleanup.log" 2>&1 ||
        echo "WARNING: could not clear netem on $client" >&2
}
trap cleanup EXIT
trap 'exit 130' INT TERM

ping_portal() {
    docker compose exec -T "$client" sh -ec '
        # No ICMP replies can be a valid observation on a lossy profile.
        ping -c 5 "$PORTAL" || [ "$?" -eq 1 ]
    '
}

url="https://$(docker compose exec -T "$client" printenv PORTAL)/"

for profile in P0 P1 P2; do
    log="$logs/$profile.log"
    {
        echo "== before profile =="
        ./scripts/netem.sh clear "$client"
        ping_portal
        echo "== profile $profile applied =="
        ./scripts/netem.sh apply "$client" "$profile"
        ping_portal
    } | tee "$log"

    for repeat in 1 2 3; do
        docker compose exec -T "$client" python - \
            --url "$url" --experiment-id "${run_id}_${profile}_r${repeat}" \
            --profile "$profile" --repeat "$repeat" \
            <src/client/http_probe.py >"$raw/${profile}_r${repeat}.csv"
    done

    {
        echo "== after measurements =="
        ./scripts/netem.sh show "$client"
        ping_portal
        echo "== profile removed =="
        ./scripts/netem.sh clear "$client"
        ping_portal
    } | tee -a "$log"
done

echo "Raw data: $raw"
echo "qdisc and ping logs: $logs"
echo "Next: python3 scripts/analyze_http.py $raw"
