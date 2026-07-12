from nauka_sensor_gateway.config import Config
from nauka_sensor_gateway.ha.discovery import topic


def test_topic_generation() -> None:
    config = Config(mqtt_base_topic="custom/base")
    assert topic(config, "omron", "state") == "custom/base/omron/state"
    assert topic(config, "status") == "custom/base/status"
