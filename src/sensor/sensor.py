import argparse
import json
import math
import os
import random
import signal
import ssl
import sys
import threading
import time
import uuid
from datetime import datetime, timezone

import paho.mqtt.client as mqtt

# Greenhouse indoor (sensor1) vs outdoor (sensor2) synthetic temperature profiles.
SENSOR_DEFAULTS = {
    "sensor1": {
        "mean": 24.0,
        "std": 0.6,
        "drift_amp": 0.8,
        "drift_period": 120.0,
        "min": 18.0,
        "max": 32.0,
    },
    "sensor2": {
        "mean": 14.5,
        "std": 2.2,
        "drift_amp": 1.5,
        "drift_period": 180.0,
        "min": -5.0,
        "max": 35.0,
    },
}


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def env_float(name: str, default: float) -> float:
    raw = os.environ.get(name)
    return float(raw) if raw not in (None, "") else default


def env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    return int(raw) if raw not in (None, "") else default


def load_password(password: str | None, password_file: str) -> str:
    if password is not None:
        return password
    with open(password_file, encoding="utf-8") as handle:
        return handle.read().strip()


def generate_temperature(
    seq: int,
    rng: random.Random,
    mean: float,
    std: float,
    drift_amp: float,
    drift_period: float,
    min_val: float,
    max_val: float,
) -> float:
    drift = 0.0
    if drift_period > 0:
        drift = drift_amp * math.sin(2.0 * math.pi * seq / drift_period)
    sample = mean + drift + rng.gauss(0.0, std)
    clamped = max(min_val, min(max_val, sample))
    return round(clamped, 2)


def env_optional_float(name: str) -> float | None:
    raw = os.environ.get(name)
    return float(raw) if raw not in (None, "") else None


def build_parser() -> argparse.ArgumentParser:
    sensor_id = os.environ.get("SENSOR_ID", "sensor1")
    group_id = os.environ.get("GROUP_ID", "g10")

    parser = argparse.ArgumentParser(
        description="Publish synthetic greenhouse temperature readings over MQTT 5.0/TLS."
    )
    parser.add_argument("--sensor-id", default=sensor_id)
    parser.add_argument("--group-id", default=group_id)
    parser.add_argument("--topic", default=os.environ.get("MQTT_TOPIC", ""))
    parser.add_argument("--broker-host", default=os.environ.get("MQTT_HOST", "broker"))
    parser.add_argument("--broker-port", type=int, default=env_int("MQTT_PORT", 8883))
    parser.add_argument("--ca-file", default=os.environ.get("MQTT_CA_FILE", "/run/mqtt/ca.crt"))
    parser.add_argument("--username", default=os.environ.get("MQTT_USERNAME"))
    parser.add_argument(
        "--password-file", default=os.environ.get("MQTT_PASSWORD_FILE", "/run/mqtt/password")
    )
    parser.add_argument("--password", default=os.environ.get("MQTT_PASSWORD"))
    parser.add_argument("--qos", type=int, choices=(0, 1), default=env_int("MQTT_QOS", 0))
    parser.add_argument("--count", type=int, default=env_int("MESSAGE_COUNT", 0))
    parser.add_argument(
        "--interval", type=float, default=env_float("PUBLISH_INTERVAL", 1.0)
    )
    parser.add_argument(
        "--experiment-id", default=os.environ.get("EXPERIMENT_ID", "live")
    )
    parser.add_argument("--temp-mean", type=float, default=env_optional_float("TEMP_MEAN"))
    parser.add_argument("--temp-std", type=float, default=env_optional_float("TEMP_STD"))
    parser.add_argument(
        "--temp-drift-amp",
        type=float,
        default=env_optional_float("TEMP_DRIFT_AMP"),
    )
    parser.add_argument(
        "--temp-drift-period",
        type=float,
        default=env_optional_float("TEMP_DRIFT_PERIOD"),
    )
    parser.add_argument("--temp-min", type=float, default=env_optional_float("TEMP_MIN"))
    parser.add_argument("--temp-max", type=float, default=env_optional_float("TEMP_MAX"))
    parser.add_argument(
        "--seed",
        type=int,
        default=int(os.environ["RANDOM_SEED"]) if os.environ.get("RANDOM_SEED") else None,
    )
    parser.add_argument("--connect-timeout", type=float, default=10.0)
    parser.add_argument("--publish-timeout", type=float, default=10.0)
    return parser


