# Google Photos E-Paper Bridge — Home Assistant Add-on Repository

Googleフォト共有アルバム → GDEP073E01 電子ペーパーフレーム（ESP32）への自動送信アドオンです。

## インストール方法

### 方法A: ローカルアドオンとして入れる（GitHub不要・最速）
1. このZIPを展開し、`gphotos-epd-bridge` フォルダを Home Assistant の `/addons/` 直下にコピーします
   （Sambaアドオンや SSH & Web Terminal アドオンでアクセスできます）
2. 設定 → アドオン → アドオンストア → 右上メニュー「更新を確認」で再読み込み
3. 「Google Photos E-Paper Bridge」をインストール → 「設定」タブでアルバムURL・ESP32のURL・トークンを入力 → 開始

### 方法B: GitHubリポジトリとして登録する
1. GitHubで空リポジトリを作成し、このフォルダの中身（`repository.yaml` と `gphotos-epd-bridge/`）を push します
2. HAのアドオンストア → リポジトリ管理にそのURLを追加すると、以降は更新もストア経由になります
   （Discord Bridge アドオンと同じ運用です）

## 前提
- ESP32側ファームは v2（認証対応版）。トークンはファームの `config.h` の `API_TOKEN` です
- 共有アルバムは「リンクを知っている全員が閲覧可」にしてください
- アドオンは `host_network: true` で動作し、LAN内のESP32へ直接届きます（IPv6アドレスも指定可）
