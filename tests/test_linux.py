import pytest

from nauka_sensor_gateway.drivers import linux


def test_usb_without_driver(tmp_path):
    usb = tmp_path / "bus/usb/devices/3-6"
    usb.mkdir(parents=True)
    (usb / "idVendor").write_text("0590\n")
    (usb / "idProduct").write_text("00d4\n")
    assert linux.detect(tmp_path)["omron"] == {"usb": ["3-6"], "paths": []}
    tty = usb / "interface/ttyUSB1"
    tty.mkdir(parents=True)
    group = tmp_path / "class/tty"
    group.mkdir(parents=True)
    (group / tty.name).symlink_to(tty)
    assert linux.detect(tmp_path)["omron"]["paths"] == ["/dev/ttyUSB1"]


def test_ambiguous(monkeypatch):
    monkeypatch.setattr(linux, "paths", lambda _: ["/dev/a", "/dev/b"])
    with pytest.raises(OSError):
        linux.choose("omron", "")
    with pytest.raises(OSError):
        linux.choose("omron", "/dev/c")
    assert linux.choose("omron", "/dev/b") == "/dev/b"
