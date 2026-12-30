#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p evidence results/raw
out=$(mktemp -d "evidence/$(date -u +%Y%m%dT%H%M%SZ)-XXXXXX")
echo "$out"
exec > >(tee "$out/check-mqtt.log") 2>&1

run() {
    docker compose exec -T "$@"
}

COLLECT_COUNT=${COLLECT_COUNT:-61}
group_id=$(run broker printenv GROUP_ID)

echo "=== Versions and Compose status ==="
uname -srm
grep PRETTY_NAME /etc/os-release || true
docker version --format 'Docker {{.Client.Version}} / {{.Server.Version}}'
docker compose version
docker compose --all-resources config -q
echo "Compose config OK"
docker compose ps
run broker sh -ec 'mosquitto -h 2>&1 | head -n 1 || true'
run sensor1 python -c "import sys, paho.mqtt; print('sensor Python', sys.version.split()[0], 'paho-mqtt', paho.mqtt.__version__)"
run collector python -c "import sys, paho.mqtt; print('collector Python', sys.version.split()[0], 'paho-mqtt', paho.mqtt.__version__)"

broker_id=$(docker compose ps -q broker)
project=$(docker inspect -f '{{index .Config.Labels "com.docker.compose.project"}}' "$broker_id")

echo "=== Network membership, ip_forward, and host port checks ==="
docker network inspect "${project}_"{users,devices,backend} \
    -f '{{.Name}} internal={{.Internal}} {{json .IPAM.Config}} {{range .Containers}}{{.Name}}={{.IPv4Address}} {{end}}'
[[ $(docker network inspect "${project}_backend" -f '{{.Internal}}') == true ]]
[[ $(run broker cat /proc/sys/net/ipv4/ip_forward) == 0 ]]

for svc in broker collector sensor1 sensor2 app1 app2; do
    ports=$(docker inspect -f '{{range $p, $conf := .NetworkSettings.Ports}}{{if $conf}}{{$p}}->{{json $conf}} {{end}}{{end}}' "$(docker compose ps -q "$svc")")
    echo "host_ports $svc: ${ports:-none}"
    [[ -z $ports ]]
done

check_networks() {
    local id networks
    id=$(docker compose ps -q "$1")
    networks=$(docker inspect -f '{{range $name, $_ := .NetworkSettings.Networks}}{{$name}} {{end}}' "$id")
    echo "$1: $networks"
    [[ $networks == "$2 " ]]
    run "$1" sh -ec 'ip addr; ip route'
}

ip_of() {
    docker inspect -f "{{(index .NetworkSettings.Networks \"${project}_$2\").IPAddress}}" "$(docker compose ps -q "$1")"
}

for sensor in sensor1 sensor2; do check_networks "$sensor" "${project}_devices"; done
check_networks collector "${project}_backend"
check_networks broker "${project}_backend ${project}_devices"

echo "=== Plain MQTT port 1883 disabled check ==="
run sensor1 python - <<'PY'
import socket, sys
try:
    with socket.create_connection(("broker", 1883), timeout=2):
        print("ERROR: plain port 1883 is unexpectedly open", file=sys.stderr)
        sys.exit(1)
except OSError as exc:
    print(f"Plain port 1883 closed as expected: {exc}")
PY

echo "=== TLS certificate chain and hostname verification ==="
for svc in sensor1 collector; do
    echo "TLS positive check from $svc -> broker:8883"
    run "$svc" python - <<'PY'
import socket, ssl
ctx = ssl.create_default_context(cafile="/run/mqtt/ca.crt")
assert ctx.check_hostname is True
assert ctx.verify_mode == ssl.CERT_REQUIRED
with socket.create_connection(("broker", 8883), timeout=5) as sock:
    with ctx.wrap_socket(sock, server_hostname="broker") as tls:
        cert = tls.getpeercert()
        print("TLS ok:", tls.version(), tls.cipher()[0], "subject=", cert.get("subject"), "san=", cert.get("subjectAltName"))
PY
done

broker_dev_ip=$(ip_of broker devices)
echo "TLS negative hostname check from sensor1 -> ${broker_dev_ip}:8883"
run sensor1 python - "$broker_dev_ip" <<'PY'
import socket, ssl, sys
ip = sys.argv[1]
ctx = ssl.create_default_context(cafile="/run/mqtt/ca.crt")
try:
    with socket.create_connection((ip, 8883), timeout=5) as sock:
        with ctx.wrap_socket(sock, server_hostname=ip):
            print("ERROR: hostname mismatch was accepted", file=sys.stderr)
            sys.exit(1)
