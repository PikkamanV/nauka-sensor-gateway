import os
import pty
import select
from contextlib import closing
from threading import Event, Thread

import pytest

from nauka_sensor_gateway.drivers import omron_2jciebu as rb
from nauka_sensor_gateway.drivers.linux import omron
from nauka_sensor_gateway.ha.entities import OMRON_ENTITIES


def frame():
    body = bytearray(56)
    body[:8] = bytes.fromhex("52 42 36 00 01 21 50 ff")
    body[8:10] = (-123).to_bytes(2, "little", signed=True)
    body[10:12] = (4567).to_bytes(2, "little")
    body[14:18] = (1013250).to_bytes(4, "little")
    body[20:24] = bytes.fromhex("01800180")
    body[26:28] = (-214).to_bytes(2, "little", signed=True)
    body[29:35] = bytes.fromhex("0c0017005901")
    body[35:56] = bytes(range(1, 22))
    return bytes(body) + rb.crc(body)


def test_layout():
    assert rb.REQUEST == bytes.fromhex("52420500012150e24b")
    row = rb.parse(frame())
    assert row.keys() == {e.key for e in OMRON_ENTITIES if e.key != "timestamp"} | {"sequence"}
    assert row["sequence"] == 255 and row["temperature"] == -1.23
    assert row["relative_humidity"] == 45.67 and row["barometric_pressure"] == 1013.25
    assert row["etvoc"] is row["eco2"] is None
    assert row["heat_stroke"] == -2.14
    assert (row["si_value"], row["pga"], row["seismic_intensity"]) == (1.2, 2.3, 0.345)
    assert row["temperature_flag"] == 513 and row["seismic_intensity_flag"] == 21


@pytest.mark.parametrize("index", [0, 2, 4, 5, 6])
def test_reject_other_frames_even_with_valid_crc(index):
    body = bytearray(frame()[:-2])
    body[index] ^= 1
    with pytest.raises(ValueError):
        rb.parse(body + rb.crc(body))


def test_errors():
    for bad in (b"", frame()[:-1], frame() + b"!", frame()[:-2] + b"xx"):
        with pytest.raises(ValueError):
            rb.parse(bad)
    body = bytes.fromhex("5242060081215003")
    with pytest.raises(ValueError, match="0x03"):
        rb.parse(body + rb.crc(body))


def test_serial_transaction():
    master, slave = pty.openpty()

    def respond():
        if select.select([master], [], [], 2)[0]:
            assert os.read(master, 9) == rb.REQUEST
            os.write(master, frame()[:3])
            os.write(master, frame()[3:])

    thread = Thread(target=respond)
    thread.start()
    try:
        with closing(omron(os.ttyname(slave), 10, Event())) as stream:
            assert next(stream) == rb.parse(frame())
    finally:
        thread.join()
        os.close(master)
        os.close(slave)
