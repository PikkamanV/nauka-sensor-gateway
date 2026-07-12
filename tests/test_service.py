import asyncio
from dataclasses import dataclass
from typing import Any

import pytest

from nauka_sensor_gateway.config import Config
from nauka_sensor_gateway.service import GatewayService


@pytest.fixture(autouse=True)
def run_blocking_calls_inline(monkeypatch):
    async def immediate_to_thread(function, *args, **kwargs):
        return function(*args, **kwargs)

    monkeypatch.setattr(asyncio, "to_thread", immediate_to_thread)


@dataclass
class Measurement:
    value: int

    def as_dict(self) -> dict[str, int]:
        return {"value": self.value}


class GoodDriver:
    def open(self) -> None:
        pass

    def read(self) -> Measurement:
        return Measurement(42)

    def close(self) -> None:
        pass


class MissingDriver:
    def open(self) -> None:
        raise OSError("not connected")

    def read(self) -> Measurement:
        raise AssertionError

    def close(self) -> None:
        pass


class BrokenDriver:
    def open(self) -> None:
        pass

    def read(self) -> Measurement:
        raise OSError("read failed")

    def close(self) -> None:
        pass


class FakeMqtt:
    def __init__(self) -> None:
        self.messages: list[tuple[str, Any, bool]] = []
        self.birth_callback = None
        self.stopped = False
        self.omron_state_published = asyncio.Event()
        self.co2mini_offline_published = asyncio.Event()

    def set_birth_callback(self, callback) -> None:
        self.birth_callback = callback

    async def start(self) -> None:
        pass

    async def publish(self, topic: str, payload: Any, *, retain: bool = False) -> None:
        self.messages.append((topic, payload, retain))
        if topic.endswith("/omron/state"):
            self.omron_state_published.set()
        if topic.endswith("/co2mini/status") and payload == "offline":
            self.co2mini_offline_published.set()

    async def publish_discovery(self) -> None:
        pass

    async def stop(self) -> None:
        self.stopped = True


class BlockedMqtt(FakeMqtt):
    def __init__(self) -> None:
        super().__init__()
        self.publish_started = asyncio.Event()

    async def publish(self, topic: str, payload: Any, *, retain: bool = False) -> None:
        self.publish_started.set()
        await asyncio.Event().wait()


@pytest.mark.asyncio
@pytest.mark.parametrize("co2mini_factory", [MissingDriver, BrokenDriver])
async def test_one_sensor_failure_does_not_stop_other_sensor(co2mini_factory) -> None:
    mqtt = FakeMqtt()
    service = GatewayService(
        Config(poll_interval_seconds=0.01),
        mqtt=mqtt,
        omron_factory=GoodDriver,
        co2mini_factory=co2mini_factory,
    )
    task = asyncio.create_task(service.run())
    try:
        await asyncio.wait_for(
            asyncio.gather(
                mqtt.omron_state_published.wait(),
                mqtt.co2mini_offline_published.wait(),
            ),
            1,
        )
    finally:
        await service.stop()
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
    assert any(topic.endswith("/omron/state") and not retain for topic, _, retain in mqtt.messages)
    assert ("nauka/sensor_gateway/co2mini/status", "offline", True) in mqtt.messages
    assert mqtt.stopped


@pytest.mark.asyncio
async def test_shutdown_completes_while_mqtt_publish_is_blocked() -> None:
    mqtt = BlockedMqtt()
    service = GatewayService(
        Config(),
        mqtt=mqtt,
        omron_factory=GoodDriver,
        co2mini_factory=GoodDriver,
    )
    task = asyncio.create_task(service.run())
    await asyncio.wait_for(mqtt.publish_started.wait(), 1)
    await service.stop()
    await asyncio.wait_for(task, 2)
    assert mqtt.stopped