def resolve_temp_params(args: argparse.Namespace) -> dict[str, float]:
    defaults = SENSOR_DEFAULTS.get(args.sensor_id, SENSOR_DEFAULTS["sensor1"])
    return {
        "mean": defaults["mean"] if args.temp_mean is None else args.temp_mean,
        "std": defaults["std"] if args.temp_std is None else args.temp_std,
        "drift_amp": defaults["drift_amp"] if args.temp_drift_amp is None else args.temp_drift_amp,
        "drift_period": (
            defaults["drift_period"]
            if args.temp_drift_period is None
            else args.temp_drift_period
        ),
        "min": defaults["min"] if args.temp_min is None else args.temp_min,
        "max": defaults["max"] if args.temp_max is None else args.temp_max,
    }


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.count < 0:
        print("Error: --count must be >= 0", file=sys.stderr)
        return 1
    if args.interval < 0:
        print("Error: --interval must be >= 0", file=sys.stderr)
        return 1

    temp_params = resolve_temp_params(args)

    topic = args.topic or f"campus/{args.group_id}/{args.sensor_id}/temperature"
    username = args.sensor_id if args.username is None else args.username
    password = load_password(args.password, args.password_file) if username != "" else None

    stop_event = threading.Event()
    connected_event = threading.Event()
    connect_state: dict[str, object] = {"rc": None}
    publish_results: dict[int, object] = {}
    publish_lock = threading.Lock()

    def handle_signal(signum: int, _frame: object) -> None:
        print(f"Received signal {signum}, stopping {args.sensor_id}", file=sys.stderr)
        stop_event.set()

    signal.signal(signal.SIGTERM, handle_signal)
    signal.signal(signal.SIGINT, handle_signal)

    client_id = f"{args.sensor_id}-{uuid.uuid4().hex[:8]}"
    client = mqtt.Client(
        callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
        client_id=client_id,
        protocol=mqtt.MQTTv5,
    )
    client.tls_set(
        ca_certs=args.ca_file,
        cert_reqs=ssl.CERT_REQUIRED,
        tls_version=ssl.PROTOCOL_TLS_CLIENT,
    )
    client.tls_insecure_set(False)
    if username != "":
        client.username_pw_set(username, password)

    def on_connect(_client, _userdata, _flags, reason_code, _properties) -> None:
        connect_state["rc"] = reason_code
        connected_event.set()
        if reason_code.is_failure:
            print(
                f"MQTT connect rejected for {args.sensor_id}: {reason_code}",
                file=sys.stderr,
            )

    def on_publish(_client, _userdata, mid, reason_code, _properties) -> None:
        with publish_lock:
            publish_results[mid] = reason_code

    client.on_connect = on_connect
    client.on_publish = on_publish

    try:
        client.connect(args.broker_host, args.broker_port, keepalive=60, clean_start=True)
    except (OSError, ssl.SSLError, ValueError) as exc:
        print(f"Failed to connect to {args.broker_host}:{args.broker_port}: {exc}", file=sys.stderr)
        return 1

    client.loop_start()
    try:
        if not connected_event.wait(args.connect_timeout):
            print("Timed out waiting for MQTT CONNACK", file=sys.stderr)
            return 1
        connect_rc = connect_state["rc"]
        if connect_rc is None or connect_rc.is_failure:
            return 2

        rng = random.Random(args.seed)
        seq = 0
        start_mono = time.monotonic()
        pending: list[tuple[int, mqtt.MQTTMessageInfo]] = []
        error_count = 0

        print(
            f"Connected sensor={args.sensor_id} topic={topic} qos={args.qos} "
            f"experiment_id={args.experiment_id} count={args.count}"
        )

        while not stop_event.is_set() and (args.count == 0 or seq < args.count):
            seq += 1
            value = generate_temperature(
                seq=seq,
                rng=rng,
                mean=temp_params["mean"],
                std=temp_params["std"],
                drift_amp=temp_params["drift_amp"],
                drift_period=temp_params["drift_period"],
                min_val=temp_params["min"],
                max_val=temp_params["max"],
            )
            payload = {
                "experiment_id": args.experiment_id,
                "sensor_id": args.sensor_id,
                "seq": seq,
                "sent_at": utc_now_iso(),
                "value": value,
            }
            info = client.publish(
                topic,
                json.dumps(payload, separators=(",", ":")),
                qos=args.qos,
                retain=False,
            )
            if info.rc != mqtt.MQTT_ERR_SUCCESS:
                print(
                    f"Publish enqueue failed seq={seq} rc={info.rc}",
                    file=sys.stderr,
                )
                error_count += 1
            elif args.count > 0:
                pending.append((seq, info))
            else:
                # Avoid unbounded growth in long-running continuous mode.
                with publish_lock:
                    if len(publish_results) > 1000:
                        publish_results.clear()

            if args.count == 0 or seq < args.count:
                delay = (start_mono + seq * args.interval) - time.monotonic()
                if delay > 0:
                    stop_event.wait(delay)

        rejected_count = 0
        if pending:
            deadline = time.monotonic() + args.publish_timeout
            for msg_seq, info in pending:
                remaining = max(0.0, deadline - time.monotonic())
                try:
                    info.wait_for_publish(timeout=remaining)
                except (RuntimeError, ValueError) as exc:
                    print(f"Wait for publish failed seq={msg_seq}: {exc}", file=sys.stderr)
                    error_count += 1
                    continue
                if not info.is_published():
                    print(f"Publish timed out seq={msg_seq} mid={info.mid}", file=sys.stderr)
                    error_count += 1
                    continue
                with publish_lock:
                    rc = publish_results.get(info.mid)
                if rc is not None and rc.is_failure:
                    print(
                        f"Publish rejected by broker seq={msg_seq} mid={info.mid} reason={rc}",
                        file=sys.stderr,
                    )
                    rejected_count += 1

        print(
            f"Finished sensor={args.sensor_id} published={seq} "
            f"rejected={rejected_count} errors={error_count}"
        )
        if rejected_count > 0:
            return 3
        if error_count > 0:
            return 1
        return 0
    finally:
        client.disconnect()
        client.loop_stop()


if __name__ == "__main__":
    raise SystemExit(main())
