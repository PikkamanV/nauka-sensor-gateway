from nauka_sensor_gateway.config import Settings
from nauka_sensor_gateway.ha.discovery import discovery


def test_device_discovery():
    cfg = Settings()
    gateway, omron, hid = [body for _, body in discovery(cfg)]
    assert len(omron["components"]) == 26
    ids = []
    for body in [gateway, omron, hid]:
        assert body["origin"]["name"]
        assert body["availability"][0] == {"topic": cfg.base + "/status"}
        for item in body["components"].values():
            ids.append(item["unique_id"])
            assert item["platform"] == "sensor" and item["expire_after"] == cfg.expiry
    assert len(ids) == len(set(ids)) == 32
    for sensor in [omron, hid]:
        assert sensor["device"]["via_device"] == gateway["device"]["identifiers"][0]
        assert len(sensor["availability"]) == 2 and sensor["availability_mode"] == "all"
    assert "device_class" not in omron["components"]["eco2"]
    assert hid["components"]["co2"]["device_class"] == "carbon_dioxide"
