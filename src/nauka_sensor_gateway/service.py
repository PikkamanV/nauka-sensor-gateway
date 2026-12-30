import logging
from collections.abc import Callable
from contextlib import closing
from threading import Event, Lock, Thread
from time import monotonic

from .config import Settings
from .drivers.linux import choose, co2mini, omron
from .ha.discovery import discovery
from .model import Sample, timestamp
from .mqtt import Broker

READERS = {"omron": omron, "co2mini": co2mini}


class Latest:
    """One slot per device, independent of network throughput."""

    def __init__(self) -> None:
        self.lock = Lock()
        self.slots: dict[str, Sample | None] = dict.fromkeys(READERS)

    def put(self, key: str, value: Sample | None) -> None:
        with self.lock:
            self.slots[key] = value

    def fresh(self, now: float, expiry: int) -> dict[str, Sample | None]:
        with self.lock:
            return {
                k: v if v and now - v.received < expiry else None for k, v in self.slots.items()
            }


def collect(key: str, cfg: Settings, latest: Latest, stop: Event) -> None:
    delay = 1
    while not stop.is_set():
        try:
            path = choose(key, getattr(cfg, key))
            with closing(READERS[key](path, cfg.interval, stop)) as stream:
                for values in stream:
                    latest.put(key, Sample(values))
                    delay = 1
        except (OSError, ValueError) as exc:
            latest.put(key, None)
            logging.warning("%s: %s (retry in %ds)", key, exc, delay)
            stop.wait(delay)
            delay = min(delay * 2, 60)


class Publisher:
    def __init__(self, cfg: Settings, send: Callable[[str, object, bool], None]):
        self.cfg = cfg
        self.send = send
        self.sent: dict[str, Sample | None] = {}
        self.heartbeat = 0.0

    def sync(self, latest: Latest, restore: bool) -> None:
        cfg = self.cfg
        if restore:
            for topic, body in discovery(cfg):
                self.send(topic, body, True)
        now = monotonic()
        current = latest.fresh(now, cfg.expiry)
        changed = restore
        status = {}
        for key, sample in current.items():
            base = f"{cfg.base}/{key}"
            status[key] = "online" if sample else "offline"
            if restore or bool(sample) != bool(self.sent.get(key)):
                self.send(base + "/status", status[key], True)
                changed = True
            if sample and (restore or self.sent.get(key) is not sample):
                self.send(base + "/state", {**sample.values, "timestamp": sample.timestamp}, False)
        if changed or now >= self.heartbeat:
            self.send(cfg.base + "/gateway/state", {**status, "timestamp": timestamp()}, False)
            self.heartbeat = now + cfg.interval
        if restore:
            self.send(cfg.base + "/status", "online", True)
        self.sent = current


def run(cfg: Settings, stop: Event) -> None:
    latest = Latest()
    workers = [
        Thread(target=collect, args=(key, cfg, latest, stop), name=key, daemon=True)
        for key in READERS
    ]
    broker = Broker(cfg)
    publisher = Publisher(cfg, broker.send)
    for worker in workers:
        worker.start()
    try:
        broker.start()
        while not stop.wait(0.25):
            if any(not worker.is_alive() for worker in workers):
                raise RuntimeError("USB worker stopped unexpectedly")
            if broker.client.is_connected():
                restore = broker.restore.is_set()
                if restore:
                    broker.restore.clear()
                try:
                    publisher.sync(latest, restore)
                except (OSError, RuntimeError, ValueError) as exc:
                    logging.warning("publish failed: %s", exc)
                    broker.restore.set()
                    stop.wait(1)
    finally:
        stop.set()
        broker.close()
        for worker in workers:
            worker.join(3)
