from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Entity:
    sensor: str
    key: str
    name: str
    unit: str | None = None
    device_class: str | None = None
    state_class: str | None = None
    diagnostic: bool = False


OMRON_ENTITIES = (
    Entity("omron", "temperature", "Temperature", "°C", "temperature", "measurement"),
    Entity("omron", "relative_humidity", "Relative humidity", "%", "humidity", "measurement"),
    Entity("omron", "ambient_light", "Ambient light", "lx", "illuminance", "measurement"),
    Entity(
        "omron",
        "barometric_pressure",
        "Barometric pressure",
        "hPa",
        "atmospheric_pressure",
        "measurement",
    ),
    Entity("omron", "sound_noise", "Sound noise", "dB", None, "measurement"),
    Entity("omron", "etvoc", "eTVOC", "ppb", None, "measurement"),
    Entity("omron", "eco2", "Equivalent CO₂", "ppm", None, "measurement"),
    Entity("omron", "discomfort_index", "Discomfort index", None, None, "measurement"),
    Entity("omron", "heat_stroke", "Heat stroke", "°C", "temperature", "measurement"),
    Entity("omron", "vibration_information", "Vibration information"),
    Entity("omron", "si_value", "SI value", "kine", None, "measurement"),
    Entity("omron", "pga", "PGA", "gal", None, "measurement"),
    Entity("omron", "seismic_intensity", "Seismic intensity", None, None, "measurement"),
    *(
        Entity("omron", key, name, diagnostic=True)
        for key, name in (
            ("temperature_flag", "Temperature flag"),
            ("relative_humidity_flag", "Relative humidity flag"),
            ("ambient_light_flag", "Ambient light flag"),
            ("barometric_pressure_flag", "Barometric pressure flag"),
            ("sound_noise_flag", "Sound noise flag"),
            ("etvoc_flag", "eTVOC flag"),
            ("eco2_flag", "eCO2 flag"),
            ("discomfort_index_flag", "Discomfort index flag"),
            ("heat_stroke_flag", "Heat stroke flag"),
            ("si_value_flag", "SI value flag"),
            ("pga_flag", "PGA flag"),
            ("seismic_intensity_flag", "Seismic intensity flag"),
        )
    ),
    Entity("omron", "timestamp", "Last update", device_class="timestamp", diagnostic=True),
)

CO2MINI_ENTITIES = (
    Entity("co2mini", "co2", "CO2", "ppm", "carbon_dioxide", "measurement"),
    Entity("co2mini", "temperature", "Temperature", "°C", "temperature", "measurement"),
    Entity("co2mini", "timestamp", "Last update", device_class="timestamp", diagnostic=True),
)
