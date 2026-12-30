from nauka_sensor_gateway.config import Settings
from nauka_sensor_gateway.ha.discovery import discovery


def topics(gateway):
    cfg = Settings(gateway=gateway)
    return {cfg.base + "/status"} | {
        name
        for topic, body in discovery(cfg)
        for name in (topic, body["state_topic"], *body["device"]["identifiers"])
    }


def test_isolation():
    assert topics("a").isdisjoint(topics("b"))
