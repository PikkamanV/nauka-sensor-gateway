from nauka_sensor_gateway.config import Config


def test_config_from_environment(monkeypatch) -> None:
    monkeypatch.setenv("NAUKA_MQTT_HOST", "broker.example")
    monkeypatch.setenv("NAUKA_MQTT_PORT", "2883")
    monkeypatch.setenv("NAUKA_OMRON_PORT", "/dev/nauka-omron-2jciebu")
    config = Config.from_env()
    assert config.mqtt_host == "broker.example"
    assert config.mqtt_port == 2883
    assert config.omron_port == "/dev/nauka-omron-2jciebu"
    assert config.co2mini_path is None
