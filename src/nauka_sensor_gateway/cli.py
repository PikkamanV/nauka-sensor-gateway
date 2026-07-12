from __future__ import annotations

import argparse
import asyncio
import json
import logging
import signal
from typing import Any

from .config import Config
from .drivers.co2mini import detect_co2mini_devices
from .drivers.omron_2jciebu import detect_omron_ports
from .mqtt import MqttClient
from .service import GatewayService


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="nauka-sensor-gateway")
    subcommands = parser.add_subparsers(dest="command", required=True)
    for name, help_text in (
        ("run", "Run the gateway service"),
        ("detect", "List connected supported sensors"),
        ("publish-discovery", "Publish Home Assistant discovery config"),
    ):
        command = subcommands.add_parser(name, help=help_text)
        command.add_argument("--env-file", help="Path to a dotenv file")
    return parser


def _detect() -> int:
    result: dict[str, Any] = {}
    try:
        result["omron"] = detect_omron_ports()
    except Exception as exc:
        result["omron_error"] = str(exc)
        result["omron"] = []
    try:
        devices = detect_co2mini_devices()
        result["co2mini"] = [
            {key: value for key, value in item.items() if key != "raw_path"} for item in devices
        ]
    except Exception as exc:
        result["co2mini_error"] = str(exc)
        result["co2mini"] = []
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


async def _run(config: Config) -> None:
    service = GatewayService(config)
    loop = asyncio.get_running_loop()
    for signum in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(signum, lambda: asyncio.create_task(service.stop()))
    await service.run()


async def _publish_discovery(config: Config) -> None:
    mqtt = MqttClient(config)
    await mqtt.start()
    try:
        await mqtt.publish_discovery()
    finally:
        await mqtt.stop()


def main() -> None:
    args = _parser().parse_args()
    config = Config.from_env(args.env_file)
    logging.basicConfig(
        level=getattr(logging, config.log_level, logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    if args.command == "detect":
        raise SystemExit(_detect())
    if args.command == "run":
        asyncio.run(_run(config))
    elif args.command == "publish-discovery":
        asyncio.run(_publish_discovery(config))
