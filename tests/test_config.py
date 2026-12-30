import pytest

from nauka_sensor_gateway.config import Settings


@pytest.mark.parametrize(
    "args",
    [
        {"gateway": "x/y"},
        {"prefix": "#"},
        {"interval": 0},
        {"port": 65536},
        {"expiry": 21},
        {"ca": "x"},
        {"password": "x"},
        {"host": ""},
    ],
)
def test_invalid(args):
    with pytest.raises(ValueError):
        Settings(**args)


def test_env(monkeypatch):
    monkeypatch.setenv("NAUKA_MQTT_TLS", "1")
    monkeypatch.delenv("NAUKA_MQTT_PORT", raising=False)
    monkeypatch.setenv("NAUKA_MQTT_USERNAME", "user")
    monkeypatch.setenv("NAUKA_MQTT_PASSWORD", "sensitive")
    cfg = Settings.load()
    assert cfg.tls and cfg.port == 8883 and "sensitive" not in repr(cfg)
