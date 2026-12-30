"""2JCIE-BU01 A279 §§4.3, 4.4.3, 5.1."""

from struct import Struct

VID, PID = 0x0590, 0x00D4
READ = bytes.fromhex("01 21 50")
DATA = Struct("<B3hi5hB3H9H3B")
FIELDS = (
    "temperature",
    "relative_humidity",
    "ambient_light",
    "barometric_pressure",
    "sound_noise",
    "etvoc",
    "eco2",
    "discomfort_index",
    "heat_stroke",
    "vibration_information",
    "si_value",
    "pga",
    "seismic_intensity",
)
SCALES = (100, 100, 1, 1000, 100, 1, 1, 100, 100, 1, 10, 10, 1000)
FLAGS = FIELDS[:9] + FIELDS[10:]


def crc(data: bytes) -> bytes:
    value = 0xFFFF
    for octet in data:
        value ^= octet
        for _ in range(8):
            value = (value >> 1) ^ (0xA001 if value & 1 else 0)
    return value.to_bytes(2, "little")


REQUEST = b"RB\x05\x00" + READ
REQUEST += crc(REQUEST)


def payload_length(header: bytes) -> int:
    size = int.from_bytes(header[2:], "little")
    if len(header) != 4 or header[:2] != b"RB" or size not in (6, DATA.size + 5):
        raise ValueError(f"invalid RB header: {header.hex()}")
    return size


def parse(frame: bytes) -> dict[str, int | float | None]:
    if payload_length(frame[:4]) != len(frame) - 4 or crc(frame[:-2]) != frame[-2:]:
        raise ValueError("invalid frame length or CRC")
    if frame[4:7] == b"\x81\x21\x50" and len(frame) == 10:
        raise ValueError(f"OMRON read error {frame[7]:#04x}")
    if frame[4:7] != READ or len(frame) != DATA.size + 9:
        raise ValueError("unexpected response to Latest data long")
    sequence, *values = DATA.unpack(frame[7:-2])
    result: dict[str, int | float | None] = {"sequence": sequence}
    for name, raw, scale in zip(FIELDS, values[:13], SCALES, strict=True):
        if name in ("etvoc", "eco2") and raw == -32767:
            result[name] = None
        else:
            result[name] = raw if scale == 1 else raw / scale
    for name, flag in zip(FLAGS, values[13:], strict=True):
        result[name + "_flag"] = flag
    return result
