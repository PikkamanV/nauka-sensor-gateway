import json
import logging
import threading
from typing import Any

import paho.mqtt.client as mqtt

from .config import Settings


def make_client(cfg: Settings, client_id: str = "") -> mqtt.Client:
    """Use an independent, broker-assigned ID for diagnostic connections."""
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=client_id)
    if cfg.user:
        client.username_pw_set(cfg.user, cfg.password)
    if cfg.tls:
        client.tls_set(ca_certs=cfg.ca or None)
    return client


class Broker:
    def __init__(self, cfg: Settings):
        self.cfg = cfg
        self.restore = threading.Event()
        client = make_client(cfg, "nauka-v2-" + cfg.gateway)
        self.client = client
        client.enable_logger()
        client.reconnect_delay_set(1, 60)
        client.max_queued_messages_set(16)
        client.will_set(cfg.base + "/status", "offline", qos=1, retain=True)
        client.on_connect = self.connected
        client.on_message = self.message

    def connected(
        self, client: mqtt.Client, userdata: Any, flags: Any, reason: Any, properties: Any
    ) -> None:
        if reason.is_failure:
            logging.error("MQTT connection rejected: %s", reason)
            return
        client.subscribe(self.cfg.prefix + "/status", qos=1)
        self.restore.set()

    def message(self, client: mqtt.Client, userdata: Any, msg: mqtt.MQTTMessage) -> None:
        if msg.payload == b"online":
            self.restore.set()

    def start(self) -> None:
        self.client.connect_async(self.cfg.host, self.cfg.port, keepalive=30)
        self.client.loop_start()

    def send(self, topic: str, body: object, retain: bool) -> None:
        payload = body if isinstance(body, str) else json.dumps(body, allow_nan=False)
        receipt = self.client.publish(topic, payload, qos=int(retain), retain=retain)
        if receipt.rc != mqtt.MQTT_ERR_SUCCESS:
            raise ConnectionError(mqtt.error_string(receipt.rc))
        receipt.wait_for_publish(timeout=3)
        if not receipt.is_published():
            raise TimeoutError(topic)

    def close(self) -> None:
        try:
            if self.client.is_connected():
                self.send(self.cfg.base + "/status", "offline", True)
        except (OSError, RuntimeError, ValueError) as exc:
            logging.warning("offline publish failed: %s", exc)
        finally:
            self.client.disconnect()
            self.client.loop_stop()
