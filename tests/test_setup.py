"""Installer smoke tests. No sudo, network, device, or host service access."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def host(tmp_path):
    repo = tmp_path / "new checkout"
    repo.mkdir()
    shutil.copy(ROOT / "setup.sh", repo)
    shutil.copytree(ROOT / "packaging", repo / "packaging")
    commands = tmp_path / "bin"
    commands.mkdir()
    stub = commands / "stub"
    stub.write_text("""#!/bin/sh
echo "$(basename "$0") $*" >> "$HOME/commands"
case "$(basename "$0")" in
    id) case "$1" in -un) echo tester ;; -nG) echo users ;; esac ;;
    systemctl) case "$1" in
        is-active) exit 3 ;;
        is-enabled) exit 1 ;;
    esac ;;
    systemd-run) echo "$GROUP_LIST" ;;
    getent) exit 1 ;;
    python3) if [ "$2" = venv ]; then
        mkdir -p .venv/bin
        ln -s "$0" .venv/bin/python
    fi ;;
    docker) exit 1 ;;
esac
""")
    stub.chmod(0o755)
    for name in (
        "id",
        "systemctl",
        "systemd-run",
        "getent",
        "python3",
        "docker",
        "sudo",
        "loginctl",
        "udevadm",
    ):
        (commands / name).symlink_to(stub)

    def run(groups="users"):
        return subprocess.run(
            ["./setup.sh"],
            cwd=repo,
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
            env={"HOME": str(tmp_path), "PATH": f"{commands}:/usr/bin:/bin", "GROUP_LIST": groups},
        )

    return repo, run


@pytest.mark.skipif(os.geteuid() == 0, reason="installer requires an unprivileged user")
def test_install_and_repeat(host):
    repo, run = host
    env = repo / ".env"
    env.write_text("NAUKA_MQTT_HOST=broker.example\n")
    before = env.read_bytes()
    first = run()
    assert first.returncode == 0, first.stderr
    assert "再起動" in first.stdout
    assert (repo.parent / ".local/share/nauka-sensor-gateway").resolve() == repo
    log = repo.parent / "commands"
    assert "systemctl --user enable nauka-sensor-gateway.service" in log.read_text()
    assert "--user restart" not in log.read_text()
    assert "docker" not in log.read_text()
    assert "python packaging/verify_mqtt.py --connect-only" in log.read_text()
    assert env.stat().st_mode & 0o777 == 0o600
    assert not (repo / ".env.homeassistant").exists()
    second = run("users nauka-sensors")
    assert second.returncode == 0, second.stderr
    assert "--user restart" in log.read_text()
    assert env.read_bytes() == before


@pytest.mark.skipif(os.geteuid() == 0, reason="installer requires an unprivileged user")
def test_missing_env(host):
    repo, run = host
    assert run().returncode != 0
    assert not (repo / ".env").exists()
    assert "sudo " not in (repo.parent / "commands").read_text()
