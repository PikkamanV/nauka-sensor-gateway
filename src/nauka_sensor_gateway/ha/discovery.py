from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from ..config import Config
from .entities import CO2MINI_ENTITIES, OMRON_ENTITIES, Entity


def topic(config: Config, *parts: str) -> str:
    return "/".join((config.mqtt_base_topic, *parts))


def _device(config: Config, sensor: str) -> dict[str, Any]:
    if sensor == "gateway":
        return {
            "identifiers": [f"nauka_sensor_gateway_{config.gateway_id}"],
            "name": "Nauka Sensor Gateway",
            "manufacturer": "PikkamanV",
            "model": "USB Sensor Gateway",
        }
    names = {"omron": "OMRON 2JCIE-BU", "co2mini": "CUSTOM CO2-mini"}
    return {
        "identifiers": [f"nauka_sensor_gateway_{config.gateway_id}_{sensor}"],
        "name": names[sensor],
        "manufacturer": "OMRON" if sensor == "omron" else "CUSTOM",
        "via_device": f"nauka_sensor_gateway_{config.gateway_id}",
    }


def entity_discovery(config: Config, entity: Entity) -> tuple[str, dict[str, Any]]:
    unique_id = f"nauka_sensor_gateway_{config.gateway_id}_{entity.sensor}_{entity.key}"
    payload: dict[str, Any] = {
        "name": entity.name,
        "unique_id": unique_id,
        "object_id": unique_id,
        "state_topic": topic(config, entity.sensor, "state"),
        "value_template": f"{{{{ value_json.{entity.key} }}}}",
        "availability_topic": topic(config, entity.sensor, "status"),
        "payload_available": "online",
        "payload_not_available": "offline",
        "expire_after": config.expire_after_seconds,
        "device": _device(config, entity.sensor),
    }
    for key, value in (
        ("unit_of_measurement", entity.unit),
        ("device_class", entity.device_class),
        ("state_class", entity.state_class),
    ):
        if value:
            payload[key] = value
    if entity.diagnostic:
        payload["entity_category"] = "diagnostic"
    return f"{config.ha_discovery_prefix}/sensor/{unique_id}/config", payload


def _status_entity(
    config: Config, key: str, name: str, state_topic: str, value_template: str | None = None
) -> tuple[str, dict[str, Any]]:
    unique_id = f"nauka_sensor_gateway_{config.gateway_id}_{key}"
    payload: dict[str, Any] = {
        "name": name,
        "unique_id": unique_id,
        "object_id": unique_id,
        "state_topic": state_topic,
        "availability_topic": topic(config, "status"),
        "payload_available": "online",
        "payload_not_available": "offline",
        "entity_category": "diagnostic",
        "device": _device(config, "gateway"),
    }
    if value_template:
        payload["value_template"] = value_template
    return f"{config.ha_discovery_prefix}/sensor/{unique_id}/config", payload


def all_discovery(config: Config) -> list[tuple[str, dict[str, Any]]]:
    entities: Iterable[Entity] = (*OMRON_ENTITIES, *CO2MINI_ENTITIES)
    result = [entity_discovery(config, entity) for entity in entities]
    result.extend(
        [
            _status_entity(config, "status", "Gateway status", topic(config, "status")),
            _status_entity(
                config,
                "last_update",
                "Gateway last update",
                topic(config, "state"),
                "{{ value_json.timestamp }}",
            ),
            _status_entity(
                config, "omron_availability", "OMRON availability", topic(config, "omron", "status")
            ),
            _status_entity(
                config,
                "co2mini_availability",
                "CO2-mini availability",
                topic(config, "co2mini", "status"),
            ),
        ]
    )
    return result
