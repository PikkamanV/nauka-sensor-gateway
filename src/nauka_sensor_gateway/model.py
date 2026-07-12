from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class OmronMeasurement:
    temperature: float
    relative_humidity: float
    ambient_light: int
    barometric_pressure: float
    sound_noise: float
    etvoc: int
    eco2: int
    discomfort_index: float
    heat_stroke: float
    vibration_information: int
    si_value: float
    pga: float
    seismic_intensity: float
    temperature_flag: int
    relative_humidity_flag: int
    ambient_light_flag: int
    barometric_pressure_flag: int
    sound_noise_flag: int
    etvoc_flag: int
    eco2_flag: int
    discomfort_index_flag: int
    heat_stroke_flag: int
    si_value_flag: int
    pga_flag: int
    seismic_intensity_flag: int
    timestamp: str

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class Co2MiniMeasurement:
    co2: int
    temperature: float
    timestamp: str

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)
