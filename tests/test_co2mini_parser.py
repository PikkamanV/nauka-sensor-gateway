from nauka_sensor_gateway.drivers.co2mini import (
    KEY,
    MAGIC_WORD,
    SHUFFLE,
    decode_report,
    decrypt_report,
)


def _plain(operation: int, value: int) -> bytes:
    first = bytes([operation, value >> 8, value & 0xFF])
    return first + bytes([sum(first) & 0xFF, 0x0D, 0, 0, 0])


def _encrypt(plain: bytes) -> bytes:
    magic = bytes(((value >> 4) | (value << 4)) & 0xFF for value in MAGIC_WORD)
    phase3 = bytes((plain[index] + magic[index]) & 0xFF for index in range(8))
    number = int.from_bytes(phase3, "big")
    phase2 = ((number << 3) | (number >> 61)) & 0xFFFFFFFFFFFFFFFF
    phase1 = bytes(value ^ KEY[index] for index, value in enumerate(phase2.to_bytes(8, "big")))
    report = bytearray(8)
    for index, source in enumerate(SHUFFLE):
        report[index] = phase1[source]
    return bytes(report)


def test_plain_and_encrypted_reports() -> None:
    co2 = _plain(0x50, 650)
    encrypted = _encrypt(co2)
    assert decrypt_report(encrypted) == co2
    assert decode_report(co2) == ("co2", 650)
    assert decode_report(encrypted) == ("co2", 650)


def test_temperature_report() -> None:
    raw_value = 4755
    kind, value = decode_report(_plain(0x42, raw_value))  # type: ignore[misc]
    assert kind == "temperature"
    assert value == round(raw_value / 16 - 273.15, 2)


def test_invalid_and_unrelated_reports():
    import pytest

    from nauka_sensor_gateway.drivers.co2mini import Co2MiniProtocolError

    assert decode_report(_plain(0x41, 42)) is None
    for report in [b"", b"\0" * 8, bytes.fromhex("50028a000d000000")]:
        with pytest.raises(Co2MiniProtocolError):
            decode_report(report)
