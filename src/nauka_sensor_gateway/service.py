from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable, Coroutine
from typing import Any, Protocol

from .config import Config
from .drivers.co2mini import Co2MiniDriver
from .drivers.omron_2jciebu import OmronDriver
from .ha.discovery import topic
from .mqtt import MqttClient
from .util import ExponentialBackoff, utc_now

LOG = logging.getLogger(__name__)


class Driver(Protocol):
    def open(self) -> None: ...
    def read(self) -> Any: ...
    def close(self) -> None: ...


class Publisher(Protocol):
    def set_birth_callback(self, callback: Callable[[], Coroutine[Any, Any, None]]) -> None: ...
    async def start(self) -> None: ...
    async def publish(
        self, mqtt_topic: str, payload: str | dict[str, Any], *, retain: bool = False
    ) -> None: ...
    async def publish_discovery(self) -> None: ...
    async def stop(self) -> None: ...


class GatewayService:
    def __init__(
        self,
        config: Config,
        mqtt: Publisher | None = None,
        omron_factory: Callable[[], Driver] | None = None,
        co2mini_factory: Callable[[], Driver] | None = None,
    ) -> None:
        self.config = config
        self.mqtt = mqtt or MqttClient(config)
        self.omron_factory = omron_factory or (lambda: OmronDriver(config.omron_port))
        self.co2mini_factory = co2mini_factory or (lambda: Co2MiniDriver(config.co2mini_path))
        self.latest: dict[str, dict[str, Any]] = {}
        self._stop = asyncio.Event()
        self.mqtt.set_birth_callback(self.republish)

    async def republish(self) -> None:
        await self.mqtt.publish_discovery()
        for sensor, payload in self.latest.items():
            await self.mqtt.publish(topic(self.config, sensor, "state"), payload, retain=False)

    async def _publish_availability(self, name: str, status: str) -> None:
        try:
            await asyncio.wait_for(
                self.mqtt.publish(topic(self.config, name, "status"), status, retain=True),
                timeout=1,
            )
        except TimeoutError:
            LOG.warning("Timed out publishing %s availability: %s", name, status)
        except Exception:
            LOG.exception("Failed to publish %s availability: %s", name, status)

    async def _sensor_worker(self, name: str, factory: Callable[[], Driver]) -> None:
        backoff = ExponentialBackoff()
        while not self._stop.is_set():
            driver = factory()
            try:
                await asyncio.to_thread(driver.open)
                await self._publish_availability(name, "online")
                LOG.info("%s sensor connected", name)
                backoff.reset()
                while not self._stop.is_set():
                    measurement = await asyncio.to_thread(driver.read)
                    payload = measurement.as_dict()
                    self.latest[name] = payload
                    await self.mqtt.publish(
                        topic(self.config, name, "state"), payload, retain=False
                    )
                    await self.mqtt.publish(
                        topic(self.config, "state"), {"timestamp": utc_now()}, retain=False
                    )
                    try:
                        await asyncio.wait_for(
                            self._stop.wait(), timeout=self.config.poll_interval_seconds
                        )
                    except TimeoutError:
                        pass
            except asyncio.CancelledError:
                raise
            except Exception:
                LOG.exception("%s sensor unavailable; retrying", name)
            finally:
                try:
                    await asyncio.to_thread(driver.close)
                except Exception:
                    LOG.exception("Failed to close %s sensor", name)
                await self._publish_availability(name, "offline")
            if not self._stop.is_set():
                try:
                    await asyncio.wait_for(self._stop.wait(), timeout=backoff.next())
                except TimeoutError:
                    pass

    async def run(self) -> None:
        await self.mqtt.start()
        try:
            await self.republish()
            workers = [
                asyncio.create_task(self._sensor_worker("omron", self.omron_factory)),
                asyncio.create_task(self._sensor_worker("co2mini", self.co2mini_factory)),
            ]
            try:
                await self._stop.wait()
            finally:
                for worker in workers:
                    worker.cancel()
                await asyncio.gather(*workers, return_exceptions=True)
        finally:
            await self.mqtt.stop()

    async def stop(self) -> None:
        self._stop.set()
