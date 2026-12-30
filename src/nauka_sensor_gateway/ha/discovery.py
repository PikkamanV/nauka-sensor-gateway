from collections.abc import Iterator
from typing import Any

from .. import __version__
from ..config import Settings
from .entities import CO2MINI_ENTITIES, OMRON_ENTITIES, Entity

CATALOG = {
    "gateway": (
        "Nauka",
        "Sensor Gateway",
        (
            Entity("gateway", "timestamp", "Heartbeat", device_class="timestamp", diagnostic=True),
            Entity("gateway", "omron", "OMRON status", diagnostic=True),
            Entity("gateway", "co2mini", "CO2-mini status", diagnostic=True),
        ),
    ),
    "omron": ("OMRON", "2JCIE-BU01", OMRON_ENTITIES),
    "co2mini": ("CUSTOM", "CO2-mini", CO2MINI_ENTITIES),
}


def component(entity: Entity, identifier: str, expiry: int) -> dict[str, Any]:
    options: dict[str, Any] = {
        "platform": "sensor",
        "unique_id": identifier + "_" + entity.key,
        "name": entity.name,
        "expire_after": expiry,
        "value_template": "{{ value_json." + entity.key + " }}",
    }
    if entity.diagnostic:
        options["entity_category"] = "diagnostic"
    if entity.unit:
        options["unit_of_measurement"] = entity.unit
    if entity.device_class:
        options["device_class"] = entity.device_class
    if entity.state_class:
        options["state_class"] = entity.state_class
    return options


def discovery(cfg: Settings) -> Iterator[tuple[str, dict[str, Any]]]:
    hub = "nauka_v2_" + cfg.gateway
    for key, (maker, model, entities) in CATALOG.items():
        identifier = hub + "_" + key
        device: dict[str, Any] = {
            "identifiers": [identifier],
            "name": f"{maker} {model} {cfg.gateway}",
            "manufacturer": maker,
            "model": model,
        }
        availability = [{"topic": cfg.base + "/status"}]
        if key != "gateway":
            device["via_device"] = hub + "_gateway"
            availability.append({"topic": f"{cfg.base}/{key}/status"})
        yield (
            f"{cfg.prefix}/device/{identifier}/config",
            {
                "device": device,
                "origin": {"name": "Nauka Sensor Gateway", "sw_version": __version__},
                "availability": availability,
                "availability_mode": "all",
                "state_topic": f"{cfg.base}/{key}/state",
                "components": {e.key: component(e, identifier, cfg.expiry) for e in entities},
            },
        )