except ssl.SSLCertVerificationError as exc:
    print(f"Hostname verification rejected IP as expected: {exc}")
PY

echo "TLS negative untrusted CA check from sensor1 -> broker:8883"
run sensor1 python - <<'PY'
import socket, ssl, sys
ctx = ssl.create_default_context()
try:
    with socket.create_connection(("broker", 8883), timeout=5) as sock:
        with ctx.wrap_socket(sock, server_hostname="broker"):
            print("ERROR: untrusted CA was accepted", file=sys.stderr)
            sys.exit(1)
except ssl.SSLCertVerificationError as exc:
    print(f"Untrusted CA rejected as expected: {exc}")
PY

echo "=== Authentication and ACL authorization tests (application layer) ==="
acl_since=$(date -u +%FT%TZ)
acl_probe_id="acl_probe_$(date -u +%Y%m%dT%H%M%SZ)"

echo "Test: anonymous connection rejected"
code=0
run sensor1 python -u /app/sensor.py --username "" --count 1 --qos 1 --experiment-id "$acl_probe_id" || code=$?
echo "anonymous exit_code=$code"
[[ $code -eq 2 ]]

echo "Test: wrong password rejected"
code=0
run sensor1 python -u /app/sensor.py --password "wrong-password-test" --count 1 --qos 1 --experiment-id "$acl_probe_id" || code=$?
echo "wrong_password exit_code=$code"
[[ $code -eq 2 ]]

probe_pid_file="/tmp/${acl_probe_id}.pid"
probe_ready_file="/tmp/${acl_probe_id}.ready"
probe_csv_file="/tmp/${acl_probe_id}.csv"
cleanup_probe() {
    run collector sh -c "
        if [ -s '$probe_pid_file' ]; then
            kill -TERM \$(cat '$probe_pid_file') 2>/dev/null || true
        fi
        rm -f '$probe_pid_file' '$probe_ready_file' '$probe_csv_file'
    " >/dev/null 2>&1 || true
}
trap cleanup_probe EXIT

run collector sh -ec "
    echo \$\$ > '$probe_pid_file'
    exec python -u /app/collector.py \
        --experiment-id '$acl_probe_id' \
        --filter-experiment \
        --qos 1 \
        --output '$probe_csv_file' \
        --ready-file '$probe_ready_file' \
        --duration 30
" &
probe_bg=$!

for _ in $(seq 1 50); do
    if run collector test -s "$probe_ready_file"; then
        break
    fi
    sleep 0.2
done
run collector test -s "$probe_ready_file"

echo "Test: sensor1 unauthorized publish to campus/${group_id}/sensor2/temperature"
code=0
run sensor1 python -u /app/sensor.py \
    --topic "campus/${group_id}/sensor2/temperature" \
    --experiment-id "$acl_probe_id" \
    --count 1 --qos 1 || code=$?
echo "sensor1->sensor2_topic exit_code=$code"
[[ $code -eq 3 ]]

echo "Test: sensor2 unauthorized publish to campus/${group_id}/sensor1/temperature"
code=0
run sensor2 python -u /app/sensor.py \
    --topic "campus/${group_id}/sensor1/temperature" \
    --experiment-id "$acl_probe_id" \
    --count 1 --qos 1 || code=$?
echo "sensor2->sensor1_topic exit_code=$code"
[[ $code -eq 3 ]]

echo "Test: collector unauthorized publish to campus/${group_id}/sensor1/temperature"
code=0
run collector python - "campus/${group_id}/sensor1/temperature" "$acl_probe_id" <<'PY' || code=$?
import json, ssl, sys, threading, uuid
import paho.mqtt.client as mqtt

topic, exp_id = sys.argv[1], sys.argv[2]
with open("/run/mqtt/password", encoding="utf-8") as handle:
    password = handle.read().strip()

connected = threading.Event()
pub_rc = {}

client = mqtt.Client(
    callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
    client_id=f"collector-pubtest-{uuid.uuid4().hex[:8]}",
    protocol=mqtt.MQTTv5,
)
client.tls_set(ca_certs="/run/mqtt/ca.crt", cert_reqs=ssl.CERT_REQUIRED, tls_version=ssl.PROTOCOL_TLS_CLIENT)
client.tls_insecure_set(False)
client.username_pw_set("collector", password)

