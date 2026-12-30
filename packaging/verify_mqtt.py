"""Watch live telemetry without opening USB devices or publishing to the broker."""

import argparse
import json
from datetime import datetime
from queue import Empty, Queue
from time import monotonic, time

import paho.mqtt.client as mqtt
from dotenv import dotenv_values

from nauka_sensor_gateway.config import Settings
from nauka_sensor_gateway.ha.discovery import discovery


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
    args = parser.parse_args()
    settings = dotenv_values(".env", interpolate=False)
    cfg = Settings(
        interval=int(settings.get("NAUKA_POLL_INTERVAL_SECONDS") or 10),
        expiry=int(settings.get("NAUKA_EXPIRE_AFTER_SECONDS") or 60),
    )
    creds = dotenv_values(".env.homeassistant", interpolate=False)
    messages: Queue = Queue()
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.username_pw_set(creds["MQTT_USERNAME"], creds["MQTT_PASSWORD"])

    def connected(client, userdata, flags, reason, properties):
        if reason.is_failure:
            messages.put(f"MQTT connection refused: {reason}")
            return
        client.subscribe([(cfg.base + "/#", 1), (cfg.prefix + "/device/+/config", 1)])

    client.on_connect = connected
    client.on_message = lambda client, userdata, message: messages.put(message)
    client.connect("127.0.0.1", 1883)
    client.loop_start()
    try:
        check(cfg, [args.sensor] if args.sensor else ["omron", "co2mini"], messages)
    finally:
        client.disconnect()
        client.loop_stop()


if __name__ == "__main__":
    main()
