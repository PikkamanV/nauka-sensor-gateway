from __future__ import annotations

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
        data = report if valid(report) else decrypt_report(report)
    if not valid(data):
        raise Co2MiniProtocolError("CO2-mini checksum or terminator mismatch")
    value = (data[1] << 8) | data[2]
    if data[0] == 0x50:
        return ("co2", value)
    if data[0] == 0x42:
        return ("temperature", round(value / 16.0 - 273.15, 2))
    return None


def valid(data: bytes) -> bool:
    return data[4] == 0x0D and sum(data[:3]) % 256 == data[3]
