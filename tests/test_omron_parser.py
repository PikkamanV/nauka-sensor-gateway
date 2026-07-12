from nauka_sensor_gateway.drivers.omron_2jciebu import (
    LATEST_DATA_COMMAND,
    OmronProtocolError,
    append_crc,
    crc16_modbus,
    parse_omron_response,
)


def _frame() -> bytes:
    data = bytearray(56)
    data[8:10] = (-123).to_bytes(2, "little", signed=True)
    data[10:12] = (4567).to_bytes(2, "little")
    data[12:14] = (321).to_bytes(2, "little")
    data[14:18] = (1013250).to_bytes(4, "little")
    data[18:20] = (3812).to_bytes(2, "little")
    data[20:22] = (120).to_bytes(2, "little")
    data[22:24] = (620).to_bytes(2, "little")
    data[24:26] = (6820).to_bytes(2, "little")
    data[26:28] = (-214).to_bytes(2, "little", signed=True)
    data[28] = 1
    data[29:31] = (12).to_bytes(2, "little")
    data[31:33] = (23).to_bytes(2, "little")
    data[33:35] = (345).to_bytes(2, "little")
    data[35:53] = bytes(range(1, 19))
    data[53:56] = bytes([7, 8, 9])
    return append_crc(bytes(data))


def test_crc_and_command() -> None:
    assert crc16_modbus(bytes.fromhex("52420500012150")) == 0x4BE2
    assert LATEST_DATA_COMMAND == bytes.fromhex("52420500012150e24b")


def test_parse_omron_response() -> None:
    result = parse_omron_response(_frame(), "2026-06-06T00:00:00Z")
    assert result.temperature == -1.23
    assert result.relative_humidity == 45.67
    assert result.barometric_pressure == 1013.25
    assert result.eco2 == 620
    assert result.heat_stroke == -2.14
    assert result.si_value_flag == 7


def test_parse_rejects_short_or_bad_crc() -> None:
    try:
        parse_omron_response(b"short")
        raise AssertionError("expected error")
    except OmronProtocolError:
        pass
    frame = bytearray(_frame())
    frame[8] ^= 1
    try:
        parse_omron_response(bytes(frame))
        raise AssertionError("expected error")
    except OmronProtocolError:
        pass
