from __future__ import annotations

import fcntl
import os
import select
from pathlib import Path
from typing import Any

from ..model import Co2MiniMeasurement
from ..util import utc_now

VID = 0x04D9
PID = 0xA052
KEY = bytes([0xC4, 0xC6, 0xC0, 0x92, 0x40, 0x23, 0xDC, 0x96])
MAGIC_WORD = b"Htemp99e"
SHUFFLE = (2, 4, 0, 7, 1, 6, 5, 3)
HIDIOCSFEATURE_9 = 0xC0094806


class Co2MiniProtocolError(ValueError):
    pass


def decrypt_report(report: bytes) -> bytes:
    if len(report) != 8:
        raise Co2MiniProtocolError(f"CO2-mini report must be 8 bytes, got {len(report)}")
    phase1 = bytearray(8)
    for index, target in enumerate(SHUFFLE):
        phase1[target] = report[index]
    phase2 = bytes(value ^ KEY[index] for index, value in enumerate(phase1))
    phase3 = bytes(
        ((phase2[index] >> 3) | (phase2[(index - 1) % 8] << 5)) & 0xFF for index in range(8)
    )
    rotated_magic = bytes(((value >> 4) | (value << 4)) & 0xFF for value in MAGIC_WORD)
    return bytes((0x100 + phase3[index] - rotated_magic[index]) & 0xFF for index in range(8))


def decode_report(report: bytes, decrypt: bool | None = None) -> tuple[str, int | float] | None:
    if len(report) != 8:
        raise Co2MiniProtocolError(f"CO2-mini report must be 8 bytes, got {len(report)}")
    if decrypt is True:
        data = decrypt_report(report)
    elif decrypt is False:
        data = report
    else:
        data = report if report[4] == 0x0D else decrypt_report(report)
    if data[4] != 0x0D or (sum(data[:3]) & 0xFF) != data[3]:
        raise Co2MiniProtocolError("CO2-mini checksum or terminator mismatch")
    value = (data[1] << 8) | data[2]
    if data[0] == 0x50:
        return ("co2", value)
    if data[0] == 0x42:
        return ("temperature", round(value / 16.0 - 273.15, 2))
    return None


def _detect_hidraw_devices() -> list[dict[str, Any]]:
    devices = []
    for sysfs_path in sorted(Path("/sys/class/hidraw").glob("hidraw*")):
        device_path = sysfs_path.resolve()
        for parent in (device_path, *device_path.parents):
            vendor_path = parent / "idVendor"
            product_path = parent / "idProduct"
            if not vendor_path.exists() or not product_path.exists():
                continue
            if int(vendor_path.read_text().strip(), 16) != VID:
                break
            if int(product_path.read_text().strip(), 16) != PID:
                break
            path = f"/dev/{sysfs_path.name}"
            devices.append(
                {
                    "path": path,
                    "raw_path": path,
                    "product_string": (parent / "product").read_text().strip()
                    if (parent / "product").exists()
                    else None,
                    "serial_number": (parent / "serial").read_text().strip()
                    if (parent / "serial").exists()
                    else None,
                    "backend": "hidraw",
                }
            )
            break
    return devices


def detect_co2mini_devices() -> list[dict[str, Any]]:
    devices = _detect_hidraw_devices()
    if devices:
        return devices
    known_paths = {item["path"] for item in devices}
    import hid

    for item in hid.enumerate(VID, PID):
        path = item["path"]
        display_path = path.decode(errors="replace") if isinstance(path, bytes) else path
        if display_path in known_paths:
            continue
        devices.append(
            {
                "path": display_path,
                "raw_path": path,
                "product_string": item.get("product_string"),
                "serial_number": item.get("serial_number"),
                "backend": "hidapi",
            }
        )
    return devices


class Co2MiniDriver:
    def __init__(self, path: str | None = None, max_reports: int = 50) -> None:
        self.explicit_path = path
        self.max_reports = max_reports
        self._device: Any = None
        self._fd: int | None = None

    def open(self) -> None:
        devices = detect_co2mini_devices() if not self.explicit_path else []
        path: str | bytes | None = self.explicit_path or (
            devices[0]["raw_path"] if devices else None
        )
        if path is None:
            raise FileNotFoundError("CUSTOM CO2-mini not found")
        display_path = path.decode(errors="replace") if isinstance(path, bytes) else path
        if display_path.startswith("/dev/"):
            self._fd = os.open(display_path, os.O_RDWR)
            fcntl.ioctl(self._fd, HIDIOCSFEATURE_9, bytes([0]) + KEY)
            return
        import hid

        if isinstance(path, str):
            path = path.encode()
        self._device = hid.device()
        self._device.open_path(path)
        self._device.send_feature_report(bytes([0]) + KEY)

    def _read_report(self) -> bytes:
        if self._fd is not None:
            readable, _, _ = select.select([self._fd], [], [], 1.0)
            return os.read(self._fd, 8) if readable else b""
        if self._device is not None:
            return bytes(self._device.read(8, 1000))
        raise RuntimeError("CO2-mini device is not open")

    def read(self) -> Co2MiniMeasurement:
        if self._device is None and self._fd is None:
            raise RuntimeError("CO2-mini device is not open")
        values: dict[str, int | float] = {}
        for _ in range(self.max_reports):
            raw = self._read_report()
            if not raw:
                continue
            decoded = decode_report(raw)
            if decoded is not None:
                values[decoded[0]] = decoded[1]
            if "co2" in values and "temperature" in values:
                return Co2MiniMeasurement(
                    co2=int(values["co2"]),
                    temperature=float(values["temperature"]),
                    timestamp=utc_now(),
                )
        raise TimeoutError("CO2-mini did not provide both CO2 and temperature")

    def close(self) -> None:
        if self._device is not None:
            self._device.close()
            self._device = None
        if self._fd is not None:
            os.close(self._fd)
            self._fd = None
