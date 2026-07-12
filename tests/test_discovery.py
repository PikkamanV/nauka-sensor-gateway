from nauka_sensor_gateway.config import Config
from nauka_sensor_gateway.ha.discovery import all_discovery, entity_discovery
from nauka_sensor_gateway.ha.entities import OMRON_ENTITIES


def test_discovery_payload_has_stable_identity_and_availability() -> None:
    config = Config(gateway_id="living_room", expire_after_seconds=45)
    mqtt_topic, payload = entity_discovery(config, OMRON_ENTITIES[0])
    assert (
        mqtt_topic
        == "homeassistant/sensor/nauka_sensor_gateway_living_room_omron_temperature/config"
    )
    assert payload["unique_id"] == "nauka_sensor_gateway_living_room_omron_temperature"
    assert payload["availability_topic"] == "nauka/sensor_gateway/omron/status"
    assert payload["expire_after"] == 45
    assert payload["device_class"] == "temperature"


def test_all_discovery_contains_gateway_diagnostics() -> None:
    configs = dict(all_discovery(Config()))
    assert "homeassistant/sensor/nauka_sensor_gateway_default_status/config" in configs
    assert "homeassistant/sensor/nauka_sensor_gateway_default_co2mini_co2/config" in configs
