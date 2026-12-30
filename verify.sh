#!/usr/bin/env bash
# Read-only checks for the local systemd user service and bundled broker.
set -euo pipefail
cd -- "$(dirname -- "$0")"
fail() { echo "$*" >&2; exit 1; }
[[ $(loginctl show-user "$(id -un)" -p Linger --value) == yes ]] || fail "Linger is disabled."
for service in docker nauka-omron-driver; do
    systemctl is-enabled --quiet "$service" && systemctl is-active --quiet "$service" ||
        fail "$service is disabled or inactive."
done
systemctl --user is-enabled --quiet nauka-sensor-gateway &&
    systemctl --user is-active --quiet nauka-sensor-gateway ||
    fail "Check journalctl --user -u nauka-sensor-gateway -b"
docker compose ps --status running --services | grep -qx mosquitto ||
    fail "Check docker compose logs mosquitto"
.venv/bin/python -m nauka_sensor_gateway detect
exec .venv/bin/python packaging/verify_mqtt.py "$@"
