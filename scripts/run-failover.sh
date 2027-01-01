#!/usr/bin/env bash
# Run the failover experiment: 90 s of requests, app1 stopped at 30 s and started at 60 s.
set -euo pipefail
cd "$(dirname "$0")/.."

client=client1
repeats=${REPEATS:-3}
run_id="failover_$(date -u +%Y%m%dT%H%M%SZ)"
raw="results/raw/$run_id"
logs="evidence/$run_id"
mkdir -p results/raw evidence
mkdir "$raw" "$logs"  # Fails instead of overwriting an earlier run.

recorder=
cleanup() {
    [[ -z $recorder ]] || kill "$recorder" 2>/dev/null || true
    docker compose start app1 >/dev/null 2>&1 || echo "WARNING: could not start app1" >&2
}
trap cleanup EXIT
trap 'exit 130' INT TERM

portal=$(docker compose exec -T "$client" printenv PORTAL)
app1=$(docker compose ps -q app1)

# Docker, Caddy and the client share the engine clock; the host clock may differ.
engine_time() {
    docker compose exec -T "$client" date +%s
}

wait_for_both_apps() {
    local i replies
    for ((i = 0; i < 30; i++)); do
        replies=$(docker compose exec -T "$client" sh -c \
            'for i in 1 2 3 4; do curl -sS --max-time 2 "https://$PORTAL/"; done' || true)
        if [[ $(sort -u <<<"$replies") == $'app1\napp2' ]]; then
            return
        fi
        sleep 1
    done
    echo "app1 and app2 are not both serving requests" >&2
    return 1
}

./scripts/netem.sh clear "$client" | tee "$logs/qdisc.log"

for ((repeat = 1; repeat <= repeats; repeat++)); do
    wait_for_both_apps
    sleep 3  # Keep the readiness requests out of the proxy log excerpt.
    since=$(engine_time)
    csv="$raw/r${repeat}.csv"
    : >"$csv"

    # kill = stop signal sent, die = process ended, start = container started.
    # Docker keeps only its last 256 events and health checks fill them quickly,
    # so the events are streamed during the run instead of being queried later.
    echo "timestamp,event" >"$raw/r${repeat}_events.csv"
    docker events --since "$since" --filter "container=$app1" \
        --filter event=kill --filter event=die --filter event=start \
        --format '{{.TimeNano}},{{.Action}}' >>"$raw/r${repeat}_events.csv" &
    recorder=$!

    docker compose exec -T "$client" python - \
        --url "https://$portal/" --experiment-id "${run_id}_r${repeat}" \
        --profile P0 --repeat "$repeat" --warmup 0 --count 90 \
        --interval 1 --fixed-rate --timeout 1 \
        <src/client/http_probe.py >"$csv" &
    probe=$!

    # Time zero is the first recorded request.
    until [[ $(wc -l <"$csv") -ge 2 ]]; do
        kill -0 "$probe"
        sleep 0.05
    done
    # Both timers start together, so the stop duration does not shift the restart.
    sleep 30 & stop_timer=$!
    sleep 60 & start_timer=$!
    wait "$stop_timer"
    docker compose stop app1
    wait "$start_timer"
    docker compose start app1
    wait "$probe"
    kill "$recorder"
    wait "$recorder" || true  # Ends with the signal sent above.
    recorder=

    docker compose logs --no-log-prefix --since "$since" proxy \
        >"$logs/proxy_r${repeat}.log"
    cat "$raw/r${repeat}_events.csv"
done

echo "Raw data: $raw"
echo "Proxy logs: $logs"
echo "Next: python3 scripts/analyze_failover.py $raw"
