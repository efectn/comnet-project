#!/usr/bin/env bash
# Run the MQTT experiment: 3 profiles x 3 repeats x 2 QoS levels, 120 messages per sensor.
# PROFILES, QOS_LEVELS, REPEATS and MESSAGE_COUNT can be overridden for a short run.
set -euo pipefail
cd "$(dirname "$0")/.."

read -ra profiles <<<"${PROFILES:-P0 P1 P2}"
read -ra qos_levels <<<"${QOS_LEVELS:-0 1}"
repeats=${REPEATS:-3}
count=${MESSAGE_COUNT:-120}
interval=1
drain=15  # Seconds to wait for late messages after the last publish.
sensors=(sensor1 sensor2)

run_id="mqtt_$(date -u +%Y%m%dT%H%M%SZ)"
raw="results/raw/$run_id"
logs="evidence/$run_id"
pid_file="/tmp/$run_id.pid"
ready_file="/tmp/$run_id.ready"
mkdir -p results/raw evidence
mkdir "$raw" "$logs"  # Fails instead of overwriting an earlier run.

run() {
    docker compose exec -T "$@"
}

stop_collector() {
    run collector sh -c "[ ! -s $pid_file ] || kill -TERM \$(cat $pid_file); rm -f $pid_file" 2>/dev/null || true
}

cleanup() {
    stop_collector
    for sensor in "${sensors[@]}"; do
        ./scripts/netem.sh clear "$sensor" >>"$logs/cleanup.log" 2>&1 ||
            echo "WARNING: could not clear netem on $sensor" >&2
    done
}
trap cleanup EXIT
trap 'exit 130' INT TERM

# netem_and_ping TITLE ACTION [PROFILE]: run netem.sh and a short ping on both sensors.
netem_and_ping() {
    echo "== $1 =="
    for sensor in "${sensors[@]}"; do
        echo "-- $sensor"
        ./scripts/netem.sh "$2" "$sensor" ${3:+"$3"}
        # A lost ping is a valid observation on a lossy profile.
        run "$sensor" ping -c 5 broker || true
    done
}

# One experiment: subscribe, publish from both sensors, drain, stop.
run_experiment() {
    local profile=$1 qos=$2 repeat=$3
    local name="${profile}_q${qos}_r${repeat}"
    local experiment_id="${run_id}_${name}"
    local log="$logs/$name.log"
    local pids=() published sensor i

    # The duration is only a safety limit; the collector is stopped after the drain.
    # Its subscription QoS stays 1, so it is never below the publish QoS.
    run collector sh -ec "
        rm -f $ready_file
        echo \$\$ > $pid_file
        exec python -u /app/collector.py --experiment-id $experiment_id --filter-experiment \
            --profile $profile --repeat $repeat --qos 1 --duration $((count * interval + 120)) \
            --output /data/raw/$run_id/$name.csv --ready-file $ready_file
    " >"$log" 2>&1 &
    local collector=$!
    for ((i = 0; i < 50; i++)); do
        run collector test -s "$ready_file" && break
        sleep 0.2
    done
    run collector test -s "$ready_file"

    for sensor in "${sensors[@]}"; do
        run "$sensor" python -u /app/sensor.py --experiment-id "$experiment_id" \
            --qos "$qos" --count "$count" --interval "$interval" \
            >"$logs/${name}_$sensor.log" 2>&1 &
        pids+=($!)
    done
    for i in "${!sensors[@]}"; do
        # Undelivered messages are a result, so a failing sensor does not stop the run.
        wait "${pids[$i]}" || echo "WARNING: $name ${sensors[$i]} exited with $?" >&2
    done
    sleep "$drain"
    stop_collector
    wait "$collector"

    # Produced message counts are the denominator of the delivery rate.
    for sensor in "${sensors[@]}"; do
        cat "$logs/${name}_$sensor.log" >>"$log"
        published=$(sed -n 's/^Finished .* published=\([0-9]*\) .*/\1/p' "$logs/${name}_$sensor.log")
        [[ -n $published ]] || { echo "$name: $sensor did not finish" >&2; return 1; }
        echo "$experiment_id,$profile,$qos,$repeat,$sensor,$published" >>"$raw/produced.csv"
        rm "$logs/${name}_$sensor.log"
    done
    echo "$name: $(($(wc -l <"$raw/$name.csv") - 1)) messages recorded"
}

echo "experiment_id,profile,qos,repeat,sensor_id,produced" >"$raw/produced.csv"
for profile in "${profiles[@]}"; do
    log="$logs/$profile.log"
    {
        netem_and_ping "before profile" clear
        netem_and_ping "profile $profile applied" apply "$profile"
    } >"$log"

    # QoS levels alternate inside a repeat so slow host drift affects both alike.
    for ((repeat = 1; repeat <= repeats; repeat++)); do
        for qos in "${qos_levels[@]}"; do
            run_experiment "$profile" "$qos" "$repeat"
        done
    done

    {
        netem_and_ping "after measurements" show
        netem_and_ping "profile removed" clear
    } >>"$log"
done

echo "Raw data: $raw"
echo "qdisc, ping and sensor logs: $logs"
echo "Next: python3 scripts/analyze_mqtt.py $raw"