def on_connect(_c, _u, _f, rc, _p):
    if rc.is_failure:
        sys.exit(2)
    connected.set()

def on_publish(_c, _u, mid, rc, _p):
    pub_rc[mid] = rc

client.on_connect = on_connect
client.on_publish = on_publish
client.connect("broker", 8883, keepalive=30, clean_start=True)
client.loop_start()
try:
    assert connected.wait(10), "CONNACK timeout"
    payload = json.dumps({
        "experiment_id": exp_id,
        "sensor_id": "collector",
        "seq": 1,
        "sent_at": "2026-12-30T00:00:00.000000Z",
        "value": 99.9,
    })
    info = client.publish(topic, payload, qos=1, retain=False)
    info.wait_for_publish(timeout=10)
    rc = pub_rc.get(info.mid)
    print(f"collector publish PUBACK reason={rc}")
    sys.exit(3 if (rc is not None and rc.is_failure) else 0)
finally:
    client.disconnect()
    client.loop_stop()
PY
echo "collector->sensor1_topic exit_code=$code"
[[ $code -eq 3 ]]

sleep 2
run collector sh -c "kill -TERM \$(cat '$probe_pid_file') 2>/dev/null || true"
wait "$probe_bg" || true

probe_lines=$(run collector sh -ec "wc -l < '$probe_csv_file'" | tr -d '[:space:]')
echo "Unauthorized probe CSV line count (header only = 1): $probe_lines"
[[ $probe_lines -eq 1 ]]
cleanup_probe
trap - EXIT

docker compose logs --since "$acl_since" --no-log-prefix broker > "$out/broker-acl.log"
echo "--- Broker ACL log excerpts ---"
grep -E 'Denied PUBLISH|not authorised|CONNACK' "$out/broker-acl.log"
denied_count=$(grep -c 'Denied PUBLISH' "$out/broker-acl.log")
echo "Denied PUBLISH count in broker log: $denied_count"
[[ $denied_count -ge 3 ]]
grep -F "campus/${group_id}/sensor2/temperature" "$out/broker-acl.log" | grep -F 'Denied PUBLISH'
grep -F "campus/${group_id}/sensor1/temperature" "$out/broker-acl.log" | grep -F 'Denied PUBLISH'

echo "=== Network isolation tests (L3/L4 layer, separate from ACL) ==="
for app in app1 app2; do
    app_ip=$(ip_of "$app" backend)
    url="http://${app_ip}:8080/health"
    echo "Confirm target running: proxy -> $app ($url)"
    [[ $(run proxy wget -T 3 -qO- "$url") == ok ]]
    for sensor in sensor1 sensor2; do
        echo "Negative isolation test: $sensor -> $app (${app_ip}:8080)"
        run "$sensor" python - "$app_ip" <<'PY'
import socket, sys
ip = sys.argv[1]
try:
    with socket.create_connection((ip, 8080), timeout=2):
        print(f"ERROR: sensor unexpectedly connected to {ip}:8080", file=sys.stderr)
        sys.exit(1)
except OSError as exc:
    print(f"Blocked as expected: {exc}")
PY
    done
done

for net in devices backend; do
    b_ip=$(ip_of broker "$net")
    echo "Negative isolation test: client1 -> broker ($net ${b_ip}:8883)"
    run client1 python - "$b_ip" <<'PY'
import socket, sys
ip = sys.argv[1]
try:
    with socket.create_connection((ip, 8883), timeout=2):
        print(f"ERROR: client1 unexpectedly connected to {ip}:8883", file=sys.stderr)
        sys.exit(1)
except OSError as exc:
    print(f"Blocked as expected: {exc}")
PY
done

echo "=== 60-second end-to-end MQTT data collection test ==="
exp_id="stage2_baseline_$(date -u +%Y%m%dT%H%M%SZ)"
exp_since=$(date -u +%FT%TZ)
col_pid_file="/tmp/${exp_id}.pid"
col_ready_file="/tmp/${exp_id}.ready"
col_csv_container="/data/raw/${exp_id}.csv"
col_csv_host="results/raw/${exp_id}.csv"

