import argparse
import csv
import json
import os
import signal
import ssl
import sys
import threading
import time
import uuid
from datetime import datetime, timezone

import paho.mqtt.client as mqtt

CSV_COLUMNS = [
    "experiment_id",
    "profile",
    "repeat",
    "qos",
    "topic",
    "sensor_id",
    "seq",
    "value",
    "sent_at",
    "received_at",
    "latency_ms",
    "success",
]


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def format_utc(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def parse_utc(value: str) -> datetime:
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    return int(raw) if raw not in (None, "") else default


def env_float(name: str, default: float) -> float:
    raw = os.environ.get(name)
    return float(raw) if raw not in (None, "") else default


def env_bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def load_password(password: str | None, password_file: str) -> str:
    if password is not None:
        return password
    with open(password_file, encoding="utf-8") as handle:
        return handle.read().strip()


def open_unique_csv(output_path: str | None, output_dir: str, experiment_id: str):
    if output_path:
        parent = os.path.dirname(output_path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        # Exclusive creation prevents accidental overwrite of previous experiment data.
        return output_path, open(output_path, "x", newline="", encoding="utf-8")

    os.makedirs(output_dir, exist_ok=True)
    safe_exp = "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in experiment_id)
    stamp = utc_now().strftime("%Y%m%dT%H%M%SZ")
    for suffix in range(1000):
        extra = f"-{suffix}" if suffix else ""
        candidate = os.path.join(output_dir, f"mqtt_{safe_exp}_{stamp}{extra}.csv")
        try:
            return candidate, open(candidate, "x", newline="", encoding="utf-8")
        except FileExistsError:
            continue
    raise RuntimeError(f"Could not create unique CSV file in {output_dir}")


def build_parser() -> argparse.ArgumentParser:
    group_id = os.environ.get("GROUP_ID", "g10")
    default_topics = (
        f"campus/{group_id}/sensor1/temperature,campus/{group_id}/sensor2/temperature"
    )
    parser = argparse.ArgumentParser(
        description="Subscribe to greenhouse sensor topics over MQTT 5.0/TLS and log to CSV."
    )
    parser.add_argument("--group-id", default=group_id)
    parser.add_argument(
        "--topics",
        default=os.environ.get("MQTT_TOPICS", default_topics),
        help="Comma-separated MQTT topics to subscribe to.",
    )
    parser.add_argument("--broker-host", default=os.environ.get("MQTT_HOST", "broker"))
    parser.add_argument("--broker-port", type=int, default=env_int("MQTT_PORT", 8883))
    parser.add_argument("--ca-file", default=os.environ.get("MQTT_CA_FILE", "/run/mqtt/ca.crt"))
    parser.add_argument("--username", default=os.environ.get("MQTT_USERNAME", "collector"))
    parser.add_argument(
        "--password-file", default=os.environ.get("MQTT_PASSWORD_FILE", "/run/mqtt/password")
    )
    parser.add_argument("--password", default=os.environ.get("MQTT_PASSWORD"))
    parser.add_argument("--qos", type=int, choices=(0, 1), default=env_int("MQTT_QOS", 1))
    parser.add_argument("--experiment-id", default=os.environ.get("EXPERIMENT_ID", "live"))
    parser.add_argument(
        "--filter-experiment",
        action="store_true",
        default=env_bool("FILTER_EXPERIMENT", False),
        help="Record only messages whose payload experiment_id matches --experiment-id.",
    )
    parser.add_argument("--profile", default=os.environ.get("NETWORK_PROFILE", "P0"))
    parser.add_argument("--repeat", type=int, default=env_int("REPEAT_NUM", 1))
    parser.add_argument("--output-dir", default=os.environ.get("OUTPUT_DIR", "/data/raw"))
    parser.add_argument("--output", default=os.environ.get("OUTPUT_FILE", ""))
    parser.add_argument(
        "--duration",
        type=float,
        default=env_float("COLLECT_DURATION", 0.0),
        help="Seconds to collect after subscribing (0 runs until stopped).",
    )
    parser.add_argument(
        "--ready-file",
        default=os.environ.get("READY_FILE", ""),
        help="Path created once the broker acknowledges subscriptions.",
    )
    parser.add_argument("--connect-timeout", type=float, default=10.0)
    return parser


def process_message(
    msg_topic: str,
    msg_qos: int,
    payload_bytes: bytes,
    received_dt: datetime,
    *,
    expected_experiment_id: str,
    filter_experiment: bool,
    profile: str,
    repeat: int,
) -> dict[str, object] | None:
    received_at = format_utc(received_dt)
    try:
        data = json.loads(payload_bytes.decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("JSON payload must be an object")
        exp_id = str(data.get("experiment_id", expected_experiment_id))
        if filter_experiment and exp_id != expected_experiment_id:
            return None
        sensor_id = str(data["sensor_id"])
        seq = int(data["seq"])
        value = float(data["value"])
        sent_at = str(data["sent_at"])
        sent_dt = parse_utc(sent_at)
        latency_ms = round((received_dt - sent_dt).total_seconds() * 1000.0, 3)
        return {
            "experiment_id": exp_id,
            "profile": profile,
            "repeat": repeat,
            "qos": msg_qos,
            "topic": msg_topic,
            "sensor_id": sensor_id,
            "seq": seq,
            "value": value,
            "sent_at": sent_at,
            "received_at": received_at,
            "latency_ms": latency_ms,
            "success": "true",
        }
    except (UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        print(f"Malformed message on {msg_topic}: {exc}", file=sys.stderr)
        if filter_experiment:
            return None
        return {
            "experiment_id": expected_experiment_id,
            "profile": profile,
            "repeat": repeat,
            "qos": msg_qos,
            "topic": msg_topic,
            "sensor_id": "",
            "seq": "",
            "value": "",
            "sent_at": "",
            "received_at": received_at,
            "latency_ms": "",
            "success": "false",
        }


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    topics = [t.strip() for t in args.topics.split(",") if t.strip()]
    if not topics:
        print("Error: at least one MQTT topic is required", file=sys.stderr)
        return 1
    if args.duration < 0:
        print("Error: --duration must be >= 0", file=sys.stderr)
        return 1

    if args.ready_file and os.path.exists(args.ready_file):
        os.remove(args.ready_file)

    password = load_password(args.password, args.password_file) if args.username != "" else None
    csv_path, csv_file = open_unique_csv(args.output or None, args.output_dir, args.experiment_id)
    writer = csv.DictWriter(csv_file, fieldnames=CSV_COLUMNS)
    writer.writeheader()
    csv_file.flush()

    stop_event = threading.Event()
    connected_event = threading.Event()
    subscribed_event = threading.Event()
    write_lock = threading.Lock()
    state: dict[str, object] = {"connect_rc": None, "subscribe_failed": False, "recorded": 0}

    def handle_signal(signum: int, _frame: object) -> None:
        print(f"Received signal {signum}, stopping collector", file=sys.stderr)
        stop_event.set()

    signal.signal(signal.SIGTERM, handle_signal)
    signal.signal(signal.SIGINT, handle_signal)

    client_id = f"collector-{uuid.uuid4().hex[:8]}"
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
    if args.username != "":
        client.username_pw_set(args.username, password)

    def on_connect(mqtt_client, _userdata, _flags, reason_code, _properties) -> None:
        state["connect_rc"] = reason_code
        connected_event.set()
        if reason_code.is_failure:
            print(f"MQTT connect rejected for collector: {reason_code}", file=sys.stderr)
            stop_event.set()
            return
        mqtt_client.subscribe([(t, args.qos) for t in topics])

    def on_subscribe(_client, _userdata, _mid, reason_code_list, _properties) -> None:
        failed = [rc for rc in reason_code_list if rc.is_failure]
        if failed:
            state["subscribe_failed"] = True
            print(f"Subscription rejected: {failed}", file=sys.stderr)
            stop_event.set()
        else:
            print(
                f"SUBSCRIBED topics={','.join(topics)} qos={args.qos} "
                f"experiment_id={args.experiment_id} output={csv_path}",
                flush=True,
            )
            if args.ready_file:
                with open(args.ready_file, "w", encoding="utf-8") as ready_handle:
                    ready_handle.write(f"{csv_path}\n")
        subscribed_event.set()

    def on_message(_client, _userdata, msg: mqtt.MQTTMessage) -> None:
        received_dt = utc_now()
        row = process_message(
            msg.topic,
            msg.qos,
            msg.payload,
            received_dt,
            expected_experiment_id=args.experiment_id,
            filter_experiment=args.filter_experiment,
            profile=args.profile,
            repeat=args.repeat,
        )
        if row is None:
            return
        with write_lock:
            writer.writerow(row)
            csv_file.flush()
            state["recorded"] = int(state["recorded"]) + 1

    client.on_connect = on_connect
    client.on_subscribe = on_subscribe
    client.on_message = on_message

    try:
        try:
            client.connect(args.broker_host, args.broker_port, keepalive=60, clean_start=True)
        except (OSError, ssl.SSLError, ValueError) as exc:
            print(
                f"Failed to connect to {args.broker_host}:{args.broker_port}: {exc}",
                file=sys.stderr,
            )
            return 1

        client.loop_start()
        try:
            if not connected_event.wait(args.connect_timeout):
                print("Timed out waiting for MQTT CONNACK", file=sys.stderr)
                return 1
            connect_rc = state["connect_rc"]
            if connect_rc is None or connect_rc.is_failure:
                return 2
            if not subscribed_event.wait(args.connect_timeout):
                print("Timed out waiting for MQTT SUBACK", file=sys.stderr)
                return 1
            if state["subscribe_failed"]:
                return 3

            if args.duration > 0:
                deadline = time.monotonic() + args.duration
                while not stop_event.is_set():
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        break
                    stop_event.wait(min(0.5, remaining))
            else:
                while not stop_event.is_set():
                    stop_event.wait(0.5)
        finally:
            client.disconnect()
            client.loop_stop()
    finally:
        csv_file.flush()
        csv_file.close()
        if args.ready_file and os.path.exists(args.ready_file):
            try:
                os.remove(args.ready_file)
            except OSError:
                pass

    print(f"Collector finished recorded={state['recorded']} output={csv_path}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
