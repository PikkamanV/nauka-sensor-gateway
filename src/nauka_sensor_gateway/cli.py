import argparse
import json
import logging
import signal
from contextlib import closing
from threading import Event

from dotenv import load_dotenv

from .config import Settings
from .drivers.linux import choose, detect
from .ha.discovery import discovery
from .service import READERS, run


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("detect", "read", "discovery", "run"))
    parser.add_argument("--sensor", choices=READERS)
    parser.add_argument("--env-file")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    if args.command == "detect":
        print(json.dumps(detect()))
        return
    try:
        if args.env_file:
            with open(args.env_file) as env:
                load_dotenv(stream=env, interpolate=False)
        stop = Event()
        cfg = Settings.load()
        if args.command == "discovery":
            print(json.dumps(dict(discovery(cfg)), indent=2, ensure_ascii=False))
        elif args.command == "read":
            if not args.sensor:
                parser.error("read requires --sensor")
            path = choose(args.sensor, getattr(cfg, args.sensor))
            with closing(READERS[args.sensor](path, cfg.interval, stop)) as stream:
                print(json.dumps(next(stream)))
        else:
            for sig in (signal.SIGTERM, signal.SIGINT):
                signal.signal(sig, lambda *_: stop.set())
            run(cfg, stop)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