cleanup_exp() {
    run collector sh -c "
        if [ -s '$col_pid_file' ]; then
            kill -TERM \$(cat '$col_pid_file') 2>/dev/null || true
        fi
        rm -f '$col_pid_file' '$col_ready_file'
    " >/dev/null 2>&1 || true
}
trap cleanup_exp EXIT

run collector sh -ec "
    echo \$\$ > '$col_pid_file'
    exec python -u /app/collector.py \
        --experiment-id '$exp_id' \
        --filter-experiment \
        --qos 1 \
        --profile P0 \
        --repeat 1 \
        --output '$col_csv_container' \
        --ready-file '$col_ready_file' \
        --duration $((COLLECT_COUNT + 30))
" &
col_bg=$!

for _ in $(seq 1 50); do
    if run collector test -s "$col_ready_file"; then
        break
    fi
    sleep 0.2
done
run collector test -s "$col_ready_file"

run sensor1 python -u /app/sensor.py \
    --experiment-id "$exp_id" \
    --count "$COLLECT_COUNT" \
    --interval 1.0 \
    --qos 0 &
s1_bg=$!

run sensor2 python -u /app/sensor.py \
    --experiment-id "$exp_id" \
    --count "$COLLECT_COUNT" \
    --interval 1.0 \
    --qos 0 &
s2_bg=$!

wait "$s1_bg"
wait "$s2_bg"
sleep 3
run collector sh -c "kill -TERM \$(cat '$col_pid_file') 2>/dev/null || true"
wait "$col_bg"
cleanup_exp
trap - EXIT

docker compose logs --since "$exp_since" --no-log-prefix broker > "$out/broker-collection.log"

run collector python - "$col_csv_container" "$exp_id" "$COLLECT_COUNT" <<'PY'
import csv, math, statistics, sys
from datetime import datetime

path, exp_id, expected = sys.argv[1], sys.argv[2], int(sys.argv[3])
expected_header = [
    "experiment_id", "profile", "repeat", "qos", "topic",
    "sensor_id", "seq", "value", "sent_at", "received_at", "latency_ms", "success",
]

with open(path, newline="", encoding="utf-8") as handle:
    reader = csv.DictReader(handle)
    assert reader.fieldnames == expected_header, f"Unexpected header: {reader.fieldnames}"
    rows = list(reader)

assert rows, "CSV has no rows"
by_sensor = {"sensor1": [], "sensor2": []}
seen = set()
duplicates = 0
times = []

for row in rows:
    assert row["experiment_id"] == exp_id, f"Mixed experiment_id: {row['experiment_id']}"
    assert row["success"] == "true", f"Row marked failed: {row}"
    key = (row["experiment_id"], row["sensor_id"], int(row["seq"]))
    if key in seen:
        duplicates += 1
    else:
        seen.add(key)
    by_sensor[row["sensor_id"]].append((float(row["value"]), float(row["latency_ms"])))
    times.append(datetime.fromisoformat(row["sent_at"].replace("Z", "+00:00")))
    times.append(datetime.fromisoformat(row["received_at"].replace("Z", "+00:00")))

span_s = (max(times) - min(times)).total_seconds()
print(f"CSV verified: {path}")
print(f"Total rows={len(rows)} unique={len(seen)} duplicates={duplicates} span_s={span_s:.2f}")
assert len(seen) == 2 * expected, f"Expected {2 * expected} unique messages, got {len(seen)}"
assert span_s >= max(0.0, expected - 2.0), f"Collection span too short: {span_s:.2f}s"

means = {}
for sid, entries in by_sensor.items():
    vals = [v for v, _ in entries]
    lats = sorted(lat for _, lat in entries)
    p95_idx = max(0, math.ceil(0.95 * len(lats)) - 1)
    means[sid] = statistics.mean(vals)
    print(
        f"{sid}: count={len(entries)} temp_mean={means[sid]:.2f}C "
        f"temp_min={min(vals):.2f}C temp_max={max(vals):.2f}C "
        f"lat_median={statistics.median(lats):.3f}ms lat_p95={lats[p95_idx]:.3f}ms"
    )
assert means["sensor1"] > means["sensor2"], "Expected indoor sensor1 mean > outdoor sensor2 mean"
PY

echo "Collected CSV saved at: $col_csv_host"
echo "MQTT security, isolation, and 60s data collection checks passed"
