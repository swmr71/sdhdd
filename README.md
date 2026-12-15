# sdhdd

SDカードを挿入すると自動でHDDへコピーし、**内容を検証したうえで問題がなければ**SDカードをフォーマットするUbuntu向けCLIツールです。

学校行事やイベント撮影など、限られた枚数のSDカードを繰り返し利用する現場での利用を想定しています。

「コピー成功」ではなく **「検証成功」をもって初めてフォーマットを実行する** ことを最優先に設計されています。

---

## 特徴

- SDカードの自動検出（USB HDD/SSDの誤検出を防止）
- rsync によるコピー（プログレスバー・転送速度・残り時間をリアルタイム表示）
- SHA-256チェックサムによる厳密な内容検証
- 検証成功時のみフォーマットを実行（exfat / fat32 選択可）
- 保存先容量の事前チェック
- Ctrl+C による安全な中断
- システムディスクの誤操作防止
- 詳細ログの自動保存

---

## 必要環境

- Ubuntu 22.04 以降推奨
- Python 3.12 以上

### 必要パッケージ（OS側）

```bash
sudo apt update
sudo apt install -y rsync exfatprogs dosfstools udev
```

- `rsync` : ファイルコピー
- `exfatprogs` : exFATフォーマット (`mkfs.exfat`)
- `dosfstools` : FAT32フォーマット (`mkfs.vfat`)
- `udev` : デバイス検出（通常はプリインストール済み）

### 必要パッケージ（Python側）

```bash
pip install -r requirements.txt
```

`requirements.txt` の内容:

```
rich>=13.0
pyudev>=0.24
PyYAML>=6.0
```

---

## インストール

### apt (推奨・Ubuntu 24.04 以降)

自前 apt リポジトリ (dockapt) から入れます。依存パッケージも一緒に入ります。

```bash
sudo mkdir -p /etc/apt/keyrings
curl -fsSL https://apt.clusters-prj.com/key.asc | sudo tee /etc/apt/keyrings/clusters-prj.asc >/dev/null
sudo tee /etc/apt/sources.list.d/clusters-prj.sources >/dev/null <<'EOT'
Types: deb
URIs: https://apt.clusters-prj.com
Suites: stable
Components: main
Signed-By: /etc/apt/keyrings/clusters-prj.asc
EOT
sudo apt update
sudo apt install sdhdd
```

設定は `/etc/sdhdd/config.yaml` を編集します (`sudo sdhdd` で自動的に読み込まれます)。

### リリース手順 (メンテナ向け)

`v1.0.0` のようなタグを push すると GitHub Actions が `.deb` をビルドし、dockapt へ登録して Release に添付します。
リポジトリの Secrets に `DOCKAPT_URL` と `DOCKAPT_TOKEN` が必要です。

### ソースから

```bash
git clone <このリポジトリ>
cd sdhdd
pip install -r requirements.txt
```

システムコマンドとして使いたい場合は、シンボリックリンクを作成してください。

```bash
chmod +x main.py
sudo ln -s "$(pwd)/main.py" /usr/local/bin/sdhdd
```

---

## 使い方

### 基本の実行

```bash
sdhdd
```

フォーマットを行う場合は root 権限が必要です（SDカードのマウント・アンマウント・フォーマットを行うため）。

```bash
sudo sdhdd
```

root権限なしで実行した場合、**コピーと検証までは実行されますが、フォーマットはスキップされます。**

### 設定ファイルを指定する

```bash
sdhdd -c /path/to/config.yaml
```

### 複数枚のSDカードを連続して処理する

```bash
sudo sdhdd --loop
```

1枚処理が完了すると再び待機状態に戻り、次のSDカード挿入を待ちます。Ctrl+Cで終了します。

### 開発・動作確認モード（実SDカードなしでテストする）

WSLなど、USBデバイスが直接見えない環境でロジックだけを確認したい場合は `--dev-source` でSDカード検出をスキップできます。

```bash
sdhdd -c config.yaml --dev-source ./test_sdcard_folder
```

