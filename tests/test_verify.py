import json
import os
import runpy
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

from nauka_sensor_gateway import mqtt
from nauka_sensor_gateway.config import Settings
from nauka_sensor_gateway.ha.discovery import discovery

VERIFY = Path(__file__).resolve().parents[1] / "packaging/verify_mqtt.py"


@pytest.fixture
def broker(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for name in list(os.environ):
        if name.startswith("NAUKA_"):
            monkeypatch.delenv(name)
    (tmp_path / ".env").write_text(
        "NAUKA_MQTT_HOST=ha.example\nNAUKA_MQTT_PORT=2883\nNAUKA_MQTT_USERNAME=nauka\n"
        "NAUKA_MQTT_PASSWORD='a${b}#c'\nNAUKA_GATEWAY_ID=office\nNAUKA_HA_DISCOVERY_PREFIX=ha\n"
    )

    class Client:
        rejected = False
        subscribed = False

        def connect(self, host, port):
            assert (host, port) == ("ha.example", 2883)

        def loop_start(self):
            self.on_connect(self, None, None, SimpleNamespace(is_failure=self.rejected), None)

        def subscribe(self, topics):
            self.subscribed = True
            cfg = Settings(gateway="office", prefix="ha")
            configs = dict(discovery(cfg))
            assert len(topics) == 7
            for topic, qos in topics:
                assert qos == 1

                def send(data, retained, topic=topic):
                    self.on_message(
                        self, None, SimpleNamespace(topic=topic, payload=data, retain=retained)
                    )

                if topic in configs:
                    send(json.dumps(configs[topic]), True)
                    continue
                assert topic.startswith(cfg.base + "/")
                if topic.endswith("/status"):
                    send(b"online", True)
                else:
                    for age in [5, 1]:
                        stamp = datetime.now(UTC) - timedelta(seconds=age)
                        send(json.dumps({"timestamp": stamp.isoformat(), "omron": "online"}), False)

        def disconnect(self):
            pass

        def loop_stop(self):
            pass

    client = Client()

    def make_client(cfg):
        assert cfg.user == "nauka" and cfg.password == "a${b}#c"
        return client

    monkeypatch.setattr(mqtt, "make_client", make_client)
    return client


def test_verify_remote_broker(broker, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["verify", "--sensor", "omron"])
    runpy.run_path(str(VERIFY), run_name="__main__")
    assert broker.subscribed


def test_preflight_rejected(broker, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["verify", "--connect-only"])
    broker.rejected = True
    with pytest.raises(SystemExit, match="connection refused"):
        runpy.run_path(str(VERIFY), run_name="__main__")
    assert not broker.subscribed
