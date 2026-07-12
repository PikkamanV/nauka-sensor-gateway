# Nauka Sensor Gateway

OMRON 2JCIE-BU と CUSTOM CO2-mini を Linux 上で読み取り、Home Assistant に MQTT
Discovery で登録する常駐ゲートウェイです。HTTP API は提供しません。

旧実装 [PikkamanV/nauka-sensor-api](https://github.com/PikkamanV/nauka-sensor-api) で取得していた
項目を維持しつつ、USB パス固定、片側センサー障害、再接続、Home Assistant 連携を再設計しています。

## 対応環境

- センサー: OMRON 2JCIE-BU USB 型、CUSTOM CO2-mini (`04d9:a052`)
- OS: Raspberry Pi OS、Debian、Ubuntu、その他 systemd 対応 Linux
- CPU: arm64、armv7l、x86_64
- Python 3.11 以上
- Home Assistant の MQTT integration と MQTT broker

Windows、macOS、Bluetooth、HTTP API、Home Assistant custom integration は対象外です。

## 設計

各センサーは独立した asyncio worker で動作します。blocking USB I/O は
`asyncio.to_thread()` に隔離し、切断・読み取り失敗時はデバイスを閉じて指数バックオフで再検出します。
片方が未接続でも他方の計測と publish は継続します。

parser、device I/O、MQTT、Discovery payload 生成は分離されています。OMRON parser は CRC を検証し、
CO2-mini parser は暗号化 report と平文 report を自動判定します。

参考 upstream:

- [omron-devhub/2jciebu-usb-raspberrypi](https://github.com/omron-devhub/2jciebu-usb-raspberrypi)
- [heinemml/CO2Meter](https://github.com/heinemml/CO2Meter)
- [vfilimonov/co2meter](https://github.com/vfilimonov/co2meter)

## MQTT

| 用途 | topic | retain |
|---|---|---|
| Gateway availability | `nauka/sensor_gateway/status` | true |
| OMRON availability | `nauka/sensor_gateway/omron/status` | true |
| CO2-mini availability | `nauka/sensor_gateway/co2mini/status` | true |
| OMRON state | `nauka/sensor_gateway/omron/state` | **false** |
| CO2-mini state | `nauka/sensor_gateway/co2mini/state` | **false** |
| Gateway state | `nauka/sensor_gateway/state` | false |
| Discovery | `homeassistant/sensor/.../config` | true |

Gateway は LWT を設定し、`homeassistant/status` の `online` を受けると Discovery config と直近
state を再送します。各 entity には availability と `expire_after` を設定します。

Home Assistant には次の device/entity が作成されます。

- **Nauka Sensor Gateway**: gateway status、gateway last update、OMRON availability、CO2-mini availability
- **OMRON 2JCIE-BU**: temperature、relative humidity、ambient light、barometric pressure、sound noise、
  eTVOC、eCO2、discomfort index、heat stroke、vibration information、SI value、PGA、seismic intensity、
  各 flag、last update
- **CUSTOM CO2-mini**: CO2、temperature、last update

## インストール

Debian 系では hidapi の build/runtime 用パッケージを先に導入します。

```console
sudo apt install python3.11-venv libusb-1.0-0-dev libudev-dev
python3 -m venv venv
venv/bin/pip install .
cp .env.example .env
venv/bin/nauka-sensor-gateway detect
venv/bin/nauka-sensor-gateway run --env-file .env
```

CLI:

```console
nauka-sensor-gateway run
nauka-sensor-gateway detect
nauka-sensor-gateway publish-discovery
```

`detect` は VID/PID から両センサーを一覧表示し、未検出でも exit code 0 です。
`publish-discovery` は実機を読まずに Discovery config を publish します。

## 設定

`.env.example` を参照してください。主な設定:

```dotenv
NAUKA_MQTT_HOST=homeassistant.local
NAUKA_MQTT_PORT=1883
NAUKA_MQTT_USERNAME=
NAUKA_MQTT_PASSWORD=
NAUKA_GATEWAY_ID=default
NAUKA_POLL_INTERVAL_SECONDS=10
NAUKA_EXPIRE_AFTER_SECONDS=60
NAUKA_OMRON_PORT=
NAUKA_CO2MINI_PATH=
```

`NAUKA_OMRON_PORT` / `NAUKA_CO2MINI_PATH` が空なら VID/PID で自動検出し、指定時はその path を優先します。
複数 gateway を使う場合は、stable な `NAUKA_GATEWAY_ID` と異なる MQTT client ID を設定してください。

## udev

専用 group を作り、同梱 rule を導入します。

```console
sudo groupadd --system nauka-sensors
sudo usermod -aG nauka-sensors <user>
sudo cp packaging/udev/99-nauka-sensors.rules /etc/udev/rules.d/
sudo udevadm control --reload-rules
sudo udevadm trigger
```

OMRON は `/dev/nauka-omron-2jciebu`、CO2-mini は `/dev/nauka-co2mini%n` symlink を作ります。
OMRON が serial port として生成されない場合は、一時的に次を実行して確認してください。

```console
echo 0590 00d4 | sudo tee /sys/bus/usb-serial/drivers/ftdi_sio/new_id
```

永続化が必要なら、利用 OS の module 設定に合わせて `ftdi_sio` の VID/PID 登録を行ってください。

## systemd

```console
sudo useradd --system --no-create-home --shell /usr/sbin/nologin nauka-sensor-gateway
sudo usermod -aG nauka-sensors nauka-sensor-gateway
sudo mkdir -p /opt/nauka-sensor-gateway
# このリポジトリを /opt/nauka-sensor-gateway に配置し venv/bin/pip install . を実行
sudo cp .env.example /etc/nauka-sensor-gateway.env
sudo cp packaging/systemd/nauka-omron-driver.service /etc/systemd/system/
sudo cp packaging/systemd/nauka-sensor-gateway.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable nauka-omron-driver
sudo systemctl enable --now nauka-sensor-gateway
journalctl -u nauka-sensor-gateway -f
```

`nauka-omron-driver.service` は起動時に OMRON の VID/PID を `ftdi_sio` へ登録します。

## トラブルシュート

- **OMRON が見えない**: `lsusb` で `0590:00d4`、`nauka-sensor-gateway detect`、`dmesg` を確認します。
  tty がなければ `ftdi_sio/new_id` と udev rule を確認します。
- **CO2-mini が見えない**: `lsusb` で `04d9:a052`、`detect`、hidraw device を確認します。
- **permission denied**: 実行 user の `nauka-sensors` group 所属と udev rule 適用後の再ログインを確認します。
- **Home Assistant に entity が出ない**: broker 設定、MQTT integration、Discovery prefix、broker 上の
  `homeassistant/sensor/.../config` retained message を確認します。
- **Home Assistant 再起動後に unavailable**: `homeassistant/status` が `online` で publish される設定と
  gateway の購読ログを確認します。
- **片方だけ offline**: 正常な仕様です。対象 sensor の USB path、権限、worker の例外ログを確認します。
- **MQTT broker に接続できない**: host、port、認証、DNS、firewall を確認します。gateway は再接続を続けます。

## 開発

このリポジトリは `mise.toml` で Python 3.12 とプロジェクト venv を管理します。

実機なし unit test:

```console
mise trust
mise install
mise exec -- python -m pip install -e '.[dev]'
mise exec -- python -m compileall src
mise exec -- python -m pytest
mise exec -- ruff check .
mise exec -- ruff format --check .
```

実機あり smoke test:

```console
nauka-sensor-gateway detect
NAUKA_LOG_LEVEL=DEBUG nauka-sensor-gateway run --env-file .env
```

実機確認では、片方ずつの起動、両方接続、抜き差し後の復帰、broker/Home Assistant 再起動、
state topic が retained されていないことを確認してください。
