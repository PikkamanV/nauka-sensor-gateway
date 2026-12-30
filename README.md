# Nauka Sensor Gateway

Linux 上の OMRON 2JCIE-BU01 と CUSTOM CO2-mini を読み取り、Home Assistant に MQTT で配信します。
Python 3.11 以上、Linux の sysfs、ttyUSB、hidraw を使用します。片方だけでも起動できます。

## 新しいホストへの導入

ゲートウェイから Home Assistant 側の Mosquitto に直接接続します。ゲートウェイ側に
Docker、ブローカー、プロキシは不要です。ゲートウェイへの受信ポートも開放しません。

### 1. Home Assistant 側の準備

1. [Mosquitto broker アプリ](https://github.com/home-assistant/addons/blob/master/mosquitto/DOCS.md#how-to-use)
   を起動し、MQTT 統合をそのブローカーに接続します。Discovery を有効にします。
2. Home Assistant の「設定 → People → Users」で専用の一般ユーザー（例 `nauka`）を作成します。
   Users が見えない場合はプロフィールで詳細モードを有効にします。
   `homeassistant` と `addons` は予約名です。管理者権限は不要です。
3. ゲートウェイからブローカーの TCP 1883 番に到達できることを確認します。
   TLS 無効時はパスワードと計測値が平文で流れるため、信頼できる LAN 内で使用してください。

### 2. クローンとセットアップ

systemd、udev、ftdi_sio、Python 3.11 以上、Bash と sudo が必要です。
起動時にホームディレクトリが利用でき、`systemctl --user` が使える一般ユーザーで実行します。
Debian 12 以降や Ubuntu 24.04 以降での例です。

```sh
sudo apt update
sudo apt install git python3-venv kmod
git clone https://github.com/PikkamanV/nauka-sensor-gateway.git
cd nauka-sensor-gateway
install -m 600 .env.example .env  # 新規導入時のみ
```

`.env` をエディターで開き、次の項目を設定します。IP アドレスは Home Assistant ホストに合わせてください。
複数のゲートウェイを使う場合は、ホストごとに異なる `NAUKA_GATEWAY_ID` を設定します。

```dotenv
NAUKA_MQTT_HOST=192.168.100.107
NAUKA_MQTT_PORT=1883
NAUKA_MQTT_TLS=0
NAUKA_MQTT_USERNAME=nauka
NAUKA_MQTT_PASSWORD=専用ユーザーに設定したパスワード
```

```sh
./setup.sh
```

仮想環境とパッケージを導入し、ブローカーへの接続と認証を確認してから、
USB グループ、udev、OMRON ドライバー、ログイン前の自動起動を設定します。
必要な箇所で sudo 認証を求めます。チェックアウトはそのまま残してください。

初回に USB グループ反映の案内が出たら、作業を保存してホストを再起動してください。
その場合はゲートウェイを自動起動に登録し、初回起動を再起動後に行います。
スクリプト自体はホストを再起動しません。

### 3. 確認

```sh
cd nauka-sensor-gateway  # 再ログイン後、clone した親ディレクトリから移動
./verify.sh
```

1 台だけ使う場合は `./verify.sh --sensor omron` または `./verify.sh --sensor co2mini` を実行します。
自動起動、USB 検出状況、Discovery、online 状態を確認し、各対象から時刻の異なる新しい配信を
2 回受け取ると成功します。既定の待機上限は 45 秒です。起動直後に失敗した場合は
`journalctl --user -b -u nauka-sensor-gateway` と Home Assistant 側の Mosquitto ログを確認します。

更新時は同じディレクトリで `git pull --ff-only`、`./setup.sh`、`./verify.sh` の順に実行します。
セットアップは既存の `.env` の内容を保持します。認証だけを確認する場合は
`.venv/bin/python packaging/verify_mqtt.py --connect-only` を使います。
独自の ACL を使用する場合は、ゲートウェイの配信権限と起動通知の購読権限に加え、
検証のために当該ゲートウェイの state、status、Discovery 設定の購読を許可してください。

### 旧ローカルブローカーからの移行

既存の `.env` を編集して接続先と認証情報を変更します。以前の `.env.homeassistant` は使用しません。
既存の `NAUKA_GATEWAY_ID` は維持できます。新しい接続先で配信を確認してから、
以前のゲートウェイ専用 Mosquitto と LAN プロキシを停止します。
ゲートウェイ側に追加した UFW 受信ルールは `sudo ufw status numbered` で該当する番号を確認し、
`sudo ufw delete 番号` で削除できます。

## 手動導入と実機の単独確認

以下は個別に設定する場合の手順です。自動導入済みの場合は重ねて行う必要はありません。

```sh
python3 -m venv .venv
.venv/bin/python -m pip install .
.venv/bin/nauka-sensor-gateway detect
```

`detect` は sysfs で見つかった USB 接続先と対応するデバイス名を表示します。開く権限は
`read` で確認できます。次の例では OMRON は USB に接続済みで、シリアルポートが未作成です。

```json
{
  "omron": {"usb": ["3-6"], "paths": []},
  "co2mini": {"usb": ["3-5.3"], "paths": ["/dev/hidraw0"]}
}
```

同梱の udev ルールで専用グループに読み書きを許可します。グループ作成は初回のみです。

```sh
sudo groupadd --system nauka-sensors
sudo usermod -aG nauka-sensors "$USER"
sudo cp packaging/udev/99-nauka-sensors.rules /etc/udev/rules.d/
sudo udevadm control --reload-rules
```

再ログインし、対象のセンサーを挿し直します。OMRON の `0590:00d4` に ttyUSB が割り当てられない場合は
同梱のサービスで `ftdi_sio` に ID を登録できます。カーネルの ftdi_sio モジュールが必要です。

```sh
sudo cp packaging/systemd/nauka-omron-driver.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now nauka-omron-driver
.venv/bin/nauka-sensor-gateway detect
```

常駐プロセスを停止した状態で、機器ごとに 1 回読み取ります。MQTT への接続は発生しません。

```sh
.venv/bin/nauka-sensor-gateway read --sensor omron
.venv/bin/nauka-sensor-gateway read --sensor co2mini
```

## 起動と設定

単独で動かす場合も上記の `.env` を使用します。
`--env-file` よりプロセスの環境変数が優先されます。

```sh
.venv/bin/nauka-sensor-gateway discovery --env-file .env
.venv/bin/nauka-sensor-gateway run --env-file .env
```

`discovery` は配信する設定を JSON で表示します。`run` が接続、Discovery 配信、計測を担当します。

| 環境変数（先頭に NAUKA_ を付与） | 既定値と用途 |
|---|---|
| MQTT_HOST / MQTT_PORT | localhost / 1883。TLS 時はポート省略で 8883 |
| MQTT_TLS / MQTT_CA | 0。1 で TLS を有効化。CA ファイル省略時はシステムの信頼ストアを使用 |
| MQTT_USERNAME / MQTT_PASSWORD | 空。パスワードにはユーザー名が必要 |
| GATEWAY_ID | default。英数字、ハイフン、アンダースコアの 1〜48 文字。設置先ごとに固定 |
| HA_DISCOVERY_PREFIX | homeassistant |
| POLL_INTERVAL_SECONDS | 10。1 以上の整数。CO2-mini では配信の最短間隔 |
| EXPIRE_AFTER_SECONDS | 60。計測間隔の 2 倍 + 2 秒以上 |
| OMRON_PORT / CO2MINI_PATH | 空なら VID/PID 一致が 1 台のとき自動選択。複数台なら対象のパスを指定 |

指定したシンボリックリンクも接続のたびに VID/PID と照合します。同型機が複数ある場合は USB ポート別の
udev ルールなどで固定してください。`/dev/hidraw0` の番号は抜き差しで変わることがあります。

## MQTT と Home Assistant

Home Assistant の MQTT integration で Discovery を有効にします。クライアント ID は
`nauka-v2-<id>`、下表の `B` は `nauka/v2/<id>` です。

| トピック | 内容 | QoS / retain |
|---|---|---|
| B/status | online、終了時と Last Will は offline | 1 / 有 |
| B/{omron,co2mini}/status | 機器ごとの online または offline | 1 / 有 |
| B/{omron,co2mini}/state | 計測値と取得時刻 timestamp（UTC） | 0 / 無 |
| B/gateway/state | heartbeat 時刻と両センサーの状態 | 0 / 無 |
| &lt;prefix&gt;/device/nauka_v2_&lt;id&gt;_&lt;機器&gt;/config | gateway、omron、co2mini ごとに 1 件 | 1 / 有 |
| &lt;prefix&gt;/status | 購読。online で設定と有効な最新値を再配信 | 購読 QoS 1 |

- Gateway の稼働と各センサーの正常性を `availability_mode: all` で組み合わせます。
  子機の status だけを購読すると、ゲートウェイ停止中にも最後の値が残ります。
- OMRON は温湿度、照度、気圧、騒音、eTVOC、推定 CO₂、不快指数、熱中症指数、振動情報、
  SI、PGA、震度相当値、12 種のフラグと取得時刻を公開します。JSON には sequence も含めます。
  CO2-mini の CO₂ と温度のうち CO₂ だけを carbon_dioxide クラスに設定します。
- v0.1 からの移行ではトピック、unique_id、デバイス ID が変わります。旧プロセスを止め、
  新しいエンティティに自動化を切り替えてください。旧設定の MQTT_BASE_TOPIC と MQTT_CLIENT_ID は廃止しました。
  旧 Discovery は自動削除しません。移行後に対象を確認し、旧
  `<prefix>/sensor/nauka_sensor_gateway_<id>_…/config` の各トピックへ空の retained メッセージを送ると解除できます。

## 設計と根拠

- [OMRON A279 §§4.2–4.4、5.1](https://omronfs.omron.com/en_US/ecb/products/pdf/A279-E1-01.pdf)
  に従い 115200 bps、8N1 で 0x5021 を読みます。応答待ちは 1 秒。ヘッダー、長さ、コマンド、
  アドレス、CRC を検証し、eTVOC と eCO₂ の範囲外値 -32767 は JSON の null にします。
- CO2-mini（04d9:a052）は [Linux hidraw](https://docs.kernel.org/hid/hidraw.html) で
  feature report を送り、8 バイトのレポートを連続して消費します。機器固有の形式は
  [公開実装](https://github.com/vfilimonov/co2meter) と既存のデコーダーを参考にしています。
  平文と暗号化形式に対応し、チェックサム不一致は破棄。15 秒以内に両項目が揃わない場合は再接続します。
- 各 USB スレッドが機器を開いてから閉じるまでを担当し、失敗時は 1〜60 秒の指数バックオフで再検出します。
  共有するのは機器ごとの最新 1 件だけです。ブローカー停止中も計測を続け、復帰時は単調時計で期限を判定します。
  過去の全サンプルを保存する用途には対応しません。
- [Paho のネットワークループ](https://eclipse.dev/paho/files/paho.mqtt.python/html/client.html)
  と配信処理を分け、保持するメッセージの ACK を配信側で待ちます。
  [Device Discovery](https://www.home-assistant.io/integrations/mqtt/#device-discovery-payload)
  で機器情報をまとめ、[MQTT Sensor](https://www.home-assistant.io/integrations/sensor.mqtt/#expire_after)
  の expire_after と組み合わせて計測値の保持を避けます。

## systemd

次のどちらか一方で起動します。同じ機器と MQTT クライアント ID を使うプロセスは重複起動できません。

### ユーザーサービス

リポジトリ直下にインストール済みの `.venv` と設定済みの `.env` があり、
ユーザーが nauka-sensors グループに所属する場合に使えます。
ログイン前から起動するには `loginctl show-user "$USER" -p Linger` が
`Linger=yes` であることを確認し、必要なら `loginctl enable-linger "$USER"` を実行します。

```sh
mkdir -p ~/.config/systemd/user ~/.local/share
ln -sT "$PWD" ~/.local/share/nauka-sensor-gateway
install -m 0644 packaging/systemd/user/nauka-sensor-gateway.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now nauka-sensor-gateway.service
```

起動時に USB やブローカーが準備中でも自動で再接続します。リポジトリを移動した場合は
上記リンクを更新し、仮想環境を作り直してください。設定やコードの変更後はサービスを再起動します。

```sh
systemctl --user status nauka-sensor-gateway
systemctl --user restart nauka-sensor-gateway
journalctl --user -u nauka-sensor-gateway -f
```

### システムサービス

リポジトリを `/opt/nauka-sensor-gateway` に配置し、同ディレクトリで `python3 -m venv venv` と
`venv/bin/python -m pip install .` を実行します。システムサービスのユニットは `venv` を参照します。
専用グループと udev を設定し、OMRON を使用する場合は上記ドライバーサービスも導入します。

```sh
sudo useradd --system --no-create-home --shell /usr/sbin/nologin nauka-sensor-gateway
sudo install -m 600 .env /etc/nauka-sensor-gateway.env
sudo cp packaging/systemd/nauka-sensor-gateway.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now nauka-sensor-gateway
journalctl -u nauka-sensor-gateway -f
```

## 開発と検証

```sh
.venv/bin/python -m pip install -e '.[dev]'
.venv/bin/python -m pytest -q
.venv/bin/ruff check .
.venv/bin/ruff format --check .
.venv/bin/mypy src
MOSQUITTO_BIN=/usr/sbin/mosquitto .venv/bin/python -m pytest -q tests/test_mqtt.py
```

通常のテストは実機不要です。最後の結合テストは Mosquitto 2.x をローカルの一時ポートで起動し、
起動通知、ブローカー再起動、保持設定、正常終了を確認します。実環境では片側の抜き差しと
Home Assistant 再起動後の復帰も確認してください。
