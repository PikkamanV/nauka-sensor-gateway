#!/usr/bin/env bash
# Install as the login user. Only host administration commands use sudo.
set -euo pipefail
cd -- "$(dirname -- "$0")"
root=$(pwd -P)
name=nauka-sensor-gateway
unit=$name.service
link=$HOME/.local/share/$name
units=${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user
user=$(id -un)

fail() { echo "$*" >&2; exit 1; }
[[ $EUID != 0 ]] || fail "Run ./setup.sh as your login user, without sudo."
for tool in python3 openssl docker systemctl systemd-run loginctl udevadm sudo getent; do
    command -v "$tool" >/dev/null || fail "Missing command: $tool (see README.md)"
done
python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))' || fail "Python >= 3.11 required"
systemctl --user show-environment >/dev/null || fail "Run from a systemd login session."
if systemctl is-active --quiet "$unit" || systemctl is-enabled --quiet "$unit" 2>/dev/null; then
    fail "System gateway already configured. Avoid running a second gateway."
fi
if [[ -e $link || -L $link ]]; then
    [[ $link -ef $root ]] || fail "$link already points to a different checkout."
fi
if [[ -f $units/$unit ]] && ! cmp -s "packaging/systemd/user/$unit" "$units/$unit"; then
    fail "Review the existing custom unit at $units/$unit before replacing it."
fi
docker compose config -q
docker info >/dev/null || fail "Start Docker and grant this login user access first."
systemctl is-enabled --quiet docker.service || fail "Enable docker.service for startup at boot."

if [[ ! -x .venv/bin/python ]]; then
    python3 -m venv .venv
fi
.venv/bin/python -m pip install .
sh packaging/init-mqtt.sh --reuse
docker compose up -d mosquitto

sudo -v
getent group nauka-sensors >/dev/null || sudo groupadd --system nauka-sensors
if ! id -nG "$user" | tr ' ' '\n' | grep -qx nauka-sensors; then
    sudo usermod -aG nauka-sensors "$user"
fi
sudo install -D -m 0644 packaging/udev/99-nauka-sensors.rules /etc/udev/rules.d/99-nauka-sensors.rules
sudo udevadm control --reload-rules
sudo install -m 0644 packaging/systemd/nauka-omron-driver.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now nauka-omron-driver.service
# Refresh permissions only for supported devices already attached.
devices=$(.venv/bin/python -c '
from nauka_sensor_gateway.drivers.linux import detect
for device in detect().values():
    for path in device["paths"]:
        print(path)
')
for device in $devices; do
    sudo udevadm trigger --action=add --settle "$device"
done

sudo loginctl enable-linger "$user"
mkdir -p "$HOME/.local/share" "$units"
[[ -e $link ]] || ln -sT "$root" "$link"
install -m 0644 "packaging/systemd/user/$unit" "$units/$unit"
systemctl --user daemon-reload
systemctl --user enable "$unit"
# A running user manager keeps the supplementary groups it inherited at startup.
groups=$(systemd-run --user --quiet --pipe --wait --collect id -nG)
if [[ " $groups " != *" nauka-sensors "* ]]; then
    echo "USB グループの反映には再起動が必要です。再起動後に ./verify.sh を実行してください。"
    exit 0
fi
systemctl --user restart "$unit"
echo "起動しました。./verify.sh で配信を確認してください。"
