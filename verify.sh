#!/usr/bin/env bash
# Read-only checks for the local systemd user service and configured MQTT broker.
set -euo pipefail
cd -- "$(dirname -- "$0")"
fail() { echo "$*" >&2; exit 1; }
[[ $(loginctl show-user "$(id -un)" -p Linger --value) == yes ]] || fail "Linger is disabled."
systemctl is-enabled --quiet nauka-omron-driver && systemctl is-active --quiet nauka-omron-driver ||
    fail "nauka-omron-driver is disabled or inactive."
systemctl --user is-enabled --quiet nauka-sensor-gateway &&
    systemctl --user is-active --quiet nauka-sensor-gateway ||
    fail "Check journalctl --user -u nauka-sensor-gateway -b"
.venv/bin/python -m nauka_sensor_gateway detect
exec .venv/bin/python packaging/verify_mqtt.py "$@"
