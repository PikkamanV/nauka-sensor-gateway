"""Watch live telemetry without opening USB devices or publishing to the broker."""

import argparse
import json
from datetime import datetime
from queue import Empty, Queue
from time import monotonic, time

from dotenv import load_dotenv

from nauka_sensor_gateway.config import Settings
from nauka_sensor_gateway.ha.discovery import discovery
from nauka_sensor_gateway.mqtt import make_client


def check(cfg: Settings, sensors: list[str], messages: Queue) -> None:
    pending = {topic for topic, _ in discovery(cfg)}
    devices = ["gateway", *sensors]
    online = {cfg.base + "/status", *(f"{cfg.base}/{key}/status" for key in sensors)}
    statuses = {}
    samples: dict[str, list[float]] = {key: [] for key in devices}
    deadline = monotonic() + max(45, 3 * cfg.interval + 15)
    while (remaining := deadline - monotonic()) > 0:
        try:
            message = messages.get(timeout=remaining)
        except Empty:
            break
        if isinstance(message, str):
            raise SystemExit(message)
        topic = message.topic
        if topic in pending and message.retain and json.loads(message.payload).get("components"):
            pending.remove(topic)
        elif topic in online:
            statuses[topic] = message.payload
        elif topic.endswith("/state") and not message.retain:
            key = topic.split("/")[-2]
            if key not in samples:
                continue
            row = json.loads(message.payload)
            stamp = datetime.fromisoformat(row["timestamp"]).timestamp()
            if not 0 <= time() - stamp < cfg.expiry:
                continue
            if key == "gateway" and not all(row.get(s) == "online" for s in sensors):
                continue
            if samples[key] and stamp <= samples[key][-1]:
                continue
            samples[key].append(stamp)
            print(key, row["timestamp"], flush=True)
        if (
            not pending
            and all(statuses.get(t) == b"online" for t in online)
            and all(len(rows) >= 2 for rows in samples.values())
        ):
            print("OK: Discovery, online status and two live samples per device")
            return
    missing = [t for t in online if statuses.get(t) != b"online"]
    incomplete = [key for key, rows in samples.items() if len(rows) < 2]
    raise SystemExit(
        f"Timeout: missing config={sorted(pending)}, offline={missing}, "
        f"missing updates={incomplete}"
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sensor", choices=["omron", "co2mini"])
    parser.add_argument("--connect-only", action="store_true")
    args = parser.parse_args()
    try:
        with open(".env") as env:
            load_dotenv(stream=env, interpolate=False)
        cfg = Settings.load()
        client = make_client(cfg)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    if not cfg.user or not cfg.password:
        parser.error("Set NAUKA_MQTT_USERNAME and NAUKA_MQTT_PASSWORD for Home Assistant.")
    messages: Queue = Queue()
    sensors = [args.sensor] if args.sensor else ["omron", "co2mini"]
    topics = [topic for topic, _ in discovery(cfg)]
    topics += [cfg.base + "/status", cfg.base + "/gateway/state"]
    topics += [f"{cfg.base}/{sensor}/{kind}" for sensor in sensors for kind in ("state", "status")]

    def connected(client, userdata, flags, reason, properties):
        if reason.is_failure:
            messages.put(f"MQTT connection refused: {reason}")
        elif args.connect_only:
            messages.put(None)
        else:
            client.subscribe([(topic, 1) for topic in topics])

    def subscribed(client, userdata, mid, reasons, properties):
        if any(reason.is_failure for reason in reasons):
            messages.put(
                "Subscription refused. Check read permissions for gateway and Discovery topics."
            )

    client.on_connect = connected
    client.on_subscribe = subscribed
    client.on_message = lambda client, userdata, message: messages.put(message)
    client.connect_timeout = 5
    try:
        client.connect(cfg.host, cfg.port)
    except OSError as exc:
        parser.error(f"MQTT {cfg.host}:{cfg.port}: {exc}")
    client.loop_start()
    try:
        if args.connect_only:
            try:
                error = messages.get(timeout=8)
            except Empty:
                raise SystemExit("MQTT connection timed out") from None
            if error:
                raise SystemExit(error)
            print(f"OK: MQTT {cfg.host}:{cfg.port}")
        else:
            check(cfg, sensors, messages)
    finally:
        client.disconnect()
        client.loop_stop()


if __name__ == "__main__":
    main()