- 指定したフォルダを「SDカードの中身」とみなし、コピー・検証のみを実行します。
- フォーマットは（実デバイスが存在しないため）常にスキップされます。
- 実機（Ubuntuネイティブ環境、またはUSBパススルー設定したVM/LXC）での本番動作確認は別途必ず行ってください。

---

## 設定ファイル (config.yaml)

実行時のカレントディレクトリ、または `~/.config/sdhdd/config.yaml` に配置すると自動的に読み込まれます。

```yaml
destination: /mnt/HDD/Backup
filesystem: exfat        # exfat または fat32
verify: true
log_directory: ~/.local/share/sdhdd/logs
beep: true
event_name: ""            # 例: "運動会"
camera_name: ""            # 例: "CameraA"
min_capacity_gb: 0.5
max_capacity_gb: 512
excluded_devices:
  - /dev/sda
  - /dev/nvme0n1
```

保存先には自動的に日付フォルダが作成されます。

```
/mnt/HDD/Backup/2026-07-28/
```

`event_name` / `camera_name` を設定すると、さらにサブフォルダが追加されます。

```
/mnt/HDD/Backup/2026-07-28/運動会/CameraA/
```

---

## 動作の流れ

1. `SDカードを待っています...` と表示して待機
2. SDカード挿入を検出し、デバイス名・容量を表示
3. 保存先の空き容量を確認（不足時は中止）
4. rsync でコピー（進捗・速度・残り時間を表示）
5. コピー内容をSHA-256チェックサムで検証
6. 検証成功時のみフォーマットを実行（root権限が必要）
7. 完了メッセージとベル音

検証に失敗した場合、または root 権限がない場合は、**SDカードは絶対にフォーマットされません。**

---

## 安全機能

| 機能 | 内容 |
|---|---|
| 容量事前チェック | 保存先の空き容量が不足していれば処理前に中止 |
| コピー失敗時 | フォーマットを行わない |
| 検証失敗時 | フォーマットを行わない（不一致ファイル一覧をログとログファイルに出力） |
| Ctrl+C | 安全に処理を中断（中途半端な状態でのフォーマットは発生しない） |
| システムディスク保護 | ルートファイルシステムと同一デバイスへのフォーマットを拒否 |
| root権限チェック | フォーマットなどroot権限が必要な処理は明示的に警告・スキップ |

---

## ログ

実行ごとに `log_directory` 設定で指定したディレクトリ（既定: `~/.local/share/sdhdd/logs`）に
`sdhdd_YYYYMMDD_HHMMSS.log` という名前でログファイルが作成されます。
検証で不一致となったファイル名やエラー内容もすべて記録されます。

---

## ディレクトリ構成

```
sdhdd/
├── main.py        # エントリーポイント（起動・全体制御）
├── detector.py     # SDカード検出（pyudev）
├── copier.py       # rsync によるコピー処理
├── verifier.py     # SHA-256チェックサムによる検証処理
├── formatter.py    # フォーマット処理（mkfs.exfat / mkfs.vfat）
├── config.py       # 設定ファイルの読み込み
├── logger.py       # ログ機能
├── ui.py           # rich を用いた画面表示
├── utils.py        # 共通ユーティリティ
├── config.yaml     # デフォルト設定ファイル
├── requirements.txt
└── README.md
```

---

## トラブルシューティング

- **`rsync コマンドが見つかりません`**
  → `sudo apt install rsync` を実行してください。
- **`mkfs.exfat コマンドが見つかりません`**
  → `sudo apt install exfatprogs`（exFAT）または `sudo apt install dosfstools`（FAT32）を実行してください。
- **SDカードが検出されない**
  → USBカードリーダーの場合、`ID_MODEL` にカードリーダーであることを示す情報が含まれない機種では
    自動検出できない場合があります。その場合は `excluded_devices` やデバイス名を確認し、
    Issue等でご相談ください。
- **フォーマットされない**
  → root権限で実行しているか（`sudo sdhdd`）、検証が成功しているかをログで確認してください。

---

## ライセンス

社内・個人利用を想定した参考実装です。実運用前に、ご自身の環境で十分にテストしてください。
