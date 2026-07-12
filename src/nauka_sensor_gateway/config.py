from __future__ import annotations

import os
from dataclasses import dataclass


def _int(name: str, default: int) -> int:
    return int(os.getenv(name, str(default)))


def _float(name: str, default: float) -> float:
    return float(os.getenv(name, str(default)))


@dataclass(frozen=True, slots=True)
class Config:
    mqtt_host: str = "homeassistant.local"
    mqtt_port: int = 1883
    mqtt_username: str | None = None
    mqtt_password: str | None = None
    mqtt_client_id: str = "nauka-sensor-gateway"
    mqtt_base_topic: str = "nauka/sensor_gateway"
    ha_discovery_prefix: str = "homeassistant"
    gateway_id: str = "default"
    poll_interval_seconds: float = 10.0
    expire_after_seconds: int = 60
    omron_port: str | None = None
    co2mini_path: str | None = None
    log_level: str = "INFO"

    @classmethod
    def from_env(cls, dotenv_path: str | None = None) -> Config:
        try:
            from dotenv import load_dotenv

            load_dotenv(dotenv_path=dotenv_path)
        except ImportError:
            pass
        return cls(
            mqtt_host=os.getenv("NAUKA_MQTT_HOST", "homeassistant.local"),
            mqtt_port=_int("NAUKA_MQTT_PORT", 1883),
            mqtt_username=os.getenv("NAUKA_MQTT_USERNAME") or None,
            mqtt_password=os.getenv("NAUKA_MQTT_PASSWORD") or None,
            mqtt_client_id=os.getenv("NAUKA_MQTT_CLIENT_ID", "nauka-sensor-gateway"),
            mqtt_base_topic=os.getenv("NAUKA_MQTT_BASE_TOPIC", "nauka/sensor_gateway").rstrip("/"),
            ha_discovery_prefix=os.getenv("NAUKA_HA_DISCOVERY_PREFIX", "homeassistant").rstrip("/"),
            gateway_id=os.getenv("NAUKA_GATEWAY_ID", "default"),
            poll_interval_seconds=_float("NAUKA_POLL_INTERVAL_SECONDS", 10),
            expire_after_seconds=_int("NAUKA_EXPIRE_AFTER_SECONDS", 60),
            omron_port=os.getenv("NAUKA_OMRON_PORT") or None,
            co2mini_path=os.getenv("NAUKA_CO2MINI_PATH") or None,
            log_level=os.getenv("NAUKA_LOG_LEVEL", "INFO").upper(),
        )
