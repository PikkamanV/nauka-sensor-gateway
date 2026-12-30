import os
import re
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Settings:
    host: str = "localhost"
    port: int = 1883
    gateway: str = "default"
    prefix: str = "homeassistant"
    interval: int = 10
    expiry: int = 60
    user: str = ""
    password: str = field(default="", repr=False)
    tls: bool = False
    ca: str = ""
    omron: str = ""
    co2mini: str = ""

    def __post_init__(self) -> None:
        if not self.host.strip() or not 1 <= self.port <= 65535:
            raise ValueError("invalid MQTT host or port")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,48}", self.gateway):
            raise ValueError("invalid gateway ID")
        if not re.fullmatch(r"[A-Za-z0-9_-]+", self.prefix):
            raise ValueError("invalid HA discovery prefix")
        if self.interval < 1 or self.expiry < 2 * self.interval + 2:
            raise ValueError("require interval >= 1 and expiry >= 2 * interval + 2")
        if self.password and not self.user:
            raise ValueError("MQTT password requires username")
        if self.ca and not self.tls:
            raise ValueError("CA requires TLS")

    @property
    def base(self) -> str:
        return f"nauka/v2/{self.gateway}"

    @classmethod
    def load(cls) -> "Settings":
        def get(key: str, default: str = "") -> str:
            return os.getenv("NAUKA_" + key, default)

        tls = get("MQTT_TLS", "0")
        if tls not in ("0", "1"):
            raise ValueError("MQTT_TLS must be 0 or 1")
        return cls(
            host=get("MQTT_HOST", "localhost"),
            port=int(get("MQTT_PORT", "8883" if tls == "1" else "1883")),
            gateway=get("GATEWAY_ID", "default"),
            prefix=get("HA_DISCOVERY_PREFIX", "homeassistant"),
            interval=int(get("POLL_INTERVAL_SECONDS", "10")),
            expiry=int(get("EXPIRE_AFTER_SECONDS", "60")),
            user=get("MQTT_USERNAME"),
            password=get("MQTT_PASSWORD"),
            tls=tls == "1",
            ca=get("MQTT_CA"),
            omron=get("OMRON_PORT"),
            co2mini=get("CO2MINI_PATH"),
        )
