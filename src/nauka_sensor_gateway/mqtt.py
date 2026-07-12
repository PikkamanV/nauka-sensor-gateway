from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Callable, Coroutine
from typing import Any

from .config import Config
from .ha.discovery import all_discovery, topic

LOG = logging.getLogger(__name__)


class MqttClient:
    def __init__(self, config: Config) -> None:
        self.config = config
        self._client: Any = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._connected = asyncio.Event()
        self._birth_callback: Callable[[], Coroutine[Any, Any, None]] | None = None

    def set_birth_callback(self, callback: Callable[[], Coroutine[Any, Any, None]]) -> None:
        self._birth_callback = callback

    async def start(self) -> None:
        import paho.mqtt.client as mqtt

        self._loop = asyncio.get_running_loop()
        self._client = mqtt.Client(
            callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
            client_id=self.config.mqtt_client_id,
            protocol=mqtt.MQTTv311,
        )
        if self.config.mqtt_username:
            self._client.username_pw_set(self.config.mqtt_username, self.config.mqtt_password)
        self._client.will_set(topic(self.config, "status"), "offline", qos=1, retain=True)
        self._client.reconnect_delay_set(min_delay=1, max_delay=60)
        self._client.on_connect = self._on_connect
        self._client.on_disconnect = self._on_disconnect
        self._client.on_message = self._on_message
        self._client.connect_async(self.config.mqtt_host, self.config.mqtt_port, keepalive=60)
        self._client.loop_start()
        await self._connected.wait()

    def _on_connect(
        self, client: Any, userdata: Any, flags: Any, reason_code: Any, properties: Any
    ) -> None:
        if reason_code != 0:
            LOG.error("MQTT connection rejected: %s", reason_code)
            return
        LOG.info("Connected to MQTT broker")
        client.subscribe(f"{self.config.ha_discovery_prefix}/status", qos=1)
        client.publish(topic(self.config, "status"), "online", qos=1, retain=True)
        if self._loop:
            self._loop.call_soon_threadsafe(self._connected.set)
            if self._birth_callback:
                asyncio.run_coroutine_threadsafe(self._birth_callback(), self._loop)

    def _on_disconnect(
        self, client: Any, userdata: Any, disconnect_flags: Any, reason_code: Any, properties: Any
    ) -> None:
        LOG.warning("Disconnected from MQTT broker: %s", reason_code)
        if self._loop:
            self._loop.call_soon_threadsafe(self._connected.clear)

    def _on_message(self, client: Any, userdata: Any, message: Any) -> None:
        if (
            message.topic == f"{self.config.ha_discovery_prefix}/status"
            and message.payload == b"online"
        ):
            LOG.info("Home Assistant birth message received")
            if self._loop and self._birth_callback:
                asyncio.run_coroutine_threadsafe(self._birth_callback(), self._loop)

    async def wait_connected(self) -> None:
        await self._connected.wait()

    async def publish(
        self, mqtt_topic: str, payload: str | dict[str, Any], *, retain: bool = False
    ) -> None:
        await self.wait_connected()
        if isinstance(payload, dict):
            payload = json.dumps(payload, separators=(",", ":"), ensure_ascii=False)
        info = self._client.publish(mqtt_topic, payload, qos=1, retain=retain)
        await asyncio.to_thread(info.wait_for_publish, 10)

    async def publish_discovery(self) -> None:
        for mqtt_topic, payload in all_discovery(self.config):
            await self.publish(mqtt_topic, payload, retain=True)

    async def stop(self) -> None:
        if self._client is None:
            return
        if self._connected.is_set():
            await self.publish(topic(self.config, "omron", "status"), "offline", retain=True)
            await self.publish(topic(self.config, "co2mini", "status"), "offline", retain=True)
            await self.publish(topic(self.config, "status"), "offline", retain=True)
        self._client.disconnect()
        self._client.loop_stop()
        self._connected.clear()
