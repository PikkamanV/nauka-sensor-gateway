import fcntl
import select
from collections.abc import Generator
from pathlib import Path
from threading import Event
from time import monotonic

import serial

from ..model import Values
from . import co2mini as hid
from . import omron_2jciebu as rb

DEVICES = {
    "omron": ("tty/ttyUSB*", rb.VID, rb.PID),
    "co2mini": ("hidraw/hidraw*", hid.VID, hid.PID),
}


def matches_usb(parent: Path, vid: int, pid: int) -> bool:
    return (
        int((parent / "idVendor").read_text(), 16),
        int((parent / "idProduct").read_text(), 16),
    ) == (vid, pid)


def detect(root: Path = Path("/sys")) -> dict[str, dict[str, list[str]]]:
    result = {}
    for sensor, (_, vid, pid) in DEVICES.items():
        usb = []
        for vendor in sorted(root.glob("bus/usb/devices/*/idVendor")):
            try:
                if matches_usb(vendor.parent, vid, pid):
                    usb.append(vendor.parent.name)
            except OSError:
                continue
        result[sensor] = {"usb": usb, "paths": paths(sensor, root / "class")}
    return result


def paths(sensor: str, root: Path = Path("/sys/class")) -> list[str]:
    pattern, vid, pid = DEVICES[sensor]
    found = []
    for node in sorted(root.glob(pattern)):
        try:
            for parent in node.resolve(strict=True).parents:
                if (parent / "idVendor").exists():
                    if matches_usb(parent, vid, pid):
                        found.append("/dev/" + node.name)
                    break
        except OSError:
            continue  # unplugged during enumeration
    return found


def choose(sensor: str, explicit: str) -> str:
    matches = paths(sensor)
    if explicit:
        if str(Path(explicit).resolve()) not in matches:
            raise OSError(f"{explicit} does not match {sensor}")
        return explicit
    if len(matches) != 1:
        raise OSError(f"expected one {sensor}, found {matches}")
    return matches[0]


def omron(path: str, interval: int, stop: Event) -> Generator[Values, None, None]:
    with serial.Serial(path, 115200, timeout=1, write_timeout=1, exclusive=True) as port:
        while not stop.is_set():
            port.reset_input_buffer()
            deadline = monotonic() + 1
            port.timeout = 1
            port.write(rb.REQUEST)
            header = port.read(4)
            port.timeout = max(0.0, deadline - monotonic())
            yield rb.parse(header + port.read(rb.payload_length(header)))
            stop.wait(interval)


def co2mini(path: str, interval: int, stop: Event) -> Generator[Values, None, None]:
    # Consume continuously so a slow publish interval cannot accumulate stale HID reports.
    with open(path, "r+b", buffering=0) as device:
        fcntl.flock(device, fcntl.LOCK_EX | fcntl.LOCK_NB)
        fcntl.ioctl(device, hid.HIDIOCSFEATURE_9, b"\0" + hid.KEY)
        pair: Values = {}
        deadline = monotonic() + 15
        due = 0.0
        while not stop.is_set():
            if monotonic() >= deadline:
                raise TimeoutError("missing CO2 or temperature for 15 s")
            if not select.select([device], [], [], 0.5)[0]:
                continue
            raw = device.read(9)
            if not raw:
                raise OSError("HID disconnected")
            try:
                item = hid.decode_report(raw)
            except hid.Co2MiniProtocolError:
                continue
            if item:
                pair[item[0]] = item[1]
            if len(pair) == 2:
                now = monotonic()
                deadline = now + 15
                if now >= due:
                    yield pair
                    due = now + interval
                pair = {}
