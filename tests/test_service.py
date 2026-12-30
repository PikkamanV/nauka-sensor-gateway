from threading import Event

from nauka_sensor_gateway import service
from nauka_sensor_gateway.config import Settings
from nauka_sensor_gateway.model import Sample
from nauka_sensor_gateway.service import Latest, Publisher, collect


def test_restore_expiry_and_coalescing(monkeypatch):
    now = 100
    monkeypatch.setattr(service, "monotonic", lambda: now)
    out = []
    latest = Latest()
    pub = Publisher(Settings(), lambda *args: out.append(args))
    for i in range(50):
        latest.put("omron", Sample({"eco2": 400 + i}, received=now, timestamp="old"))
    pub.sync(latest, True)
    root = "nauka/v2/default"
    assert (root + "/co2mini/status", "offline", True) in out
    assert (root + "/omron/status", "online", True) in out
    state = (root + "/omron/state", {"eco2": 449, "timestamp": "old"}, False)
    assert state in out and out[-1] == (root + "/status", "online", True)
    assert all(retained != topic.endswith("/state") for topic, _, retained in out)
    out.clear()
    pub.sync(latest, False)
    assert not out
    pub.sync(latest, True)
    assert state in out
    out.clear()
    now += 60
    pub.sync(latest, True)
    assert (root + "/omron/status", "offline", True) in out
    assert not any(topic.endswith("/omron/state") for topic, _, _ in out)


def test_disconnect_and_recovery(monkeypatch):
    latest = Latest()
    stop = Event()
    retries = []
    monkeypatch.setattr(stop, "wait", retries.append)
    monkeypatch.setattr(service, "choose", lambda *_: "test")
    other = Sample({"co2": 500})
    latest.put("co2mini", other)

    def reader(*args):
        if len(retries) < 2:
            raise OSError("unplugged")
        yield {"eco2": 512}
        stop.set()

    monkeypatch.setitem(service.READERS, "omron", reader)
    collect("omron", Settings(), latest, stop)
    assert retries == [1, 2]
    assert latest.slots["omron"].values == {"eco2": 512}
    assert latest.slots["co2mini"] is other
