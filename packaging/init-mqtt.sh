#!/bin/sh
# Run from the repository root. Never replace existing local credentials.
set -eu
umask 077
set -C

fail() { echo "$*" >&2; exit 1; }
for file in .env .env.homeassistant; do
    if [ -L "$file" ] || { [ -e "$file" ] && [ ! -f "$file" ]; }; then
        fail "Expected a regular file: $file"
    fi
done

if [ -e .env ] || [ -e .env.homeassistant ]; then
    [ "${1:-}" = --reuse ] || fail "Credentials already exist. Use --reuse to keep them."
    [ -f .env ] && [ -f .env.homeassistant ] || fail "Restore the missing credentials file first."
    grep -qx 'NAUKA_MQTT_HOST=127.0.0.1' .env &&
        grep -qx 'NAUKA_MQTT_USERNAME=nauka' .env &&
        grep -qx 'MQTT_USERNAME=homeassistant' .env.homeassistant ||
        fail "Expected credentials for the bundled broker."
    gateway=$(sed -n 's/^NAUKA_MQTT_PASSWORD=//p' .env)
    ha=$(sed -n 's/^MQTT_PASSWORD=//p' .env.homeassistant)
    for secret in "$gateway" "$ha"; do
        case "$secret" in *[!a-f0-9]*) fail "Expected generated credentials." ;; esac
        [ "${#secret}" = 64 ] || fail "Expected generated credentials."
    done
    chmod 600 .env .env.homeassistant
else
    # Do not create mismatched local credentials for an existing Docker volume.
    docker compose run --rm -T --no-deps --entrypoint sh mosquitto -ec '
        if [ -e /mosquitto/data/passwd ]; then
            echo "Existing broker found. Restore .env and .env.homeassistant." >&2
            exit 1
        fi'
    gateway=$(openssl rand -hex 32)
    ha=$(openssl rand -hex 32)
    printf 'NAUKA_MQTT_HOST=127.0.0.1\nNAUKA_MQTT_USERNAME=nauka\nNAUKA_MQTT_PASSWORD=%s\n' "$gateway" > .env
    printf 'MQTT_USERNAME=homeassistant\nMQTT_PASSWORD=%s\n' "$ha" > .env.homeassistant
fi

# Only hashed data leaves the container's tmpfs. Publish it atomically.
printf 'nauka:%s\nhomeassistant:%s\n' "$gateway" "$ha" |
    docker compose run --rm -T --no-deps --entrypoint sh mosquitto -ec '
        umask 077
        cat > /tmp/users
        cd /mosquitto/data
        if [ -e passwd ]; then
            test -s passwd && exit 0
            echo "Empty broker password file" >&2
            exit 1
        fi
        mosquitto_passwd -U /tmp/users
        tmp=$(mktemp .passwd.XXXXXX)
        cat /tmp/users > "$tmp"
        ln "$tmp" passwd
        unlink "$tmp"
    '
