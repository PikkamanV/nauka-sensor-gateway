from __future__ import annotations

import time
from typing import Any

from ..model import OmronMeasurement
from ..util import utc_now

VID = 0x0590
PID = 0x00D4
LATEST_DATA_COMMAND_BODY = bytes([0x52, 0x42, 0x05, 0x00, 0x01, 0x21, 0x50])


class OmronProtocolError(ValueError):
    pass


def crc16_modbus(data: bytes) -> int:
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc


def append_crc(data: bytes) -> bytes:
    return data + crc16_modbus(data).to_bytes(2, "little")


LATEST_DATA_COMMAND = append_crc(LATEST_DATA_COMMAND_BODY)


def _u16(data: bytes, offset: int) -> int:
    return int.from_bytes(data[offset : offset + 2], "little")


def _s16(data: bytes, offset: int) -> int:
    return int.from_bytes(data[offset : offset + 2], "little", signed=True)


def parse_omron_response(data: bytes, timestamp: str | None = None) -> OmronMeasurement:
    if len(data) < 58:
        raise OmronProtocolError(
            f"OMRON response too short: expected at least 58 bytes, got {len(data)}"
        )
    expected = int.from_bytes(data[-2:], "little")
    actual = crc16_modbus(data[:-2])
    if expected != actual:
        raise OmronProtocolError(
            f"OMRON CRC mismatch: expected 0x{expected:04x}, calculated 0x{actual:04x}"
        )
    return OmronMeasurement(
        temperature=_s16(data, 8) / 100,
        relative_humidity=_u16(data, 10) / 100,
        ambient_light=_u16(data, 12),
        barometric_pressure=int.from_bytes(data[14:18], "little") / 1000,
        sound_noise=_u16(data, 18) / 100,
        etvoc=_u16(data, 20),
        eco2=_u16(data, 22),
        discomfort_index=_u16(data, 24) / 100,
        heat_stroke=_s16(data, 26) / 100,
        vibration_information=data[28],
        si_value=_u16(data, 29) / 10,
        pga=_u16(data, 31) / 10,
        seismic_intensity=_u16(data, 33) / 1000,
        temperature_flag=_u16(data, 35),
        relative_humidity_flag=_u16(data, 37),
        ambient_light_flag=_u16(data, 39),
        barometric_pressure_flag=_u16(data, 41),
        sound_noise_flag=_u16(data, 43),
        etvoc_flag=_u16(data, 45),
        eco2_flag=_u16(data, 47),
        discomfort_index_flag=_u16(data, 49),
        heat_stroke_flag=_u16(data, 51),
        si_value_flag=data[53],
        pga_flag=data[54],
        seismic_intensity_flag=data[55],
        timestamp=timestamp or utc_now(),
    )


def detect_omron_ports() -> list[dict[str, Any]]:
    from serial.tools import list_ports

    return [
        {"path": port.device, "description": port.description, "serial_number": port.serial_number}
        for port in list_ports.comports()
        if port.vid == VID and port.pid == PID
    ]


class OmronDriver:
    def __init__(self, port: str | None = None, response_timeout: float = 1.0) -> None:
        self.explicit_port = port
        self.response_timeout = response_timeout
        self._serial: Any = None

    def open(self) -> None:
        import serial

        devices = detect_omron_ports() if not self.explicit_port else []
        port = self.explicit_port or (devices[0]["path"] if devices else None)
        if not port:
            raise FileNotFoundError("OMRON 2JCIE-BU not found")
        self._serial = serial.Serial(
            port,
            baudrate=115200,
            bytesize=serial.EIGHTBITS,
            parity=serial.PARITY_NONE,
            timeout=0.1,
        )

    def read(self) -> OmronMeasurement:
        if self._serial is None:
            raise RuntimeError("OMRON device is not open")
        self._serial.reset_input_buffer()
        self._serial.write(LATEST_DATA_COMMAND)
        deadline = time.monotonic() + self.response_timeout
        response = bytearray()
        while time.monotonic() < deadline:
            waiting = self._serial.in_waiting
            if waiting:
                response.extend(self._serial.read(waiting))
                if len(response) >= 58:
                    break
            time.sleep(0.02)
        return parse_omron_response(bytes(response))

    def close(self) -> None:
        if self._serial is not None:
            self._serial.close()
            self._serial = None
