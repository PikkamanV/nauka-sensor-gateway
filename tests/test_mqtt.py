"""Opt-in integration test against a disposable local Mosquitto."""

import os
import socket
import subprocess
import time
from queue import Queue
from threading import Event, Thread

import paho.mqtt.client as mqtt
import pytest

from nauka_sensor_gateway import service
from nauka_sensor_gateway.config import Settings


@pytest.mark.skipif("MOSQUITTO_BIN" not in os.environ, reason="set MOSQUITTO_BIN to run")
def test_mqtt_round_trip(monkeypatch):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    cfg = Settings(host="127.0.0.1", port=port, interval=1)
    stop = Event()

    def fake(*args):
        while not stop.is_set():
            yield {"co2": 600, "temperature": 20}
            stop.wait(1)

    monkeypatch.setattr(service, "choose", lambda *_: "test")
    monkeypatch.setattr(service, "READERS", {"co2mini": fake})
    worker = Thread(target=service.run, args=(cfg, stop))
    messages = Queue()
    subscriber = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    subscriber.on_connect = lambda client, *_: client.subscribe("#")
    subscriber.on_message = lambda c, u, m: messages.put((m.topic, m.payload, m.retain))

    def expect(topic, body=None):
        end = time.monotonic() + 6
        while time.monotonic() < end:
            name, payload, retain = messages.get(timeout=6)
            if name == topic and (body is None or body == payload):
                return payload, retain
        pytest.fail(topic)

    with subprocess.Popen([os.environ["MOSQUITTO_BIN"], "-p", str(port)]) as process:
        try:
            for _ in range(50):
                assert process.poll() is None
                try:
                    subscriber.connect(cfg.host, cfg.port)
                    break
                except ConnectionRefusedError:
                    time.sleep(0.05)
            subscriber.loop_start()
            worker.start()
            config = "homeassistant/device/nauka_v2_default_co2mini/config"
            assert b"components" in expect(config)[0]
            assert b"600" in expect(cfg.base + "/co2mini/state")[0]
            expect(cfg.base + "/status", b"online")
            subscriber.publish("homeassistant/status", "online")
            expect(config)
            expect(cfg.base + "/status", b"online")
            process.terminate()
            process.wait(timeout=3)
            with subprocess.Popen([os.environ["MOSQUITTO_BIN"], "-p", str(port)]) as restarted:
                try:
                    expect(config)
                    expect(cfg.base + "/co2mini/state")
                    stop.set()
                    expect(cfg.base + "/status", b"offline")
                    worker.join(5)
                    assert not worker.is_alive()
                    subscriber.subscribe("#")
                    assert expect(config)[1]
                    assert expect(cfg.base + "/status", b"offline")[1]
                finally:
                    restarted.terminate()
        finally:
            stop.set()
            subscriber.disconnect()
            subscriber.loop_stop()
            process.terminate()
