#!/usr/bin/env python3
"""調整WebUI: ディザ方式・強さ・明るさ・コントラスト・彩度・ガンマ・はめ込みを
プレビューを見ながら調整し、「既定」としてJSONに保存するモジュール。

保存先JSONは bridge.py の --adjust-file で各サイクル読み直されるため、
保存した瞬間から自動取得の変換にも反映される (設定が変わると state キーが
変わるので、送信済みの写真も次のサイクルで変換し直される)。

使い方:
    import adjust_ui
    adjust_ui.start_adjust_ui(port, album_urls, settings_path, token,
                              {"panel": ..., "orientation": ..., "portrait_rotate": ...})

API (X-API-Token ヘッダ必須。token 未設定は fail-closed で全拒否):
    GET  /                調整ページ
    GET  /api/settings    保存済みの調整値
    POST /api/settings    {params} を保存
    POST /api/upload      {data: base64画像} プレビュー用に自分の画像を使う
    POST /api/preview     {source: latest|random|upload|same, params} -> {png, colors, ms, auto}
                          same は前回のプレビュー生成に使った画像そのもの
                          (再変換ボタン用。無ければ latest で代替)
                          auto は自動モードON時に採用された方式・調整値と
                          解析値 (OFF時は null)
    GET  /api/presets     お気に入り一覧 {presets: {name: params}}
    POST /api/presets     {action: save|delete, name, params} お気に入りの保存/削除
                          (既定ファイルとは別ファイル。既定の保存では一切変更されない)

v1.11 で追加:
    GET  /send            指定画像の送信ページ (スプールから選択 / 画像アップロード)
    GET  /api/send/devices  送信先デバイス一覧 {devices: [{entry, url, panel}]}
    GET  /api/send/photos   スプール内写真一覧 {photos: [{label, preview, panels}]}
    GET  /spool_preview/<ファイル名>  スプールのプレビューPNG (認証あり)
    POST /api/send/photo    {label, devices:[entry,...]} スプールの写真を選んだ端末へ送信
    POST /api/send/upload   {data: base64, devices:[...], rotation: bool}
                            アップロード画像を変換して送信 (rotation=true でスプールにも追加)
    POST /heartbeat/<名前>  本体からのハートビート受信 (v1.35 から他の API と
                            同じ認証が必須。本体は FW v2.29 からトークンを付ける)
    GET  /heartbeats      ハートビート受信状況の一覧ページ (認証あり)
    GET  /env             .env 編集ページ (単体版のみ。認証あり)
    POST /api/env         {values: {KEY: value}} .env を保存 (反映は再起動後)

v1.12 で追加:
    POST /api/env         {values, restart: true} 保存後にプロセスを再起動して
                          .env を読み直す (単体版のみ。/env の「保存して再起動」)
    GET  /api/favorites   お気に入り (端末で自動削除されない bin 名) の一覧
    POST /api/favorites   {name, on} お気に入りの付け外し。favorites.json に
                          保存し、登録端末へは即時 POST /fav で通知する。
                          プル端末はフィードの /feed/favorites.txt で同期する
    /heartbeats           端末のIPv6アドレスへのリンクを追加。表は .tblwrap
                          で包み狭幅でもはみ出さない (v1.33: 表示中列と★トグル
                          は廃止し、リンクは名前セルへ移した)

v1.11.1 で追加:
    GET  /update          zipアップロード自己更新ページ (単体版のみ。認証あり)
    GET  /api/update/status  自己更新の可否 {available, reason?}
    POST /api/update/upload  {data: base64 zip} プログラムファイルだけを
                          差し替えて自プロセスを再起動する。.env は絶対に
                          上書きしない。差し替え前に backup-<日時> へ退避する

v1.14 で追加 (自動調整モード):
    調整値に auto (ON/OFF、既定OFF) を追加。ON の間は写真ごとに最適な
    ディザ方式と調整値が自動で選ばれ、手動指定より優先される (bridge.py の
    resolve_adj)。プレビューの応答 auto に採用パラメータが入る

v1.13 で追加 (サーバー間連携・二重送信防止):
    GET  /api/peer/seen   自分の seen.json (seen_pull.json も) の配信済みキー
                          一覧を返す。キーは端末プレフィックスを除いた基本キー
                          に正規化する (認証は X-API-Token)
    POST /api/peer/seen   {keys: [...]} 相手の配信済みキーを受け取り、
                          データフォルダの peer_seen.json にマージ保存する。
                          bridge.py はサイクル開始時にこれを読み、配信済み
                          扱いでスキップする (HA→Altare の一方向連携用)

v1.15 で追加 (リモート管理と今すぐ配信):
    GET  /api/remote/heartbeats  ハートビート保存データを JSON で返す
                          (単体版のみ、X-API-Token 認証)
    GET  /api/remote/env  .env の既存キーと値を JSON で返す (単体版のみ)
    POST /api/remote/env  {values, restart} .env を保存する (単体版のみ)
    POST /api/remote/update  zip自己更新 (multipart の file、または
                          JSON {data: base64}) (単体版のみ)
    POST /api/remote/update/chunk  zip自己更新の分割受信 (v1.26)。
                          {upload_id, index, total, size, data} を
                          192KB チャンクで受け、全チャンクが揃ったら
                          /api/remote/update と同じ検証・適用を行う。
                          中継 (/api/relay/update) はこちらを使う
    POST /api/remote/push_now  {device: ESP32エントリ} その端末へ次の
                          写真を即時Pushする (単体版のみ)
    GET  /remote          リモート (Altare) 管理ページ。peer_url 設定時のみ
                          トップページにリンクが出る。ハートビート確認、
                          .env 編集、zip更新の送信を相手サーバーへ中継する
    GET  /api/relay/heartbeats / GET・POST /api/relay/env /
    POST /api/relay/update / POST /api/relay/push_now
                          /remote ページ用の中継エンドポイント (自サーバー内)
    POST /api/push-now    {device: ESP32エントリ} 自サーバーの登録端末へ
                          次の写真を即時Pushする (/heartbeats のボタン用)。
                          選ぶ写真と state キーは bridge.py の通常サイクルと
                          同じ規則で、配信できたら seen.json に記録する
    POST /api/band-push   {device: ESP32エントリ} その端末へ現在の帯
                          ファイルを即時送信する (v1.27、デバイス別 帯表示と
                          /heartbeats のボタン用)。送信は通常配信と同じ
                          経路で、帯表示 OFF の端末には消去用の帯が送られる
    POST /api/remote/band_push / POST /api/relay/band_push
                          帯ファイル即時送信のリモートAPIと中継 (v1.27、
                          push_now と同じ方式)
    POST /api/heartbeats/delete {name: ハートビート名} 自サーバーの
                          ハートビート受信記録を1件消す (v1.28.2、
                          /heartbeats のボタン用。連携先の記録は対象外)

v1.16 で追加:
    .env 編集の型付きコントロール: /env と /remote の .env フォームで、
                          固定選択肢のキーはプルダウン、数値キーはスライダー
                          +数値入力 (範囲はアドオン config.yaml の schema と
                          同じ) で編集する。GET /api/env と GET
                          /api/remote/env の entries に control 情報を付け、
                          現在値が選択肢に無い場合は選択肢へ含めて壊さない
    GET /api/relay/env    連携先の entries に、自サーバーの対応値との比較
                          (diff / own_value) と比較元の注記 (compare_note) を
                          付けて返す。/remote では異なる行を強調表示する
    GET  /api/ops         運用設定の状態 {items: {key: {value, ops_value,
                          source, control, label}}, base_label}
    POST /api/ops         {values: {key: 値 or null}} 運用設定
                          (ops_settings.json) を保存する。null は未設定に
                          戻す。対象は interval_minutes / limit_per_cycle /
                          mode / newest_per_cycle / random_per_cycle /
                          burst_window_sec / delivery_mode / panels。
                          bridge.py が毎サイクル読み直して基本値より優先
                          するため、再起動なしで反映される
    POST /api/spool/delete  {labels: [...]} スプールの写真を選んで削除
    POST /api/spool/clear   スプールを初期化 (全削除)。どちらも bin と
                          プレビューとプル用 ack 待ち帳簿を消し、seen.json
                          は変更しない。お気に入りの写真は黙って消さず、
                          スキップして結果に明示する
    GET  /api/remote/spool / POST /api/remote/spool/delete /
    POST /api/remote/spool/clear
                          スプール管理のリモートAPI (単体版のみ、認証あり)
    GET  /api/relay/spool / POST /api/relay/spool/delete /
    POST /api/relay/spool/clear / GET /api/relay/spool_preview/<名前>
                          /remote のスプール管理用の中継エンドポイント

v1.17 で追加:
    GET  /api/device-albums  デバイス別アルバムの状態 {devices, albums}。
                          devices は既知デバイスの一覧 (Push送信先・
                          ハートビートで見えている名前・保存済みキー) で、
                          albums は device_albums.json の内容
    POST /api/device-albums  {values: {キー: [ソース,...]}} デバイス別
                          アルバムを保存する。空リストで既定に戻る。bridge
                          が毎サイクル読み直すため再起動なしで反映される。
                          対象は Push 送信先のみ (pull はフィード取得時に
                          端末を識別できないため共通アルバムのまま)
    調整値に date_place (撮影場所の重ね表示、EXIF GPS → 逆ジオコーディ
                          ングで市区町村レベルの地名。位置・サイズ・色は
                          撮影日と共有) と weather (天気予報の帯: ON/OFF、
                          帯位置 weather_pos、帯背景 weather_bg、地域の
                          緯度経度 weather_lat / weather_lon) を追加。
                          プレビューは現在の天気で帯をパッチした見本を返し、
                          応答の place に重ねた地名 (無い場合は null) が入る

v1.18 で追加:
    GET  /api/device-weather  デバイス別 天気の地域の状態 {devices,
                          settings}。devices は既知デバイスの一覧
                          (Push送信先・ハートビート名・フィードで見えた
                          デバイスID・保存済みキー)、settings は
                          device_weather.json の内容 (住所と変換済みの
                          緯度経度)
    POST /api/device-weather  {values: {キー: {address: 住所} または
                          {address: "", lat: null, lon: null} で解除}}
                          住所は保存時に Nominatim の前方検索で緯度経度へ
                          変換して一緒に保存する。bridge が毎サイクル
                          読み直すため再起動なしで反映される
    天気のデバイス側合成: FW v2.11 以上の端末には写真を土台のまま送り、
                          天気は天気ファイル (帯だけの別ファイル) として
                          端末の /weather へ送る (今すぐ配信・指定送信)。
                          v2.11 未満には従来どおりサーバー側で差し替える。
                          プレビューは従来どおり合成見本を返す

v1.18.3 で追加:
    POST /api/fw/upload/chunk  ファームウェア登録の分割アップロード。
                          {upload_id, board, version, index, total, size,
                          data: base64チャンク} を順に受け取り、一時フォルダに
                          集めて全チャンクが揃った時点で組み立てて登録する。
                          HA Ingress 経由では大きな単発 POST の応答が空になる
                          事象があったため、1リクエストを小さく保つ方式に変更。
                          応答は成功・失敗とも必ず JSON
    POST /api/preview/send  {params, devices: [entry]} プレビュー表示中の
                          画像を、画面上の調整値そのままで変換して選んだ
                          Push送信先へ配信する。天気の扱いは指定送信と同じ
                          (FW v2.11以上は天気ファイル別送、未満は差し替え)

v1.21 で追加 (メッセージボード):
    調整値に msg_board (メッセージボードのマスター ON/OFF) を追加。
                          ON の間、messages.json の期間中メッセージが
                          天気の帯の代わりに表示される (天気より優先、
                          メッセージごとの merge_weather が ON なら
                          天気も一緒に表示)。帯の確保は天気 ON または
                          メッセージボード ON のとき
    GET  /api/messages    メッセージ一覧と既知デバイス {messages,
                          devices, now}。messages は messages.json の内容
    POST /api/messages    {action: "upsert", message: {id?, text, start,
                          end, devices, enabled, merge_weather}} /
                          {action: "delete", id} / {action: "toggle",
                          id, enabled}。start/end は UNIX時間 (秒) でも
                          ISO形式でもよい。検証エラーは 400 + JSON
    POST /api/strip/preview  {params, text?, merge_weather?} 帯だけの
                          プレビュー {png, kind, text}。text を渡すと
                          未保存の入力文字で描き、渡さなければ現在の
                          帯の内容 (有効なメッセージ > 天気 > 無地) を
                          描く。描画は本番の帯描画と同一経路
    プレビュー応答に message (表示中のメッセージ文字、無ければ null)
                          が入り、画面に「メッセージボード表示中」と出る
    /remote からのメッセージ管理 (追加・編集・削除) は対象外 (各
                          サーバーが messages.json を個別に持つ)。
                          登録内容の一括適用は v1.23 の設定同期で行う

v1.22 で追加 (帯の端末側合成への一本化・端末別 ON/OFF):
    帯のサーバー側合成 (スプライス) を廃止し、帯は常に ESP32 側で
                          写真の上に合成する方式に一本化した。配信する
                          写真は全経路で帯なし (土台のまま) になり、帯
                          ファイルは FW v2.11 以上かつ端末別設定が ON の
                          端末にだけ送る。画面上のプレビュー (写真
                          プレビュー・帯プレビュー) は従来どおり、端末で
                          合成した後の見た目を示すシミュレーションとして
                          合成した画像を表示する (配信物ではない)
    GET  /api/device-band  端末ごとの帯表示の状態 {devices, settings}。
                          devices はデバイス別 天気の地域と同じ一覧、
                          settings は band_devices.json の内容 (OFF の
                          端末だけが {キー: {"band": false}} で入る)
    POST /api/device-band  {values: {キー: {"band": 真偽} または 真偽}}
                          端末ごとの帯表示 ON/OFF を保存する。OFF だけを
                          記録し、ON に戻すと記録が消える。bridge が毎
                          サイクル読み直すため再起動なしで反映される

v1.23 で追加 (ファームウェア登録と画面設定の peer 連携):
    GET  /api/remote/firmware  連携先のファームウェア登録状況
                          {boards: {ボード: メタ or null}, version}
                          (単体版のみ、X-API-Token 認証)
    GET  /api/remote/fw/bin?board=<board>  登録済み bin の実体
                          (v1.54、ファーム同期の取得用。単体版のみ、
                          X-API-Token 認証)
    POST /api/remote/fw/upload/chunk  連携先でのファームウェア登録。
                          ローカル登録の分割アップロード
                          (/api/fw/upload/chunk) と全く同じ形式・検証で、
                          揃った時点で連携先の登録簿に保存する (単体版
                          のみ)。大きな単発 POST が中継で空になる問題を
                          避けるため、登録は必ずこの分割方式で行う
    GET  /api/relay/firmware  自分と連携先の登録状況 {peer_configured,
                          peer_supported, peer_version, local, peer,
                          error}。連携先が旧版で API が無い場合は
                          peer_supported=false (未対応 (旧版))
    POST /api/fw/relay    {board} 登録済みファームウェアを連携先へ
                          手動送信する (分割アップロードで中継し、
                          完了時に md5 が一致するか確認する)
    ローカル登録 (/api/fw/upload/chunk の完了時と /api/fw/upload) が
                          成功し peer_url が設定されていれば、同じ
                          ボード・バージョン・bin を連携先へ自動で
                          中継登録する。応答に fw_relay {ok, detail} が
                          入り、登録画面に結果が表示される。中継が
                          失敗してもローカル登録は成功として扱う
    POST /api/remote/config  {kind, data} 画面設定の連携先適用
                          (単体版のみ)。kind は settings / presets /
                          ops / device_albums / device_weather /
                          band_devices / messages。受け取った内容を
                          ローカル保存と全く同じ保存先・形式・検証で
                          書き込む (置き換え)。不正な内容は 400 で
                          返し、既存の設定は変更しない
    POST /api/relay/config  {kind} 自分の保存済み設定を連携先へ送る。
                          kind="all" で全種類をまとめて送り、種類ごと
                          の結果 {ok, detail} を返す。連携先が旧版で
                          未対応の場合は ok=false でその旨を返す
    調整ページの各カード (変換調整・プリセット・運用設定・デバイス別
                          アルバム・デバイス別 天気の地域・デバイス別
                          帯表示・メッセージボード) に、peer_url 設定時
                          のみ「Altareにも同じ設定を適用」ボタンを
                          表示する。/remote には「設定の同期」カードを
                          追加し、種類ごとの送信と全送信ができる。
                          どの種類も保存先が毎サイクル読み直されるため、
                          適用は再起動なしで反映される

v1.24 で追加 (帯を写真に重ねる変換モード):
    調整値に band_overlay (帯を写真に重ねる) を追加。ON のとき変換で
                          帯の土台を予約せず写真を全面にし、帯は端末
                          側で写真の端に重なって表示される。既定 OFF
                          (従来どおり土台を予約)。settings の一項目
                          として保存され、peer 設定同期でも送られる。
                          全面モードで帯を消す経路 (端末別 OFF・期間
                          終了後の残帯) は、無地で覆わず生成時刻が過去
                          の帯ファイルを送る (bridge 側の通常サイクル
                          と同じ。こちらの _send_weather_file も同じ
                          扱いにする)

v1.25 で追加:
    GET  /api/devices-reg  デバイス登録の状態 {devices, legacy}。legacy は
                          起動時指定 (ESP32_URL / esp32_url) 由来の送信先
    POST /api/devices-reg  {action: upsert, device: {name, kind, url?,
                          device_id?, panel}} / {action: delete, name}
                          デバイス登録 (devices.json) の追加・編集・削除。
                          検証エラーは 400 で理由を返す
    GET  /api/links       メイン画面下部の相互リンク {links: [{label, url}]}
                          (HA は単体版で HA_URL 設定時、Altare は peer_url
                          設定時、ESP32 はハートビートのアドレス優先)
    /heartbeats           peer (Altare) のハートビートも下段に表示する
                          (★は表示のみ、今すぐ配信は連携先経由)。FW の
                          更新進捗 (ota_active / ota_progress、FW v2.14
                          以降) を「更新中 ○○%」と表示する
    拠点名表示            配信先などの表示名は、デバイス登録の拠点名 >
                          ハートビート名 > URL の優先順位で解決する
                          (device_label)。内部の値 (エントリ文字列) は不変
    アドオン版のナビ      アドオン版 (env_file なし) ではメイン画面の
                          ナビゲーションに /env /update へのリンクを出さない
    開閉マーカー修正      details.card の summary マーカーが「B8」「BE」と
                          表示される不具合を修正 (CSS の \\25B8 が Python
                          文字列の8進エスケープとして解釈されていた)。
                          ▸ / ▾ を直接書き、標準マーカーは隠す

v1.32 で追加:
    GET  /api/device-settings  デバイス別 表示設定の状態 {devices,
                          settings}。devices は一本化グループ、settings は
                          device_settings.json の内容 (_rev / _src を含む)
    POST /api/device-settings  {values: {キー: {項目: 値}}} 項目の値が
                          None / 空文字なら「全体に従う」として落とす。
                          保存時に _rev を +1 し _src="server" にする
    GET  /settings-guide  設定項目の説明ページ (静的 HTML)
    POST /heartbeat/<名前>  応答に srv (その端末のデバイス別 表示設定の
                          解決済み写し {rev, values}) を含めるよう拡張。
                          端末が申告した srv / srv_rev は
                          bridge.apply_heartbeat_srv で取り込む (⑧)。
                          ステータス 200 と JSON の形は従来どおり
    /api/devcfg           devices[] に last_heartbeat (最終ハートビート
                          時刻) と last_feed (最終フィード接触時刻) を追加

v1.38.3 で追加:
    POST /api/devlog/upload  端末ログの差分アップロード (FW v2.71)。
                          認証は端末向け (マスターまたは X-Device-Id の
                          端末の導出トークン)。ヘッダ X-Log-Gen (世代)
                          / X-Log-Offset (開始位置) で位置合わせし、
                          本文 (ログの生バイト) を devlog/<device_id>.log
                          へ追記する。世代が変われば保持をリセット。
                          offset 不一致は 409 で {"stored": 現在の
                          バイト数} を返す。保持は端末あたり最大
                          512KB (末尾保持)。応答は {"stored": n}
    GET  /api/devlog/<device_id>  保持中の端末ログを text/plain で
                          返す (管理系のためマスターのみ。無ければ 404)
    bridge.mem_blob_cap_bytes  メモリ保持フォールバックの上限を環境
                          変数 MEM_BLOB_CAP_MB (MB単位) で変更可能に
                          (未設定・不正値は従来どおり 256MB)

v1.48 で変更:
    GET  /heartbeats      /history へのリダイレクトに変更 (ブックマーク
                          互換)。ハートビート画面は通信履歴ページへ統合し、
                          最新ハートビート要約・操作ボタン (今すぐ配信 /
                          帯を送る / ログ / 記録を消す)・端末ログ閲覧・
                          連携先のハートビート表示を /history へ移設した。
                          API (/api/heartbeats 系・/api/remote/heartbeats・
                          /api/relay/heartbeats) は従来どおり残る
  v1.49 で追加:
    POST /api/weather/geocode  住所 → 地名候補 (国土地理院の住所検索を
                          優先し Nominatim へフォールバック)
    POST /api/weather/test     保存前の取得確認。座標 (または住所) で
                          実際に予報を取得し、地名・座標・要約を返す
    天気の地域は住所でも指定できる (全体設定の天気カードとデバイス別
    天気の地域)。保存形式は従来どおり lat/lon が正で住所はラベル保持、
    緯度経度の直接入力もフォールバックとして残る
  v1.50 で変更:
    デバイス別 表示設定で同一端末が別名キーごとに分かれる問題を修正。
    別名解決 (bridge.device_alias_keys) が URL のホスト一致でも登録を
    引き当て、http/https の違いを同一視するようにした。表示は優先
    規則 (rev の大きい方、同 rev はサーバー保存側) で勝ちエントリを
    併合し、ハートビート取り込み時には分かれたエントリを実統合する
    POST /api/devices/forget  把握記録の削除 (通信履歴ページの
                          「この端末の記録を削除」)。ハートビート記録・
                          通信履歴・デバイス別設定を別名キーごと消す。
                          端末登録 (devices.json) は消さない
"""
import base64
import hashlib
import io
import json
import os
import random
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import requests
from PIL import Image

import bridge

# スプール削除時に呼び出すフック (v1.16)。フィードサーバーの ack 待ち帳簿は
# 起動側 (run_addon / run_standalone) のメモリ上にあるため、起動側が
# 「削除されたファイル名のリストを受け取る関数」をここへ登録する。
# 登録が無い場合はファイル削除だけを行い、ack 帳簿は残る (削除済みファイル
# への ack はフィード側で 404 になるだけで実害はない)。
SPOOL_DELETE_HOOKS = []

# .env 編集の型スキーマ (v1.16)。範囲・選択肢はアドオン config.yaml の
# schema に合わせる。ここに無いキーはテキスト入力のまま。
ENV_CONTROLS = {
    "MODE": ("select", ["new", "mix"]),
    "ASPECT": ("select", ["all", "portrait", "landscape"]),
    "ORIENTATION": ("select", ["landscape", "portrait"]),
    "FIT": ("select", ["blur", "fit", "crop"]),
    "VIDEOS": ("select", ["skip", "poster"]),
    "PANEL": ("select", ["gdep073e01", "gdeb0709e01"]),
    "DELIVERY_MODE": ("select", ["push", "pull", "both"]),
    "INTERVAL_MINUTES": ("range", 5, 10080),
    "LIMIT_PER_CYCLE": ("range", 1, 49),
    "NEWEST_PER_CYCLE": ("range", 0, 20),
    "RANDOM_PER_CYCLE": ("range", 0, 20),
    "BURST_WINDOW_SEC": ("range", 0, 3600),
    "PORTRAIT_ROTATE": ("range", -90, 90),
    "PULL_EXPECTED_DEVICES": ("range", 1, 10),
    "PULL_EXPECTED_DEVICES_GDEB": ("range", 1, 10),
    "ALERT_AFTER_FAILURES": ("range", 0, 20),
    "FEED_PORT": ("number", 1024, 65535),
    "ADJUST_PORT": ("number", 1024, 65535),
}


def env_control(key, value):
    """.env の1キー分の入力部品情報を返す。select の場合は現在値が選択肢に
    無ければ選択肢へ含める (保存で値を壊さないため)。"""
    spec = ENV_CONTROLS.get(key)
    if spec is None:
        return {"kind": "text"}
    if spec[0] == "select":
        options = list(spec[1])
        if value not in options:
            options.append(value)
        return {"kind": "select", "options": options}
    return {"kind": spec[0], "min": spec[1], "max": spec[2]}


# 運用設定 (WebUI) の表示用スキーマ (v1.16)。検証範囲は bridge.py 側の
# OPS_INT_RANGES / OPS_CHOICES と一致させること。
OPS_UI_SCHEMA = {
    "interval_minutes": {"label": "配信間隔 (分)", "kind": "range",
                         "min": 5, "max": 10080},
    "limit_per_cycle": {"label": "1サイクルの上限 (枚)", "kind": "range",
                        "min": 1, "max": 49},
    "spool_limit": {"label": "未配信スプールの上限 (ファイル数、0=無制限)",
                    "kind": "range", "min": 0, "max": 10000},
    "mode": {"label": "選択モード", "kind": "select",
             "options": ["new", "mix"],
             "labels": {"new": "new (未送信を順に)",
                        "mix": "mix (最新+ランダム)"}},
    "newest_per_cycle": {"label": "mix: 最新から取る件数", "kind": "range",
                         "min": 0, "max": 20},
    "random_per_cycle": {"label": "mix: ランダムに取る件数", "kind": "range",
                         "min": 0, "max": 20},
    "burst_window_sec": {"label": "連写除外の間隔 (秒、0で無効)",
                         "kind": "range", "min": 0, "max": 3600},
    "delivery_mode": {"label": "配送方式", "kind": "select",
                      "options": ["push", "pull", "both"],
                      "labels": {"push": "push (端末へ送信)",
                                 "pull": "pull (スプールへ保存)",
                                 "both": "both (両方)"}},
    "panels": {"label": "変換対象パネル", "kind": "panels"},
    # v1.19: 変換系 (変更すると setting_key が変わり再変換・再送される)
    "aspect": {"label": "縦横比 (対象の絞り込み)", "kind": "select",
               "options": ["all", "portrait", "landscape"],
               "labels": {"all": "all (すべて)",
                          "portrait": "portrait (縦長だけ)",
                          "landscape": "landscape (横長だけ)"}},
    "fit": {"label": "余白の扱い (はめ込み)", "kind": "select",
            "options": ["blur", "fit", "crop"],
            "labels": {"blur": "blur (ぼかし背景)",
                       "fit": "fit (白背景フィット)",
                       "crop": "crop (切り抜き)"}},
    "orientation": {"label": "画面の向き", "kind": "select",
                    "options": ["landscape", "portrait"],
                    "labels": {"landscape": "landscape (横)",
                               "portrait": "portrait (縦)"}},
    "portrait_rotate": {"label": "縦設置時の回転 (度)", "kind": "range",
                        "min": -90, "max": 90},
    # v1.19: 失敗通知 (ランナーの監視ループが毎回読み直して反映する)
    "alert_after_failures": {"label": "失敗通知のしきい値 (連続回数、0で無効)",
                             "kind": "range", "min": 0, "max": 20},
    "alert_notify_service": {"label": "失敗通知のサービス名 (通知先)",
                             "kind": "text"},
}
OPS_UI_ORDER = ("interval_minutes", "limit_per_cycle", "spool_limit", "mode",
                "newest_per_cycle", "random_per_cycle", "burst_window_sec",
                "delivery_mode", "panels",
                "aspect", "fit", "orientation", "portrait_rotate",
                "alert_after_failures", "alert_notify_service")
# 運用設定が未設定のときに使う既定値 (base_cfg に無い場合のフォールバック)
OPS_DEFAULTS = {"interval_minutes": 60, "limit_per_cycle": 5,
                "spool_limit": 0, "mode": "new",
                "newest_per_cycle": 3, "random_per_cycle": 2,
                "burst_window_sec": 30, "delivery_mode": "pull",
                "panels": ["gdep073e01", "gdeb0709e01"],
                "aspect": "all", "fit": "blur", "orientation": "landscape",
                "portrait_rotate": -90, "alert_after_failures": 3,
                "alert_notify_service": ""}

# 起動時のエントリポイント (自己更新後の再起動で使う)。run_standalone は
# bridge 用に sys.argv を差し替えてしまうため、import 時点の値を控える。
_ENTRY_SCRIPT = None
try:
    if sys.argv and sys.argv[0].endswith(".py"):
        _ENTRY_SCRIPT = str(Path(sys.argv[0]).resolve())
except Exception:
    _ENTRY_SCRIPT = None


def _entry_script():
    """再起動用エントリ (Altare=main.py / OCI等=run_standalone.py) のパス。"""
    here = Path(__file__).resolve().parent
    cands = [_ENTRY_SCRIPT, str(here / "main.py"), str(here / "run_standalone.py")]
    for c in cands:
        if c and Path(c).is_file():
            return c
    return None


def _schedule_restart(delay=0.8, scrub_env_file=None):
    """応答を返し終えてから、自プロセスを新しいコードで起動し直す。

    scrub_env_file (.env) が渡された場合、そのキー名を環境変数から落として
    から起動し直す。Altare の main.py は .env を setdefault で読み込むため、
    落としておかないと execv で引き継いだ旧値が優先されてしまい、編集した
    .env が反映されない。"""
    def go():
        time.sleep(delay)
        entry = _entry_script()
        if not entry:
            print("[adjust-ui] restart skipped: entry script not found", flush=True)
            return
        if scrub_env_file:
            try:
                for line in Path(scrub_env_file).read_text(
                        encoding="utf-8").splitlines():
                    s = line.strip()
                    if s and not s.startswith("#") and "=" in s:
                        os.environ.pop(s.split("=", 1)[0].strip(), None)
            except Exception as e:
                print(f"[adjust-ui] env scrub failed: {e}", flush=True)
        print(f"[adjust-ui] restarting: {entry}", flush=True)
        try:
            os.execv(sys.executable, [sys.executable, entry])
        except Exception as e:
            print(f"[adjust-ui] restart failed: {e}", flush=True)
    threading.Thread(target=go, daemon=True).start()

DEFAULT_PARAMS = {"dither": "floyd", "strength": 1.0, "brightness": 0,
                  "contrast": 1.0, "saturation": 1.0, "gamma": 1.0, "fit": "blur",
                  "date_stamp": False, "date_pos": "bottom_right", "date_size": 28,
                  "date_color": "white", "date_outline_color": "black",
                  "date_outline": 2, "auto": False,
                  "auto_bright_offset": 0, "auto_factor": 1.0,
                  "auto_use_dither": True, "auto_use_brightness": True,
                  "auto_use_contrast": True, "auto_use_saturation": True,
                  "auto_use_gamma": True,
                  "date_place": False,
                  "weather": False, "weather_pos": "bottom",
                  "weather_bg": "white", "msg_board": False,
                  "band_overlay": False,
                  "weather_style": "arrow", "weather_styles": ["arrow"],
                  "band_height": 100,
                  "weather_valid_hours": 6,
                  "weather_lat": bridge.WEATHER_DEFAULT_LAT,
                  "weather_lon": bridge.WEATHER_DEFAULT_LON}
COLOR_NAMES = {0x0: "黒", 0x1: "白", 0x2: "黄", 0x3: "赤", 0x5: "青", 0x6: "緑", 0x7: "灰"}
DATE_COLOR_LABELS = {"black": "黒", "white": "白", "yellow": "黄",
                     "red": "赤", "blue": "青", "green": "緑"}
DATE_POS_LABELS = {"bottom_left": "左下", "bottom_center": "下中央",
                   "bottom_right": "右下", "top_left": "左上", "top_right": "右上"}


def sanitize(params: dict, base_cfg: dict) -> dict:
    """範囲外の値を丸める。panel/orientation も含めた完全なパラメータを返す。"""
    p = dict(DEFAULT_PARAMS)
    src = params or {}
    for k in DEFAULT_PARAMS:
        if k in src:
            p[k] = src[k]
    if p["dither"] not in bridge.DITHER_METHODS:
        p["dither"] = "floyd"
    if p["fit"] not in ("blur", "fit", "crop"):
        p["fit"] = "blur"
    p["strength"] = min(2.0, max(0.0, float(p["strength"])))
    p["brightness"] = min(100, max(-100, int(p["brightness"])))
    p["contrast"] = min(3.0, max(0.2, float(p["contrast"])))
    p["saturation"] = min(3.0, max(0.0, float(p["saturation"])))
    p["gamma"] = min(3.0, max(0.2, float(p["gamma"])))
    p["date_stamp"] = bool(p["date_stamp"])
    p["auto"] = bool(p["auto"])
    # v1.18.1: 自動調整のユーザー調整 (範囲は bridge.auto_tuning と同じ)
    try:
        p["auto_bright_offset"] = min(100, max(-50, int(p["auto_bright_offset"])))
    except (TypeError, ValueError):
        p["auto_bright_offset"] = 0
    try:
        p["auto_factor"] = min(2.0, max(0.0, float(p["auto_factor"])))
    except (TypeError, ValueError):
        p["auto_factor"] = 1.0
    for k in bridge.AUTO_TOGGLE_KEYS:
        p[k] = bool(p[k])
    # v1.17: 撮影場所と天気の帯
    p["date_place"] = bool(p["date_place"])
    p["weather"] = bool(p["weather"])
    # v1.21: メッセージボードのマスター
    p["msg_board"] = bool(p["msg_board"])
    # v1.24: 帯を写真に重ねる (土台を予約しない)
    p["band_overlay"] = bool(p["band_overlay"])
    if p["weather_pos"] not in ("bottom", "top"):
        p["weather_pos"] = "bottom"
    if p["weather_bg"] not in ("white", "black"):
        p["weather_bg"] = "white"
    # v1.30: 天気帯の表示バリエーション・帯サイズ・予報の有効期限
    if p["weather_style"] not in ("arrow", "ampm", "hourly",
                                   "weekly"):
        p["weather_style"] = "arrow"
    # v1.30.1: 表示バリエーションの複数選択 (ローテーション)。
    # weather_styles が入力に実在した場合だけ採用し、それ以外は
    # 従来の単一値 weather_style から作る (DEFAULT_PARAMS の既定
    # リストで単一値を覆わないため)。weather_style (単一値) は
    # 互換のため先頭要素と同期させる
    styles = []
    if isinstance(src.get("weather_styles"), list):
        for s in src["weather_styles"]:
            s = str(s)
            if s in ("arrow", "ampm", "hourly", "weekly") \
                    and s not in styles:
                styles.append(s)
    if not styles:
        styles = [p["weather_style"]]
    p["weather_styles"] = styles
    p["weather_style"] = styles[0]
    try:
        p["band_height"] = min(200, max(50, int(p["band_height"])))
    except (TypeError, ValueError):
        p["band_height"] = 100
    try:
        p["weather_valid_hours"] = min(72, max(1,
                                               int(p["weather_valid_hours"])))
    except (TypeError, ValueError):
        p["weather_valid_hours"] = 6
    for k, lo, hi, default in (
            ("weather_lat", -90.0, 90.0, bridge.WEATHER_DEFAULT_LAT),
            ("weather_lon", -180.0, 180.0, bridge.WEATHER_DEFAULT_LON)):
        try:
            p[k] = min(hi, max(lo, float(p[k])))
        except (TypeError, ValueError):
            p[k] = default
    if p["date_pos"] not in bridge.DATE_POSITIONS:
        p["date_pos"] = "bottom_right"
    try:
        p["date_size"] = min(160, max(10, int(p["date_size"])))
    except Exception:
        p["date_size"] = 28
    if p["date_color"] not in bridge.DATE_COLORS:
        p["date_color"] = "white"
    if p["date_outline_color"] not in bridge.DATE_COLORS:
        p["date_outline_color"] = "black"
    try:
        p["date_outline"] = min(12, max(0, int(p["date_outline"])))
    except Exception:
        p["date_outline"] = 2
    panel = src.get("panel", base_cfg.get("panel", "gdep073e01"))
    p["panel"] = panel if panel in bridge.PANELS else "gdep073e01"
    ori = src.get("orientation", base_cfg.get("orientation", "landscape"))
    p["orientation"] = ori if ori in ("landscape", "portrait") else "landscape"
    return p


def load_settings(path: Path) -> dict:
    saved = bridge.load_json_file(path, {})
    if not isinstance(saved, dict):
        return {}
    return {k: saved[k] for k in DEFAULT_PARAMS if k in saved}


def save_settings(path: Path, params: dict):
    clean = {k: params[k] for k in DEFAULT_PARAMS}
    # v1.35 (S5): 原子書き込み + 直前の正常な内容を .bak に残す
    bridge.atomic_write_text(
        path, json.dumps(clean, ensure_ascii=False, indent=1), backup=True)


FW_BOARDS = ("esp32s3", "esp32c6")
FW_MAX_SIZE = 3 * 1024 * 1024  # アプリ領域 3MB
FW_CHUNK_MAX = 256 * 1024      # 分割アップロード1チャンクの最大バイト数 (v1.18.3)
FW_UPLOAD_TTL = 3600           # 分割アップロードの一時データを残す秒数
FW_RELAY_CHUNK = 192 * 1024    # peer へ中継登録するときの1チャンク (v1.23、
                               # ブラウザのローカル登録と同じ大きさ)

# v1.38 (#3): FW 実体の不変名。board+版数+sha256 の純関数なので、
# メタに保存しなくても組み立て直せる。内容が変われば名前も変わる
# ため、長期キャッシュを付けても古い実体が配られることはない。
FW_IMMUTABLE_RE = r"^(esp32s3|esp32c6)-[0-9A-Za-z.+-]+-[0-9a-f]{8}\.bin$"


def fw_immutable_name(board, version, sha256):
    """不変名 <board>-<version>-<sha256先頭8桁>.bin を組み立てる。"""
    return f"{board}-{version}-{str(sha256 or '')[:8]}.bin"


def fw_ver_key(version):
    """ファーム版数の比較キー (v1.54)。'2.82' -> (2, 82) のように
    数字の並びへ分解する。数字が無い版数は空タプル (最も古い)。"""
    import re as _re
    return tuple(int(x) for x in _re.findall(r"\d+", str(version or "")))

# 画面設定の peer 同期 (v1.23) の対象。いずれもデータフォルダに保存され、
# bridge / WebUI が毎サイクル・毎表示で読み直すため、適用は再起動なしで
# 反映される
CONFIG_SYNC_KINDS = ("settings", "presets", "ops", "device_albums",
                     "device_weather", "band_devices", "messages")
CONFIG_SYNC_LABELS = {
    "settings": "調整設定",
    "presets": "プリセット",
    "ops": "運用設定",
    "device_albums": "デバイス別アルバム",
    "device_weather": "デバイス別 天気の地域",
    "band_devices": "デバイス別 帯表示",
    "messages": "メッセージボード",
}
# v1.52: 連携先からの報告がこの秒数を超えて途絶えた後の再接続では、
# 設定同期の競合 (両側変更) の優先を報告側 (途絶中に実際に稼働して
# いた側) へ切り替える。見守りの途絶判定 (5分) と同じ基準。
PEER_RECONNECT_GAP_SEC = 300
# v1.52: 設定が上書きされる直前の自動控え (種類ごとの保持件数)。
# 控えはデータフォルダの config_backups/ に置く。
CONFIG_BACKUP_KEEP = 10


def _ver_tuple(v):
    out = []
    for part in str(v).split("."):
        try:
            out.append(int(part))
        except ValueError:
            out.append(0)
    return tuple(out + [0] * (3 - len(out)))


def device_parts(entry: str):
    """デバイスエントリ 'URL|パネル' -> (URL, パネル)。サフィックス省略時は
    gdep073e01 (bridge.py / run_addon.py の esp32 エントリと同じ規則)。"""
    if "|" in entry:
        url, panel = entry.rsplit("|", 1)
        if panel in bridge.PANELS:
            return url, panel
    return entry, "gdep073e01"


_DEVLOG_ID_CHARS = frozenset(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-")


def _valid_devlog_device_id(device_id) -> bool:
    """端末ログの保存パス (devlog/<device_id>.log) に使う device_id の
    検証 (v1.38.3)。パス区切りや親参照で devlog フォルダの外へ出る
    形は許可しない。"""
    if not isinstance(device_id, str) or not device_id:
        return False
    if len(device_id) > 64 or ".." in device_id:
        return False
    return all(c in _DEVLOG_ID_CHARS for c in device_id)


class AdjustUI:
    def __init__(self, album_urls, settings_path, base_cfg, devices=(), token="",
                 presets_path=None, env_file=None, peer_url="", peer_token="",
                 ha_url="", peer_auth_header="", peer_inbox=False,
                 discord_webhook=""):
        self.album_urls = album_urls
        self.settings_path = Path(settings_path)
        self.presets_path = (Path(presets_path) if presets_path
                             else self.settings_path.with_name("presets.json"))
        self.base_cfg = base_cfg or {}
        self.devices = list(devices)
        self.token = token
        # HA のリンク先 (v1.25、単体版のみ。メイン画面下部の相互リンク用。
        # .env の HA_URL から来る。未設定ならリンクを出さない)
        self.ha_url = (ha_url or "").rstrip("/")
        # デバイス登録 (v1.25): bridge.py が毎サイクル読む devices.json
        self.devices_reg_path = (self.settings_path.parent
                                 / bridge.DEVICES_NAME)
        # リモート管理 (v1.15): 連携先 (Altare等) の調整WebUI。中継時の認証は
        # peer_token、未設定なら自分の APIトークン (bridge.py と同じ規則)
        self.peer_url = (peer_url or "").rstrip("/")
        self.peer_token = peer_token or ""
        # v1.40.12: 連携先が HA Ingress 経由のときに必要な追加ヘッダ
        # ("Authorization: Bearer ..." 等。"Name: Value" 形式で1つ)
        self.peer_extra_headers = bridge.peer_extra_headers(peer_auth_header)
        # v1.41: 報告+キュー方式 (宅内で閉じる連携)。peer_inbox=True の
        # サーバーは、連携先からの報告 (POST /api/peer/report) を
        # peer_report.json に保存し、リモート画面の操作は直接中継せず
        # peer_queue.json のキューへ入れる。連携先は報告への応答で
        # キューを受け取り、自分の中で実行して次回報告で結果を返す。
        # 接続はすべて連携先→こちら向きで完結する。
        self.peer_inbox = bool(peer_inbox)
        self.peer_report_path = (self.settings_path.parent
                                 / "peer_report.json")
        self.peer_queue_path = (self.settings_path.parent
                                / "peer_queue.json")
        self._peer_lock = threading.Lock()
        # v1.42: 障害通知 (Discord Webhook) と主系/待機系の役割ファイル。
        # 役割ファイルは配信サイクル (bridge) が毎回読み、standby の間は
        # 配信を休止する。書き手は報告スレッド (start_peer_reporter)。
        self.discord_webhook = (discord_webhook or "").strip()
        self.peer_role_path = (self.settings_path.parent
                               / "peer_role.json")
        # v1.43: 設定の自動同期の収束状態 (種類ごとの最終一致ハッシュ)
        self.peer_sync_path = (self.settings_path.parent
                               / "peer_sync.json")

        self.state_path = self.settings_path.parent / "seen.json"
        # 運用設定 (v1.16): bridge.py が毎サイクル読む ops_settings.json
        self.ops_path = self.settings_path.parent / "ops_settings.json"
        # デバイス別アルバム (v1.17): bridge.py が毎サイクル読む
        self.dev_albums_path = (self.settings_path.parent
                                / bridge.DEVICE_ALBUMS_NAME)
        # 撮影場所の逆ジオコーディングと天気予報のキャッシュ (v1.17)
        self.geo_cache_path = self.settings_path.parent / "geocode_cache.json"
        self.wx_cache_path = self.settings_path.parent / "weather_cache.json"
        # デバイス別の天気の地域 (v1.18): bridge.py が毎サイクル読む
        self.dev_weather_path = (self.settings_path.parent
                                 / bridge.DEVICE_WEATHER_NAME)
        # メッセージボード (v1.21): bridge.py が毎サイクル読む
        self.messages_path = (self.settings_path.parent
                              / bridge.MESSAGES_NAME)
        # 端末ごとの帯表示 ON/OFF (v1.22): bridge.py が毎サイクル読む
        self.band_devices_path = (self.settings_path.parent
                                  / bridge.BAND_DEVICES_NAME)
        # デバイス別 表示設定 (v1.32、⑦⑧): bridge.py が毎サイクル読む。
        # ハートビート取り込み (bridge.apply_heartbeat_srv) も同じ
        # ファイルを読み書きする
        self.dev_settings_path = (self.settings_path.parent
                                  / bridge.DEVICE_SETTINGS_NAME)
        self.loc_cache_path = (self.settings_path.parent
                               / bridge.WEATHER_LOC_CACHE_NAME)
        self.feed_devices_path = (self.settings_path.parent
                                  / bridge.FEED_DEVICES_NAME)
        self.app_dir = Path(__file__).resolve().parent
        self.fw_dir = self.settings_path.parent / "firmware"
        # スプール (pull用に変換済みbinが置かれる場所) は設定ファイルと同階層。
        # run_addon / run_standalone どちらもこの配置になっている。
        self.spool_dir = self.settings_path.parent / "spool"
        self.hb_path = self.settings_path.parent / "heartbeats.json"
        # 通信履歴 (v1.44): 端末との通信イベントの記録先
        self.comms_path = self.settings_path.parent / bridge.COMMS_NAME
        # セルフ更新 (v1.55): 直近のセルフ更新結果。再起動 (コンテナ
        # 差し替え) をまたいで次回報告に載せるためファイルに残す
        self.self_update_path = (self.settings_path.parent
                                 / "self_update.json")
        # 遠隔設定配信 (v1.29): フィードサーバーと共有する device_configs.json
        self.devcfg_path = (self.settings_path.parent
                            / bridge.DEVCFG_NAME)
        self.fav_path = self.settings_path.parent / "favorites.json"
        # 端末ログ受け口 (v1.38.3): devlog/<device_id>.log に本文、
        # devlog/<device_id>.json に世代メタを置く
        self.devlog_dir = self.settings_path.parent / "devlog"
        self._devlog_lock = threading.Lock()
        self.peer_path = self.settings_path.parent / "peer_seen.json"
        self.env_file = Path(env_file) if env_file else None
        self._items = None
        self._items_ts = 0.0
        self._img_cache = {}
        self._upload = None
        # プレビュー配信 (v1.18.3): 最後にプレビュー生成に使った画像と
        # その取得時刻。配信時はこの画像そのものを変換し直す
        self._preview_img = None
        self._preview_ts = 0
        self._lock = threading.Lock()

    def _write_peer_role(self, role):
        try:
            bridge.atomic_write_text(
                self.peer_role_path,
                json.dumps({"role": role, "updated_at": time.time()},
                           ensure_ascii=False))
        except Exception:
            pass

    def album_items(self):
        """プレビュー候補 (動画を除く)。配信側と同じ
        bridge.device_album_items で集めるので、共有アルバムでも
        フォルダでも同じ並び・同じ w/h が得られる。
        戻り値: [(photo_id, kind, ref, ts_ms, w, h), ...] (10分キャッシュ)"""
        with self._lock:
            if self._items is not None and time.time() - self._items_ts < 600:
                return self._items
            items = []
            try:
                for pid, kind, ref, ts, w, h, is_video in \
                        bridge.device_album_items(self.album_urls):
                    if not is_video:
                        items.append((pid, kind, ref, ts, w, h))
            except Exception as e:
                print(f"[adjust-ui] album fetch failed: {e}", flush=True)
            self._items, self._items_ts = items, time.time()
            return items

    def sample_image(self, source: str):
        """プレビュー用画像と、その撮影時刻 (ms) を返す (撮影日焼き込み用)。
        候補の絞り込みは配信側と揃える: aspect (運用設定 > 基本設定) が
        all 以外なら、その向きの写真だけから選ぶ (v1.20 で修正。
        以前は aspect を見ずに最新/ランダムで選んでいた)。"""
        if source == "same":
            # 再変換 (v1.32、④): 前回のプレビュー生成に使った画像その
            # ものを返す。まだプレビューが無ければ最新で代替する
            if self._preview_img is not None:
                return self._preview_img, self._preview_ts
            source = "latest"
        if source == "upload":
            if self._upload is None:
                raise ValueError("画像がアップロードされていません")
            return self._upload, 0
        items = self.album_items()
        if not items:
            raise ValueError("アルバムに写真がありません")
        aspect = self._cycle_cfg()["aspect"]
        if aspect != "all":
            def _ok(it):
                w, h = it[4], it[5]
                if not w or not h or w == h:
                    return True  # 配信側と同じ (不明・正方形は両方に含む)
                return h > w if aspect == "portrait" else w > h
            items = [it for it in items if _ok(it)]
            if not items:
                raise ValueError(
                    "指定の向き ("
                    + ("縦長" if aspect == "portrait" else "横長")
                    + ") の写真がアルバムにありません")
        pid, _kind, ref, ts, _w, _h = (
            max(items, key=lambda x: x[3]) if source == "latest"
            else random.choice(items))
        if pid not in self._img_cache:
            if str(ref).startswith("http"):
                # v1.46: 写真は原寸 (=d) を取得する。リサイズ版
                # (=w1600) は Google 側で EXIF が剥がされ、撮影日時・
                # GPS が読めず「場所なし」になっていた (配信側は
                # v1.33 で原寸化済み。プレビュー側が未対応だった)。
                # 動画ポスターは原寸が動画本体になるため従来どおり。
                img = None
                if _kind == "image":
                    try:
                        raw = requests.get(ref + "=d", timeout=60).content
                        img = Image.open(io.BytesIO(raw))
                    except Exception:
                        img = None
                if img is None:
                    raw = requests.get(ref + "=w1600", timeout=30).content
                    img = Image.open(io.BytesIO(raw))
            else:
                img = Image.open(ref)
            self._img_cache[pid] = img.convert("RGB")
            if len(self._img_cache) > 4:
                self._img_cache.pop(next(iter(self._img_cache)))
        return self._img_cache[pid], ts

    def set_upload(self, b64: str):
        raw = base64.b64decode(b64)
        self._upload = Image.open(io.BytesIO(raw)).convert("RGB")

    # ---------- お気に入り (プリセット) ----------
    # 既定 (adjust.json) とは別ファイルに保存する。「既定に保存」や通常の
    # 調整操作では一切触らず、変更は明示的な save/delete のときだけ。
    def presets_load(self) -> dict:
        try:
            data = json.loads(bridge.read_text_with_fallback(self.presets_path))
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def presets_save(self, name, params) -> dict:
        name = str(name or "").strip()[:50]
        if not name:
            raise ValueError("名前を入力してください")
        presets = self.presets_load()
        presets[name] = sanitize(params, self.base_cfg)
        bridge.atomic_write_text(
            self.presets_path,
            json.dumps(presets, ensure_ascii=False, indent=1))
        return presets

    def presets_delete(self, name) -> dict:
        presets = self.presets_load()
        presets.pop(str(name or ""), None)
        bridge.atomic_write_text(
            self.presets_path,
            json.dumps(presets, ensure_ascii=False, indent=1))
        return presets

    # ---------- ファームウェアレジストリ ----------
    def fw_meta(self, board):
        f = self.fw_dir / f"{board}.json"
        if board not in FW_BOARDS or not f.exists():
            return None
        try:
            meta = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            return None
        # v1.35 (S6): 端末が取得するマニフェストには必ず sha256 を
        # 含める。旧版で登録されたメタに無い場合は .bin から計算して
        # 補う (端末側の改ざん検知用)。
        if isinstance(meta, dict) and not meta.get("sha256"):
            binf = self.fw_dir / f"{board}.bin"
            if binf.is_file():
                meta["sha256"] = hashlib.sha256(
                    binf.read_bytes()).hexdigest()
        # v1.36.3 (F2): 端末はマニフェストの board で署名の照合文を
        # 再構成しボード一致も確認する。v1.36.2 以前の登録メタには
        # board が無いため、ファイル名の board で補って返す
        # (ファイル自体は書き換えない)。
        if isinstance(meta, dict) and not meta.get("board"):
            meta["board"] = board
        # v1.38 (#3): 不変名の実体があれば file として案内する。
        # 旧登録 (不変名ファイルが無い) では付けない (端末は
        # 従来経路 <board>.bin?v=<版数> に落ちる)。
        if isinstance(meta, dict) and meta.get("version") \
                and meta.get("sha256"):
            fname = fw_immutable_name(board, str(meta["version"]),
                                      str(meta["sha256"]))
            if (self.fw_dir / fname).is_file():
                meta["file"] = fname
        return meta

    def fw_list(self):
        return {b: self.fw_meta(b) for b in FW_BOARDS}

    def fw_sync_status(self):
        """ファーム同期の評価に使う自側の登録状況 (v1.54)。
        {board: {"version", "sha256", "size"} | None}。bin 実体が
        無い登録は同期の対象にできないため None として扱う。"""
        out = {}
        for b in FW_BOARDS:
            m = self.fw_meta(b)
            if isinstance(m, dict) and m.get("version") \
                    and self.fw_bin(b) is not None:
                try:
                    size = int(m.get("size") or 0)
                except Exception:
                    size = 0
                out[b] = {"version": str(m.get("version")),
                          "sha256": str(m.get("sha256") or ""),
                          "size": size}
            else:
                out[b] = None
        return out

    def fw_save_bytes(self, board, version, raw, sig=None):
        from datetime import datetime, timedelta, timezone
        if board not in FW_BOARDS:
            raise ValueError("unknown board")
        if not version or not str(version).strip():
            raise ValueError("バージョンを入力してください")
        if not raw or len(raw) > FW_MAX_SIZE:
            raise ValueError(f"サイズが不正です ({len(raw)} bytes, 上限 {FW_MAX_SIZE})")
        sha = hashlib.sha256(raw).hexdigest()
        # v1.36 (S2): 署名付きマニフェスト必須。bin の size/sha256 と
        # 版数・ボードに対する発行者署名を検証し、通らない登録は
        # 拒否する (未署名のファームは登録できない)。
        if not bridge.verify_release_sig(
                "esp32-firmware",
                {"version": str(version).strip(), "board": board,
                 "size": len(raw), "sha256": sha},
                sig):
            raise ValueError(
                "署名の検証に失敗しました。署名付きマニフェスト "
                "(sign_firmware.py の出力) が必要です")
        self.fw_dir.mkdir(parents=True, exist_ok=True)
        # v1.38 (#3): 実体は不変名でも書く。同 board の古い不変名は
        # 掃除して最新1世代だけ残す。従来名 <board>.bin は互換
        # エイリアスとして同じ内容を書く (旧ファーム・未更新の
        # 端末が従来 URL で取得できるように)。
        iname = fw_immutable_name(board, str(version).strip(), sha)
        for old in self.fw_dir.glob(f"{board}-*-*.bin"):
            if old.name != iname:
                try:
                    old.unlink()
                except OSError:
                    pass
        (self.fw_dir / iname).write_bytes(raw)
        (self.fw_dir / f"{board}.bin").write_bytes(raw)
        meta = {"version": str(version).strip(), "board": board,
                "size": len(raw),
                "md5": hashlib.md5(raw).hexdigest(),
                "sha256": sha,
                "sig": str(sig),
                # v1.33: 登録日時はプロセスの TZ に依らず JST で記録する
                "uploaded": datetime.now(
                    timezone(timedelta(hours=9))).strftime("%Y-%m-%d %H:%M")}
        bridge.atomic_write_text(
            self.fw_dir / f"{board}.json",
            json.dumps(meta, ensure_ascii=False, indent=1))
        return meta

    def fw_save(self, board, version, b64, sig=None):
        return self.fw_save_bytes(board, version,
                                  base64.b64decode(b64), sig)

    # ---------- ファームウェア分割アップロード (v1.18.3) ----------
    # HA Ingress 経由では大きな単発 POST の応答が空で返る事象があったため、
    # ブラウザ側で bin を小さなチャンクに分けて1つずつ送る。サーバーは
    # 一時フォルダ (fw_dir/.uploads/<upload_id>/) に集め、全チャンクが
    # 揃った時点で組み立てて fw_save_bytes で登録する。同じチャンクの
    # 再送は上書き (冪等) なので、途中失敗時は最初からやり直せる。
    def _fw_upload_dir(self, upload_id):
        import re as _re
        if not _re.fullmatch(r"[A-Za-z0-9_\-]{8,64}", str(upload_id or "")):
            raise ValueError("upload_id が不正です")
        return self.fw_dir / ".uploads" / str(upload_id)

    def _fw_upload_cleanup(self):
        """期限切れの分割アップロード一時フォルダを掃除する (ついで掃除)。"""
        root = self.fw_dir / ".uploads"
        if not root.is_dir():
            return
        now = time.time()
        for d in root.iterdir():
            try:
                if d.is_dir() and now - d.stat().st_mtime > FW_UPLOAD_TTL:
                    for f in d.iterdir():
                        f.unlink()
                    d.rmdir()
            except Exception:
                pass

    def fw_upload_chunk(self, req):
        import shutil
        board = str(req.get("board") or "")
        version = str(req.get("version") or "")
        if board not in FW_BOARDS:
            raise ValueError("unknown board")
        if not version.strip():
            raise ValueError("バージョンを入力してください")
        try:
            index = int(req.get("index"))
            total = int(req.get("total"))
            size = int(req.get("size"))
        except (TypeError, ValueError):
            raise ValueError("index / total / size が不正です")
        if not (1 <= total <= 256) or not (0 <= index < total):
            raise ValueError("チャンク番号が不正です")
        if not (0 < size <= FW_MAX_SIZE):
            raise ValueError(f"サイズが不正です ({size} bytes, 上限 {FW_MAX_SIZE})")
        try:
            raw = base64.b64decode(req.get("data") or "", validate=True)
        except Exception:
            raise ValueError("チャンクの base64 が不正です")
        if not raw or len(raw) > FW_CHUNK_MAX:
            raise ValueError(f"チャンクが大きすぎます ({len(raw)} bytes, "
                             f"上限 {FW_CHUNK_MAX})")
        self._fw_upload_cleanup()
        d = self._fw_upload_dir(req.get("upload_id"))
        d.mkdir(parents=True, exist_ok=True)
        meta_f = d / "meta.json"
        # v1.36 (S2): 署名もアップロード単位で固定し、組み立て時に
        # fw_save_bytes で検証する
        want = {"board": board, "version": version.strip(),
                "total": total, "size": size,
                "sig": str(req.get("sig") or "")}
        if meta_f.exists():
            try:
                have = json.loads(meta_f.read_text(encoding="utf-8"))
            except Exception:
                have = None
            if have != want:
                raise ValueError("同じ upload_id で内容の違うアップロードです")
        else:
            meta_f.write_text(json.dumps(want), encoding="utf-8")
        part = d / f"{index:04d}.part"
        tmp = d / f"{index:04d}.tmp"
        tmp.write_bytes(raw)
        tmp.replace(part)
        present = sorted(int(f.name.split(".")[0])
                         for f in d.glob("*.part"))
        if len(present) < total:
            return {"ok": True, "complete": False,
                    "received": len(present), "total": total}
        missing = [i for i in range(total) if i not in present]
        if missing:
            return {"ok": True, "complete": False,
                    "received": len(present), "total": total,
                    "missing": missing}
        blob = b"".join((d / f"{i:04d}.part").read_bytes()
                        for i in range(total))
        shutil.rmtree(d, ignore_errors=True)
        if len(blob) != size:
            raise ValueError(f"組み立て後のサイズが一致しません "
                             f"({len(blob)} != {size})")
        meta = self.fw_save_bytes(board, version, blob,
                                  want.get("sig") or None)
        return {"ok": True, "complete": True, "received": total,
                "total": total, "meta": meta}

    def fw_delete(self, board):
        if board not in FW_BOARDS:
            raise ValueError("unknown board")
        for suf in (".bin", ".json"):
            f = self.fw_dir / f"{board}{suf}"
            if f.exists():
                f.unlink()
        # v1.38 (#3): 不変名の実体も消す
        for f in self.fw_dir.glob(f"{board}-*-*.bin"):
            try:
                f.unlink()
            except OSError:
                pass

    def fw_bin(self, board):
        f = self.fw_dir / f"{board}.bin"
        if board not in FW_BOARDS or not f.exists():
            return None
        return f.read_bytes()

    def fw_bin_named(self, name):
        """v1.38 (#3): 不変名の実体を返す。名前が不変名パターンに
        一致し、fw_dir 直下に存在するときだけ返す (パストラバーサル
        はパターン照合で防ぐ)。"""
        import re as _re
        if not _re.fullmatch(FW_IMMUTABLE_RE, str(name or "")):
            return None
        f = self.fw_dir / str(name)
        if not f.is_file():
            return None
        return f.read_bytes()

    # ---------- デバイス状態と「今すぐ送信」 ----------
    def devices_status(self):
        import requests as _rq
        out = []
        headers = {"X-API-Token": self.token} if self.token else {}
        reg = self.fw_list()
        for entry in self.all_devices():
            url, panel = device_parts(entry)
            info = {"url": url, "panel": panel, "label": self.device_label(entry),
                    "ok": False, "fw": None, "board": None,
                    "ota_last": None, "registered": None, "update_available": False,
                    "ota_active": False, "ota_progress": None}
            try:
                r = _rq.get(url.rstrip("/") + "/api/status", headers=headers, timeout=8)
                if r.status_code == 200:
                    j = r.json()
                    info.update(ok=True, fw=j.get("fw"), board=j.get("board"),
                                ota_last=j.get("ota_last"),
                                ota_active=bool(j.get("ota_active")),
                                ota_progress=j.get("ota_progress"))
                    meta = reg.get(info["board"] or "")
                    if meta:
                        info["registered"] = meta["version"]
                        if info["fw"]:
                            info["update_available"] = _ver_tuple(meta["version"]) > _ver_tuple(info["fw"])
                else:
                    info["error"] = f"HTTP {r.status_code}"
            except Exception as e:
                info["error"] = str(e)[:80]
            out.append(info)
        return out

    def device_send(self, url):
        """本体の /ota_check を叩いて即時更新確認させる (ファーム v2.7以降)。"""
        import requests as _rq
        if url not in [device_parts(e)[0] for e in self.all_devices()]:
            raise ValueError("unknown device")
        headers = {"X-API-Token": self.token} if self.token else {}
        try:
            r = _rq.post(url.rstrip("/") + "/ota_check", headers=headers, timeout=15)
        except Exception as e:
            return {"ok": False, "detail": f"到達できません: {str(e)[:80]}"}
        if r.status_code == 200:
            return {"ok": True, "detail": "本体が更新確認を開始しました (ダウンロードと再起動に数分かかります)"}
        if r.status_code == 404:
            return {"ok": False, "detail": "本体のファームウェアが古いため未対応です (USBかWeb OTAで更新してから使えます)"}
        if r.status_code in (401, 403):
            return {"ok": False, "detail": "本体が認証を拒否しました (トークン不一致)"}
        return {"ok": False, "detail": f"HTTP {r.status_code}"}

    # ---------- 指定画像の送信 (v1.11) ----------
    def send_devices(self):
        return [{"entry": e, "url": device_parts(e)[0],
                 "panel": device_parts(e)[1], "label": self.device_label(e)}
                for e in self.all_devices()]

    def spool_photos(self):
        """スプール内の変換済み写真を写真キー単位にまとめて返す (新しい順)。"""
        favs = self.favorites_current()  # v1.33: 旧名のお気に入りも読み替える
        out = {}
        if self.spool_dir.is_dir():
            for f in self.spool_dir.glob("*.bin"):
                for panel, suf in bridge.PANEL_SUFFIX.items():
                    tail = f"_{suf}.bin"
                    if f.name.endswith(tail):
                        label = f.name[: -len(tail)]
                        e = out.setdefault(label, {"label": label, "panels": [],
                                                   "preview": None, "mtime": 0,
                                                   "files": []})
                        e["panels"].append(panel)
                        e["files"].append(f.name)
                        if f.name in favs:
                            e["favorite"] = True
                        e["mtime"] = max(e["mtime"], f.stat().st_mtime)
                        pv = self.spool_dir / f"{label}_{suf}_preview.png"
                        # v1.38.1: 中身の無いプレビュー (0 バイト) は
                        # 表示対象にしない。メモリ保持分は対象。
                        if (pv.is_file() and pv.stat().st_size > 0) \
                                or bridge.mem_blob_exists(pv):
                            e["preview"] = pv.name
                        break
        for e in out.values():
            e.setdefault("favorite", False)
        return sorted(out.values(), key=lambda e: -e["mtime"])

    def spool_preview_bytes(self, name):
        """スプールプレビューのバイト列を返す (v1.38.1)。
        ディスク直接読みではなくフォールバック経由 (メモリ保持分も
        対象) で取得する。得られない場合は対応する .bin から
        プレビューを再生成して保存し、それを返す (自己修復)。
        どれも駄目なら None (呼び出し側で 404)。"""
        if "/" in name or "\\" in name \
                or not name.endswith("_preview.png"):
            return None
        target = self.spool_dir / name
        body = bridge.fetch_bytes_with_fallback(target)
        if body:
            return body
        # 自己修復: 対応する .bin からプレビューを再生成する。
        # パネル種別はファイル名のサフィックス (PANEL_SUFFIX の
        # 逆引き) から決める。デバイス別変種 (_dv<6字>) の
        # プレビューも基礎パネルで判定する。
        bin_name = name[: -len("_preview.png")] + ".bin"
        panel = None
        for p, suf in bridge.PANEL_SUFFIX.items():
            if bin_name.endswith(f"_{suf}.bin") \
                    or f"_{suf}_dv" in bin_name:
                panel = p
                break
        if panel is None:
            return None
        data = bridge.fetch_bytes_with_fallback(
            self.spool_dir / bin_name)
        if not data:
            return None
        bridge.store_preview_with_fallback(target, data, panel)
        return bridge.fetch_bytes_with_fallback(target) or None

    # ---------- スプール管理 (v1.16、削除・初期化) ----------
    @staticmethod
    def _spool_label_clean(label):
        label = str(label or "").strip()
        if not label or "/" in label or "\\" in label or ".." in label:
            raise ValueError(f"写真の指定が不正です: {label}")
        return label

    def _spool_paths_for(self, label):
        """ラベルに属する bin とプレビューの実在パスを返す。"""
        paths = []
        for suf in bridge.PANEL_SUFFIX.values():
            for name in (f"{label}_{suf}.bin", f"{label}_{suf}_preview.png"):
                p = self.spool_dir / name
                if p.is_file():
                    paths.append(p)
        return paths

    def spool_delete(self, labels):
        """選んだ写真をスプールから削除する。bin・プレビュー・プル用 ack
        待ち帳簿 (フック経由) を消す。seen.json は変更しないため、配信済みの
        写真が通常サイクルで再送されることはない。お気に入りの写真は黙って
        消さず、スキップして結果に明示する。"""
        favs = self.favorites_current()  # v1.33: 旧名のお気に入りも読み替える
        results = []
        for raw in labels or []:
            try:
                label = self._spool_label_clean(raw)
            except ValueError as e:
                results.append({"label": str(raw), "ok": False,
                                "detail": str(e)})
                continue
            paths = self._spool_paths_for(label)
            bins = [p for p in paths if p.suffix == ".bin"]
            if not bins:
                results.append({"label": label, "ok": False,
                                "detail": "スプールにありません"})
                continue
            if any(p.name in favs for p in bins):
                results.append({"label": label, "ok": False,
                                "detail": "お気に入りのため削除しませんでした"
                                          " (先に★を外してください)"})
                continue
            names = [p.name for p in paths]
            for p in paths:
                try:
                    p.unlink()
                except Exception:
                    pass
            for hook in SPOOL_DELETE_HOOKS:
                try:
                    hook(names)
                except Exception:
                    pass
            results.append({"label": label, "ok": True,
                            "detail": f"{len(bins)} ファイルを削除しました"})
        return {"results": results}

    def spool_clear(self):
        """スプールを初期化する (全削除)。お気に入りは保護のため残し、
        残した件数を結果に明示する。seen.json は変更しない。"""
        labels = [e["label"] for e in self.spool_photos()]
        out = self.spool_delete(labels)
        deleted = sum(1 for r in out["results"] if r["ok"])
        skipped = [r["label"] for r in out["results"] if not r["ok"]]
        out["deleted"] = deleted
        out["skipped"] = skipped
        return out

    def _push_token(self, key):
        """宛先へ送るトークン (v1.38、#6 段階C)。PUSH_DEVICE_TOKEN
        =derived のとき、device_id が引ける宛先には導出トークンを
        使い、それ以外は従来どおりマスター (self.token)。"""
        if not bridge.push_uses_derived():
            return self.token
        try:
            did = bridge.resolve_device_id(
                key, self.heartbeat_list(), self.devices_reg_load(),
                self.all_devices())
            if did:
                dt = bridge.device_token(self.token, did)
                if dt:
                    return dt
        except Exception:
            pass
        return self.token

    def _push_name(self, entry, url, panel, stem):
        """WebUI Push の送信ファイル名 (v1.40.9)。通常サイクルと同じ
        命名規則 (幹 + パネル接尾辞 + 端末変種) にそろえる。従来は名前を
        渡さず、端末にミリ秒 epoch 名 (<ms>.bin) で保存されていた。"""
        did = ""
        try:
            did = bridge.device_id_for_entry(
                entry, url, self.devices_reg_load(), self.heartbeat_list())
        except Exception:
            did = ""
        return bridge.push_name_for(stem, panel, did)

    def _push_one(self, url, data, name="", entry=None):
        """1枚だけ /upload する。本体は単一ファイルのアップロードで即表示する
        仕様 (複数同時だと保存のみ)。C6 には /api/draw が無いので常にこの経路。
        name を渡すとそのファイル名で保存される (v1.40.9)。
        v1.44: entry を渡すと通信履歴へ記録する。"""
        try:
            code = bridge.push_to_esp32(url, data, direct=False, token=self._push_token(url),
                                         name=name)
            out = {"ok": True, "detail": f"送信しました (HTTP {code})。本体に表示されます"}
        except Exception as e:
            out = {"ok": False, "detail": f"送信失敗: {str(e)[:100]}"}
        if entry:
            try:
                label = self.device_label(entry)
            except Exception:
                label = entry
            self.comms_record(label, "push", out["ok"],
                              (name + " " if name else "") + out["detail"])
        return out

    def _resolve_targets(self, entries):
        """送信先エントリの検証。登録済みデバイスだけを許可する。"""
        if not entries:
            raise ValueError("送信先が選択されていません")
        targets = []
        known = self.all_devices()
        for e in entries:
            if e not in known:
                raise ValueError(f"未登録の送信先です: {e}")
            targets.append((e, *device_parts(e)))
        return targets

    def send_photo(self, label, entries):
        """スプールの変換済み写真を、選んだ端末だけへ送る。写真は
        帯なしのまま送り、帯は帯ファイルで別に送る (v1.22)。"""
        if not label or "/" in label or "\\" in label or ".." in label:
            raise ValueError("写真の指定が不正です")
        p = sanitize(load_settings(self.settings_path), self.base_cfg)
        results = []
        for entry, url, panel in self._resolve_targets(entries):
            f = self.spool_dir / f"{label}_{bridge.PANEL_SUFFIX[panel]}.bin"
            # v1.37: ディスクに書けずメモリ保持中の生成物も対象にする
            data = bridge.fetch_bytes_with_fallback(f)
            if data is None:
                results.append({"device": entry, "ok": False,
                                "detail": f"{panel} 用の変換データがスプールにありません"})
                continue
            r = self._push_one(url, self._patch_weather(
                data, panel, p, entry=entry),
                name=self._push_name(entry, url, panel, label), entry=entry)
            if r["ok"]:
                extra = self._send_weather_file(entry, p)
                if extra:
                    r = {**r, "detail": r["detail"] + extra}
            results.append({"device": entry, **r})
        return results

    def send_upload(self, b64, entries, rotation):
        """アップロード画像を対象パネル向けに変換して送る。rotation=True なら
        スプールにも追加し、以降のローテーション (pullフィード/指定送信候補)
        に混ぜる。"""
        targets = self._resolve_targets(entries)
        raw = base64.b64decode(b64)
        img0 = Image.open(io.BytesIO(raw))
        p = self._preview_params(load_settings(self.settings_path))
        rotate = self._cycle_cfg()["portrait_rotate"]
        stamp = bridge.build_stamp_text(img0, 0, p, self.geo_cache_path)
        img = img0.convert("RGB")
        panels_needed = sorted({panel for _e, _u, panel in targets})
        # datas は基礎データ (帯は土台のみ)。スプールにはこのまま
        # 保存し、帯は帯ファイルで別に送る (v1.22)
        datas = {panel: bridge.convert_to_bin(
            img, fit=p["fit"], orientation=p["orientation"],
            portrait_rotate=rotate, panel=panel, adj=p, stamp_text=stamp)
            for panel in panels_needed}
        # v1.40.9: ラベルは送信前に確定し、端末側の保存名にも使う
        label = "up" + time.strftime("%Y%m%d%H%M%S")
        results = []
        for entry, url, panel in targets:
            r = self._push_one(url, self._patch_weather(
                datas[panel], panel, p, entry=entry),
                name=self._push_name(entry, url, panel, label), entry=entry)
            if r["ok"]:
                extra = self._send_weather_file(entry, p)
                if extra:
                    r = {**r, "detail": r["detail"] + extra}
            results.append({"device": entry, **r})
        spooled = None
        if rotation:
            self.spool_dir.mkdir(parents=True, exist_ok=True)
            for panel in bridge.PANELS:
                data = datas.get(panel) or bridge.convert_to_bin(
                    img, fit=p["fit"], orientation=p["orientation"],
                    portrait_rotate=rotate, panel=panel, adj=p, stamp_text=stamp)
                fname = f"{label}_{bridge.PANEL_SUFFIX[panel]}"
                # v1.37: 書けなければメモリ保持 (フィードはメモリから配信)
                bridge.store_bytes_with_fallback(
                    self.spool_dir / f"{fname}.bin", data)
                # v1.38.1: プレビューもフォールバック経由で保存
                bridge.store_preview_with_fallback(
                    self.spool_dir / f"{fname}_preview.png", data, panel)
            spooled = label
        return {"results": results, "spooled": spooled}

    # ---------- 端末ログ受け口 (v1.38.3) ----------
    DEVLOG_MAX_BYTES = 512 * 1024  # 端末あたりの保持上限 (末尾保持)

    def _devlog_paths(self, device_id):
        return (self.devlog_dir / f"{device_id}.log",
                self.devlog_dir / f"{device_id}.json")

    def devlog_upload(self, device_id, gen, offset, body):
        """端末ログの差分を受けて末尾へ追記する。戻り値は
        (HTTP ステータス, 応答 dict)。FW v2.71 との契約:
        - gen が保存中の世代と違えば、保持ログを空にリセットして
          世代を更新し、offset 0 から受ける。
        - offset が現在の保持バイト数と一致しなければ本文は保存
          せず、409 で {"stored": 現在のバイト数} を返す (端末は
          stored に合わせて再送する)。
        - 一致すれば追記し、200 で {"stored": 新しいバイト数}。
        - 保持は最大 DEVLOG_MAX_BYTES。追記で超える分は先頭から
          切り落として末尾を保持する。切り落としが起きると stored
          は端末側の絶対位置とずれるため、次回送信は offset 不一致
          (409) になり、端末は stored へ再同期して自己回復する。
        保存は bridge のフォールバック経由 (書けない環境では
        メモリ保持) に乗せる。"""
        log_path, meta_path = self._devlog_paths(device_id)
        with self._devlog_lock:
            meta = bridge.load_json_file(meta_path, {})
            cur_gen = meta.get("gen") if isinstance(meta, dict) else None
            if cur_gen != gen:
                bridge.store_bytes_with_fallback(log_path, b"")
                bridge.atomic_write_text(
                    meta_path, json.dumps({"gen": gen}))
            cur = bridge.fetch_bytes_with_fallback(log_path) or b""
            if offset != len(cur):
                return 409, {"stored": len(cur)}
            new = cur + body
            if len(new) > self.DEVLOG_MAX_BYTES:
                new = new[-self.DEVLOG_MAX_BYTES:]
            bridge.store_bytes_with_fallback(log_path, new)
            return 200, {"stored": len(new)}

    def devlog_fetch(self, device_id):
        """保持中の端末ログ本文 (bytes) を返す。保持が無ければ None。"""
        log_path, _meta_path = self._devlog_paths(device_id)
        return bridge.fetch_bytes_with_fallback(log_path)

    # ---------- ハートビート受け口 (v1.11) ----------
    HB_STALE_SEC = 75 * 60  # 間隔30分の2.5倍。これを超えたら「途絶」扱い

    def _hb_load(self):
        d = bridge.load_json_file(self.hb_path, {})
        return d if isinstance(d, dict) else {}

    def heartbeat_record(self, name, payload, ip):
        with self._lock:
            data = self._hb_load()
            data[name] = {"received_at": time.time(), "ip": ip,
                          "data": payload if isinstance(payload, dict) else {}}
            # v1.35 (S5): 原子書き込み + 直前の正常な内容を .bak に残す
            bridge.atomic_write_text(
                self.hb_path, json.dumps(data, ensure_ascii=False),
                backup=True)
        # v1.44: 通信履歴にも残す
        fw = payload.get("fw", "") if isinstance(payload, dict) else ""
        self.comms_record(name, "heartbeat", True,
                          f"FW {fw}" if fw else "")

    def heartbeat_delete(self, name):
        """ハートビート受信記録を1件消す (v1.28.2、/heartbeats 画面の
        「記録を消す」用)。消すのは heartbeats.json の該当キーだけで、
        デバイス登録・デバイス別設定・配信記録には触れない。受け口と
        同じロックと保存手順を使う。無い名前は ValueError。"""
        name = str(name or "")
        with self._lock:
            data = self._hb_load()
            if name not in data:
                raise ValueError(f"ハートビート記録が見つかりません: {name}")
            del data[name]
            bridge.atomic_write_text(
                self.hb_path, json.dumps(data, ensure_ascii=False),
                backup=True)
        return {"deleted": name}

    def heartbeat_list(self):
        with self._lock:
            return self._hb_load()

    # ---------- 通信履歴 (v1.44) ----------
    def comms_record(self, device, kind, ok=True, detail=""):
        bridge.comms_record(self.comms_path.parent, device, kind, ok, detail)

    def comms_local(self):
        return bridge.comms_load(self.comms_path.parent)

    def comms_view(self):
        """通信履歴画面/API 用。自サーバーの記録に、郵便受けモードでは
        連携先 (HA) の最新報告に含まれる記録を出典つきでマージする。"""
        out = {}
        for dev, evs in self.comms_local().items():
            out[dev] = [{**e, "src": "self"} for e in evs]
        rep = self.peer_reported()
        for dev, evs in (rep.get("comms") or {}).items():
            if isinstance(evs, list):
                out.setdefault(str(dev), []).extend(
                    {**e, "src": "HA"} for e in evs if isinstance(e, dict))
        # v1.44.1: 同一端末の別名 (デバイスID / ハートビート名 /
        # 登録名 / Push エントリ) を登録名へ一本化する。サーバー側の
        # キーは専用セクションへ寄せる。
        special = {"HA": "サーバー間連携", "peer": "サーバー間連携",
                   "server": "サーバー管理"}
        alias2disp = {}
        try:
            for g in self._device_groups(extra_keys=list(out)):
                did = next((a for a in g["aliases"]
                            if str(a).startswith("epd-")), "")
                label = g["label"]
                disp = (f"{label} ({did})"
                        if did and did != label else label)
                for a in g["aliases"]:
                    alias2disp[str(a)] = disp
        except Exception:
            pass
        merged = {}
        for key, evs in out.items():
            disp = special.get(key) or alias2disp.get(key) or key
            merged.setdefault(disp, []).extend(evs)
        for dev in merged:
            merged[dev] = sorted(
                merged[dev],
                key=lambda e: float(e.get("ts", 0) or 0))[-200:]
        return {"devices": merged,
                "peer_received_at": rep.get("received_at")}

    def comms_snapshot(self):
        """報告に載せる自分の通信履歴 (端末ごとに最新30件)。"""
        return {dev: evs[-30:] for dev, evs in self.comms_local().items()}

    # ---------- HA アドオンのセルフ更新 (v1.55) ----------
    def self_update_status(self):
        """直近のセルフ更新結果 (self_update.json)。無ければ None。"""
        data = bridge.load_json_file(self.self_update_path, None)
        return data if isinstance(data, dict) else None

    def self_update_remember(self, res):
        bridge.atomic_write_text(
            self.self_update_path,
            json.dumps(res, ensure_ascii=False))

    def self_update_start(self):
        """セルフ更新をバックグラウンドで開始する (手動 API 用)。
        アドオン環境でなければ開始しない。"""
        if not supervisor_token():
            return {"started": False,
                    "detail": "アドオン環境ではありません "
                              "(SUPERVISOR_TOKEN がありません)"}
        t = threading.Thread(target=self_update_run, args=(self,),
                             daemon=True, name="self-update")
        t.start()
        return {"started": True, "detail": "セルフ更新を開始しました"}

    # ---------- 配信済みリストのリセット (v1.44) ----------
    def seen_reset(self):
        """配信済みリスト (seen.json / seen_pull.json) と相手から受けた
        記録 (peer_seen.json) を空にする。写真は先頭から再配信される。
        戻り値は消した件数。"""
        with self._lock:
            n_seen = len(self._state_load())
            bridge.save_state(self.state_path, set())
            n_pull = 0
            pull_path = self.settings_path.parent / "seen_pull.json"
            if pull_path.is_file():
                try:
                    n_pull = len(bridge.load_state(pull_path))
                    bridge.save_state(pull_path, set())
                except Exception:
                    pass
            n_peer = len(self.peer_seen_load())
            bridge.atomic_write_text(
                self.peer_path, json.dumps([], ensure_ascii=False))
        self.comms_record("server", "seen_reset", True,
                          f"seen {n_seen} / pull {n_pull} / peer {n_peer} 件を消去")
        return {"seen": n_seen, "seen_pull": n_pull, "peer_seen": n_peer}

    # ---------- 遠隔設定配信 (v1.29、FW v2.20) ----------
    def _devcfg_current(self, device_id):
        """端末の現在値をハートビート報告から引く。FW v2.20+ の
        ハートビートには plurl/plurl2/cfg_version が含まれる。
        見つからなければ {} (現在値不明)。"""
        for _name, rec in self.heartbeat_list().items():
            d = (rec or {}).get("data") or {}
            if d.get("device_id") == device_id:
                return d
        return {}

    def devcfg_devices(self):
        """遠隔設定の対象候補。ハートビート記録・デバイス登録・
        フィード来訪記録・Push送信先から、デバイスIDを持つ端末を
        列挙する (デバイスIDが遠隔設定の宛先キーになる)。"""
        out = {}

        def add(device_id, label, current=None):
            device_id = str(device_id or "").strip()
            if not device_id or "/" in device_id or "\\" in device_id:
                return
            e = out.setdefault(device_id, {"device_id": device_id,
                                           "label": device_id,
                                           "current": {}})
            if label and (e["label"] == device_id or current):
                e["label"] = label
            if current:
                e["current"] = current

        hbs = self.heartbeat_list()
        for name, rec in hbs.items():
            d = (rec or {}).get("data") or {}
            if d.get("device_id"):
                add(d["device_id"], self.device_label(name), d)
        for rec in self.devices_reg_load():
            if rec.get("device_id"):
                add(rec["device_id"], rec.get("name"))
        try:
            feed_ids = json.loads(
                bridge.read_text_with_fallback(self.feed_devices_path))
            if isinstance(feed_ids, dict):
                for did in feed_ids:
                    add(did, self.device_label(did))
        except Exception:
            pass
        for entry in self.all_devices():
            _name, d = bridge.heartbeat_for_entry(entry, hbs)
            if d.get("device_id"):
                add(d["device_id"], self.device_label(entry), d)
        return sorted(out.values(), key=lambda e: e["label"])

    _DEVCFG_ENTRY_KEYS = ("version", "config", "reserved_at",
                          "applied_version", "applied_status",
                          "applied_detail", "applied_at")

    def devcfg_status(self):
        with bridge.DEVCFG_LOCK:
            cfgs = bridge.load_device_configs(self.devcfg_path)
        devices = self.devcfg_devices()
        # 最終ハートビート時刻 (デバイスIDで照合) と最終フィード接触
        # 時刻 (v1.32、⑤: 現在状況の把握用)
        hb_at = {}
        for rec in self.heartbeat_list().values():
            d = (rec or {}).get("data") or {}
            if d.get("device_id"):
                hb_at[str(d["device_id"])] = (rec or {}).get("received_at")
        try:
            feed_at = json.loads(
                bridge.read_text_with_fallback(self.feed_devices_path))
            if not isinstance(feed_at, dict):
                feed_at = {}
        except Exception:
            feed_at = {}
        known = set()
        for e in devices:
            known.add(e["device_id"])
            ent = cfgs.get(e["device_id"])
            if ent:
                e["reserved"] = {k: ent.get(k)
                                 for k in self._DEVCFG_ENTRY_KEYS}
            e["last_heartbeat"] = hb_at.get(e["device_id"])
            e["last_feed"] = feed_at.get(e["device_id"])
        for did, ent in cfgs.items():
            if did not in known and int(ent.get("version") or 0) > 0:
                devices.append(
                    {"device_id": did, "label": did, "current": {},
                     "last_heartbeat": hb_at.get(did),
                     "last_feed": feed_at.get(did),
                     "reserved": {k: ent.get(k)
                                  for k in self._DEVCFG_ENTRY_KEYS}})
        return {"devices": devices}

    def devcfg_reserve(self, device_id, config_req):
        """遠隔設定の配信予約。検証を通らなければ理由つき ValueError。
        - 事前チェック: plurl/plurl2 が含まれれば、その URL の
          /feed/list.txt をこのサーバーのトークンで実際に取得し、
          200 のときだけ予約できる。
        - 同時変更禁止: 端末の現在値 (ハートビート報告) と比べて
          plurl と plurl2 の両方が変わる予約は拒否する。現在値が
          不明な端末は警告つきで許可する。"""
        import requests as _rq
        device_id = str(device_id or "").strip()
        if (not device_id or "/" in device_id or "\\" in device_id
                or len(device_id) > 80):
            raise ValueError("デバイスIDが不正です")
        config = bridge.devcfg_clean_config(config_req)
        current = self._devcfg_current(device_id)
        warnings = []
        headers = {"X-API-Token": self.token} if self.token else {}
        for key in ("plurl", "plurl2", "plurl3"):
            url = config.get(key)
            if url:
                try:
                    r = _rq.get(url.rstrip("/") + "/feed/list.txt",
                                headers=headers, timeout=10)
                except Exception as e:
                    raise ValueError(
                        f"{key} のフィード ({url}) へ接続できません: "
                        f"{str(e)[:80]}")
                if r.status_code != 200:
                    raise ValueError(
                        f"{key} のフィード ({url}) が HTTP "
                        f"{r.status_code} を返しました "
                        "(200 のときだけ予約できます)")
        cur_known = "plurl" in current and "plurl2" in current
        if cur_known:
            ch1 = ("plurl" in config
                   and config["plurl"] != (current.get("plurl") or ""))
            ch2 = ("plurl2" in config
                   and config["plurl2"] != (current.get("plurl2") or ""))
            if ch1 and ch2:
                raise ValueError(
                    "主フィードと予備フィードのURLを同時に変更する予約は"
                    "できません。片方ずつ変更してください")
        elif "plurl" in config or "plurl2" in config:
            warnings.append(
                "端末の現在値が不明なため、主・予備の同時変更チェックを"
                "省略しました (ハートビート受信後に有効になります)")
        with bridge.DEVCFG_LOCK:
            cfgs = bridge.load_device_configs(self.devcfg_path)
            prev = cfgs.get(device_id) or {}
            version = int(prev.get("version") or 0) + 1
            entry = {"version": version, "config": config,
                     "reserved_at": time.time()}
            for k in ("applied_version", "applied_status",
                      "applied_detail", "applied_at"):
                if k in prev:
                    entry[k] = prev[k]
            cfgs[device_id] = entry
            bridge.save_device_configs(self.devcfg_path, cfgs)
        print(f"[devcfg] reserved {device_id} v{version}: "
              f"{sorted(config)}", flush=True)
        return {"device_id": device_id, "version": version,
                "config": config, "warnings": warnings}

    # ---------- お気に入り (v1.12、端末の自動削除から保護) ----------
    @staticmethod
    def _fav_clean(name):
        """お気に入り対象の bin ファイル名を正規化する。不正なら ValueError。"""
        name = str(name or "").strip().lstrip("/")
        if (not name or "/" in name or "\\" in name or ".." in name
                or not name.endswith(".bin")):
            raise ValueError(f"ファイル名が不正です: {name}")
        return name

    def favorites_load(self):
        try:
            d = json.loads(bridge.read_text_with_fallback(self.fav_path))
            if isinstance(d, list):
                return {str(x) for x in d if isinstance(x, str)}
        except Exception:
            pass
        return set()

    def favorites_current(self):
        """お気に入りを現在のファイル名に読み替えた集合 (v1.33)。
        旧形式名 (写真ID名) で保存されたお気に入りを、対応表
        photo_index.json で新しい撮影日時名に読み替える。表示と
        保護判定に使い、保存はしない。"""
        favs = self.favorites_load()
        try:
            index = bridge.load_photo_index(
                self.fav_path.parent / bridge.PHOTO_INDEX_NAME)
            if index:
                return set(bridge.remap_favorite_names(sorted(favs), index))
        except Exception:
            pass
        return favs

    def favorites_save(self, favs):
        bridge.atomic_write_text(
            self.fav_path, json.dumps(sorted(favs), ensure_ascii=False))

    def favorites_text(self) -> bytes:
        """フィードの /feed/favorites.txt 本文 (1行1ファイル名)。"""
        favs = sorted(self.favorites_load())
        return ("\n".join(favs) + ("\n" if favs else "")).encode()

    def favorite_push(self, name, on):
        """登録端末すべてへ POST /fav で即時通知する (到達可能な端末のみ成功)。
        プル専用端末には届かないが、フィード同期で後から反映される。"""
        import requests as _rq
        headers = {"X-API-Token": self.token} if self.token else {}
        results = []
        for entry in self.all_devices():
            url, _panel = device_parts(entry)
            try:
                r = _rq.post(url.rstrip("/") + "/fav",
                             json={"name": name, "on": bool(on)},
                             headers=headers, timeout=8)
                if r.status_code == 200:
                    results.append({"device": entry, "ok": True,
                                    "detail": "端末へ通知しました"})
                elif r.status_code == 404:
                    results.append({"device": entry, "ok": False,
                                    "detail": "本体のファームウェアが古いため未対応です"})
                elif r.status_code in (401, 403):
                    results.append({"device": entry, "ok": False,
                                    "detail": "本体が認証を拒否しました (トークン不一致)"})
                else:
                    results.append({"device": entry, "ok": False,
                                    "detail": f"HTTP {r.status_code}"})
            except Exception as e:
                results.append({"device": entry, "ok": False,
                                "detail": f"到達できません: {str(e)[:60]}"})
        return results

    def favorite_set(self, name, on):
        """お気に入りを付け外しし、保存して登録端末へ即時通知する。"""
        name = self._fav_clean(name)
        with self._lock:
            favs = self.favorites_load()
            if on:
                favs.add(name)
            else:
                favs.discard(name)
            self.favorites_save(favs)
        return {"name": name, "on": name in favs,
                "favorites": sorted(favs),
                "pushed": self.favorite_push(name, on)}

    # ---------- サーバー間連携 (v1.13、二重送信防止) ----------
    @staticmethod
    def _peer_base_key(key):
        """state キーから端末プレフィックス (esp32エントリ + '||') を除いた
        基本キー (写真ID|設定キー) を返す。push 方式の seen.json は端末ごとに
        プレフィックス付きで記録されるため、サーバー間では基本キーで揃える。"""
        key = str(key)
        return key.split("||", 1)[1] if "||" in key else key

    def peer_seen_keys(self):
        """自分の配信済みキー (基本キーに正規化) の集合を返す。
        アドオンの both 方式では seen_pull.json も併せて読む。"""
        keys = set()
        for name in ("seen.json", "seen_pull.json"):
            p = self.settings_path.parent / name
            try:
                data = json.loads(bridge.read_text_with_fallback(p))
                if isinstance(data, list):
                    keys.update(self._peer_base_key(k) for k in data)
            except Exception:
                pass
        return keys

    def peer_seen_load(self):
        try:
            data = json.loads(bridge.read_text_with_fallback(self.peer_path))
            if isinstance(data, list):
                return {self._peer_base_key(k) for k in data
                        if isinstance(k, str)}
        except Exception:
            pass
        return set()

    def peer_seen_merge(self, keys):
        """相手から受け取った配信済みキーを peer_seen.json にマージ保存する。
        戻り値: (今回増えた件数, 合計件数)。"""
        incoming = {self._peer_base_key(k) for k in (keys or [])
                    if isinstance(k, str) and k}
        with self._lock:
            cur = self.peer_seen_load()
            merged = cur | incoming
            if merged != cur:
                bridge.atomic_write_text(
                    self.peer_path,
                    json.dumps(sorted(merged), ensure_ascii=False))
        return len(merged) - len(cur), len(merged)

    # ---------- 運用設定 (v1.16、WebUIで変更できる基本設定) ----------
    def _base_label(self):
        """基本値の出所表示。単体版は .env、アドオン版はアドオン設定。"""
        return ".env" if self.env_file is not None else "アドオン設定"

    def _base_ops_values(self):
        """運用設定が未設定のときに効く基本値 (run_* が base_cfg で渡す
        アドオン設定 / .env 由来の値)。無い項目は OPS_DEFAULTS。"""
        bc = self.base_cfg or {}
        out = {}
        for k in OPS_UI_ORDER:
            if k == "panels":
                v = [p for p in bridge.PANELS if p in (bc.get("panels") or [])]
                out[k] = v or list(OPS_DEFAULTS["panels"])
            elif k in bc and bc[k] is not None:
                out[k] = bc[k]
            else:
                out[k] = OPS_DEFAULTS[k]
        return out

    def ops_load(self):
        """保存済みの運用設定 (検証済み) を返す。未設定項目は含まない。"""
        return bridge.load_ops_settings(self.ops_path)

    def ops_status(self):
        """運用設定の現在状態。各項目の実効値・WebUI設定値・出所・入力部品
        情報を返す (GET /api/ops)。"""
        ops = self.ops_load()
        base = self._base_ops_values()
        items = {}
        for k in OPS_UI_ORDER:
            schema = OPS_UI_SCHEMA[k]
            ctl = {"kind": schema["kind"]}
            for f in ("min", "max", "options", "labels"):
                if f in schema:
                    ctl[f] = schema[f]
            items[k] = {"label": schema["label"], "control": ctl,
                        "value": ops.get(k, base[k]),
                        "ops_value": ops.get(k),
                        "source": "webui" if k in ops else "base"}
        return {"items": items, "base_label": self._base_label()}

    def ops_save(self, values):
        """運用設定を保存する。値が null のキーは未設定に戻す (基本値が
        効くようになる)。検証は bridge.sanitize_ops と同じ規則。"""
        if not isinstance(values, dict):
            raise ValueError("values が不正です")
        unknown = set(values) - set(OPS_UI_ORDER)
        if unknown:
            raise ValueError(f"運用設定に無い項目です: {', '.join(sorted(unknown))}")
        cur = {}
        try:
            raw = json.loads(bridge.read_text_with_fallback(self.ops_path))
            if isinstance(raw, dict):
                cur = raw
        except Exception:
            cur = {}
        for k, v in values.items():
            if v is None:
                cur.pop(k, None)
            else:
                cur[k] = v
        clean = bridge.sanitize_ops(cur)
        bridge.atomic_write_text(
            self.ops_path,
            json.dumps(clean, ensure_ascii=False, indent=1))
        return self.ops_status()

    # ---------- デバイス登録 (v1.25) ----------
    def devices_reg_load(self):
        """デバイス登録 (devices.json) を読み直す。"""
        return bridge.load_devices(self.devices_reg_path)

    def all_devices(self):
        """Push送信先の和集合: 起動時指定 (ESP32_URL / esp32_url) と
        デバイス登録の Push デバイス。重複は1つにまとめる。"""
        out = list(self.devices)
        for e in bridge.registered_push_entries(self.devices_reg_load()):
            if e not in out:
                out.append(e)
        return out

    def device_label(self, key):
        """デバイスキー (エントリ / URL / ハートビート名 / デバイスID) の
        表示名。デバイス登録の拠点名を最優先し、次にハートビート名、
        無ければキーそのものを返す (v1.25、拠点名表示)。"""
        if not key:
            return key
        reg = self.devices_reg_load()
        url = device_parts(key)[0] if isinstance(key, str) else key
        for rec in reg:
            if rec["kind"] == "push":
                if key in (bridge.device_entry(rec), rec["url"]) \
                        or url == rec["url"]:
                    return rec["name"]
            elif key == rec.get("device_id"):
                return rec["name"]
        hbs = self.heartbeat_list()
        if isinstance(key, str) and ("://" in key or "|" in key):
            name, _d = bridge.heartbeat_for_entry(key, hbs)
            if name:
                return name
        if isinstance(key, str) and key.startswith("epd-"):
            name = bridge.heartbeat_name_for_device_id(key, hbs)
            if name:
                return name
        return key

    # ---------- 既知デバイスの一本化 (v1.27) ----------
    def _device_groups(self, extra_keys=()):
        """同一物理端末の別名を1グループにまとめた既知デバイス一覧。

        Push送信先エントリ / ハートビート名 / デバイスID (フィード・
        デバイス登録) / 登録の拠点名 / 保存済みキーを種に、bridge の
        別名解決 (デバイスIDを軸) でグループ化する。同じ端末が経路
        ごとに別項目として並ぶ状態を解消し、デバイス別設定 (帯表示・
        天気の地域・デバイス別アルバム・メッセージ) では1端末1項目
        として扱う。各グループは主キー (key)、表示名 (label)、種別
        (kind)、Push エントリ (entry)、別名一覧 (aliases) を持つ。
        主キーは配信側の照合にそのまま使えるキーを優先し、Push
        エントリ > 最新のハートビート名 > デバイスID > 登録名・保存
        キーの順。表示名は従来の優先順位 (登録の拠点名 > ハート
        ビート名 > URL) を維持する。保存済みの設定は別名キーの
        ものも読み取り時に併合し、保存時に主キーへ寄せる (移行)。"""
        hbs = self.heartbeat_list()
        reg = self.devices_reg_load()
        entries = self.all_devices()
        feed_ids = []
        try:
            feed_devs = json.loads(
                bridge.read_text_with_fallback(self.feed_devices_path))
            if isinstance(feed_devs, dict):
                feed_ids = sorted(feed_devs)
        except Exception:
            feed_ids = []
        did_set = set(feed_ids)
        for rec in hbs.values():
            d = (rec or {}).get("data") or {}
            if d.get("device_id"):
                did_set.add(str(d["device_id"]))
        for rec in reg:
            if rec["kind"] == "pull" and rec.get("device_id"):
                did_set.add(str(rec["device_id"]))
        seeds = list(entries)
        seeds.extend(sorted(hbs))
        seeds.extend(feed_ids)
        for rec in reg:
            seeds.append(rec["name"])
            seeds.append(bridge.device_entry(rec) if rec["kind"] == "push"
                         else str(rec.get("device_id") or ""))
        seeds.extend(str(k) for k in (extra_keys or ()))
        groups = []
        for s in seeds:
            s = str(s or "").strip()
            if not s:
                continue
            aliases = set(bridge.device_alias_keys(s, hbs, reg, entries))
            aliases.add(s)
            hit = None
            for g in groups:
                if g["aliases"] & aliases:
                    hit = g
                    break
            if hit is None:
                hit = {"aliases": set(), "seeds": []}
                groups.append(hit)
            hit["aliases"] |= aliases
            if s not in hit["seeds"]:
                hit["seeds"].append(s)
        out = []
        for g in groups:
            aliases = g["aliases"]
            entry = next((e for e in entries if e in aliases), "")
            hb_names = [n for n in aliases if n in hbs]
            hb_names.sort(
                key=lambda n: float(
                    (hbs.get(n) or {}).get("received_at") or 0),
                reverse=True)
            did = next((a for a in g["seeds"] if a in did_set), "")
            if not did:
                did = next((a for a in aliases if a in did_set), "")
            reg_name = ""
            for rec in reg:
                if rec["name"] in aliases \
                        or (rec["kind"] == "push"
                            and bridge.device_entry(rec) in aliases) \
                        or (rec["kind"] == "pull"
                            and rec.get("device_id") in aliases):
                    reg_name = rec["name"]
                    break
            key = entry or (hb_names[0] if hb_names else "") \
                or did or reg_name or g["seeds"][0]
            label = reg_name or (hb_names[0] if hb_names else "") \
                or entry or did or key
            kind = ("push" if entry else
                    "heartbeat" if hb_names else
                    "pull" if did else "saved")
            out.append({"key": key, "label": label, "kind": kind,
                        "entry": entry, "aliases": sorted(aliases)})
        return out

    def _group_for_key(self, key, extra_keys=()):
        """キーを含むデバイスグループを返す (無ければそのキーだけの
        仮グループ)。保存時に別名キーを主キーへ寄せるために使う。"""
        for g in self._device_groups(extra_keys):
            if key in g["aliases"]:
                return g
        return {"key": key, "label": key, "kind": "saved", "entry": "",
                "aliases": [key]}

    def devices_reg_status(self):
        """デバイス登録の状態。登録済み一覧と、起動時指定 (アドオン設定 /
        .env) 由来の送信先 (ここでは編集できない) を返す。"""
        legacy = [{"entry": e, "url": device_parts(e)[0],
                   "panel": device_parts(e)[1],
                   "label": self.device_label(e)} for e in self.devices]
        return {"devices": self.devices_reg_load(), "legacy": legacy}

    def devices_reg_save(self, req):
        """デバイス登録の追加・編集・削除。検証エラーは理由つきの
        ValueError (呼び出し側で 400 + JSON にする)。
        v1.27: 削除は登録だけでなく、その端末のデバイス別設定
        (帯表示・天気の地域・デバイス別アルバム・メッセージの対象)
        も別名キーごと取り除く。写真の配信記録 (seen 等) とハート
        ビート受信記録は対象外で残る (画面の確認文にも明記)。"""
        if not isinstance(req, dict):
            raise ValueError("リクエストが不正です")
        action = str(req.get("action") or "")
        cur = self.devices_reg_load()
        deleted = None
        if action == "delete":
            name = str(req.get("name") or "")
            kept = [r for r in cur if r["name"] != name]
            if len(kept) == len(cur):
                raise ValueError("デバイスが見つかりません")
            deleted = next(r for r in cur if r["name"] == name)
            new = kept
        elif action == "upsert":
            rec = req.get("device")
            if not isinstance(rec, dict):
                raise ValueError("device が不正です")
            name = str(rec.get("name") or "").strip()
            orig = str(req.get("orig_name") or "").strip()
            # 編集 (orig_name あり) のときだけ元の記録を差し替え対象に
            # する。新規追加では重複を validate_devices に検出させる。
            rest = [r for r in cur if r["name"] != orig] if orig else list(cur)
            new = bridge.validate_devices(rest + [rec])
        else:
            raise ValueError("action が不正です")
        bridge.atomic_write_text(
            self.devices_reg_path,
            json.dumps(new, ensure_ascii=False, indent=1))
        out = self.devices_reg_status()
        if deleted is not None:
            out["cleanup"] = self._device_settings_cleanup(deleted)
        return out

    def _device_settings_cleanup(self, rec):
        """登録削除に合わせて、その端末のデバイス別設定を別名キー
        ごと取り除く。対象は帯表示・天気の地域・デバイス別アルバム・
        メッセージの対象指定のみ。戻り値は取り除いた件数の内訳。"""
        hbs = self.heartbeat_list()
        reg = self.devices_reg_load() + [rec]
        seed = (bridge.device_entry(rec) if rec["kind"] == "push"
                else str(rec.get("device_id") or rec["name"]))
        aliases = set(bridge.device_alias_keys(
            seed, hbs, reg, self.all_devices()))
        aliases.update([rec["name"], seed])
        if rec["kind"] == "push":
            aliases.add(str(rec.get("url") or ""))
        else:
            aliases.add(str(rec.get("device_id") or ""))
        aliases.discard("")
        removed = {"band": 0, "weather": 0, "albums": 0, "messages": 0}

        def _pop_store(load, path, sanitize):
            cur = load()
            n = 0
            for a in aliases:
                if a in cur:
                    cur.pop(a)
                    n += 1
            if n:
                bridge.atomic_write_text(
                    path,
                    json.dumps(sanitize(cur), ensure_ascii=False, indent=1))
            return n

        removed["band"] = _pop_store(
            self.band_devices_load, self.band_devices_path,
            bridge.sanitize_band_devices)
        removed["weather"] = _pop_store(
            self.device_weather_load, self.dev_weather_path,
            bridge.sanitize_device_weather)
        removed["albums"] = _pop_store(
            self.device_albums_load, self.dev_albums_path,
            bridge.sanitize_device_albums)
        msgs = self.messages_load()
        changed = False
        for m in msgs:
            devs = m.get("devices") or []
            kept = [d for d in devs if d not in aliases]
            if len(kept) != len(devs):
                m["devices"] = kept
                removed["messages"] += len(devs) - len(kept)
                changed = True
        if changed:
            self._messages_write(bridge.sanitize_messages(msgs))
        return removed

    def device_forget(self, key):
        """把握しているデバイスの記録を削除する (v1.50、通信履歴
        ページの「この端末の記録を削除」用、POST /api/devices/forget)。
        消すのは把握記録だけ: ハートビート受信記録、通信履歴、その
        端末の別名キーに紐づくデバイス別設定 (表示設定・天気の地域・
        帯表示・デバイス別アルバム・メッセージの対象指定)。
        端末登録 (devices.json) 自体と配信記録 (seen 等) は消さない
        (登録の削除はデバイス登録の操作で行い、そちらは別途この
        設定掃除も伴う)。key は主キー・別名・表示ラベル
        (「拠点名 (epd-XXXXXX)」形式) のいずれでもよい。"""
        raw = str(key or "").strip()
        if not raw:
            raise ValueError("対象が指定されていません")
        cand = raw
        name_part = ""
        if raw.endswith(")") and " (" in raw:
            i = raw.rindex(" (")
            name_part, cand = raw[:i], raw[i + 2:-1]
        extra = set(self.heartbeat_list())
        try:
            extra.update(bridge.comms_load(self.comms_path.parent))
        except Exception:
            pass
        for load in (self.device_weather_load, self.band_devices_load,
                     self.device_albums_load, self.device_settings_load):
            try:
                extra.update(load())
            except Exception:
                pass
        g = self._group_for_key(cand, extra_keys=sorted(extra))
        aliases = set(g["aliases"]) | {raw, cand}
        if name_part:
            aliases.add(name_part)
        aliases.discard("")
        removed = {"heartbeats": 0, "comms": 0, "device_settings": 0,
                   "weather": 0, "band": 0, "albums": 0, "messages": 0}
        with self._lock:
            data = self._hb_load()
            for a in aliases:
                if a in data:
                    del data[a]
                    removed["heartbeats"] += 1
            if removed["heartbeats"]:
                bridge.atomic_write_text(
                    self.hb_path, json.dumps(data, ensure_ascii=False),
                    backup=True)
        removed["comms"] = bridge.comms_forget(
            self.comms_path.parent, aliases)
        with bridge.DEVICE_SETTINGS_LOCK:
            cur = self.device_settings_load()
            for a in aliases:
                if a in cur:
                    cur.pop(a)
                    removed["device_settings"] += 1
            if removed["device_settings"]:
                bridge.save_device_settings(
                    self.dev_settings_path,
                    bridge.sanitize_device_settings(cur))

        def _pop_store(load, path, sanitize, field):
            cur = load()
            n = 0
            for a in aliases:
                if a in cur:
                    cur.pop(a)
                    n += 1
            if n:
                bridge.atomic_write_text(
                    path, json.dumps(sanitize(cur),
                                     ensure_ascii=False, indent=1))
            removed[field] = n

        _pop_store(self.band_devices_load, self.band_devices_path,
                   bridge.sanitize_band_devices, "band")
        _pop_store(self.device_weather_load, self.dev_weather_path,
                   bridge.sanitize_device_weather, "weather")
        _pop_store(self.device_albums_load, self.dev_albums_path,
                   bridge.sanitize_device_albums, "albums")
        msgs = self.messages_load()
        changed = False
        for m in msgs:
            devs = m.get("devices") or []
            kept = [d for d in devs if d not in aliases]
            if len(kept) != len(devs):
                m["devices"] = kept
                removed["messages"] += len(devs) - len(kept)
                changed = True
        if changed:
            self._messages_write(bridge.sanitize_messages(msgs))
        return {"key": g["key"], "label": g["label"], "removed": removed}

    @staticmethod
    def _hb_link_url(data):
        """ハートビートのデータから端末Web画面のURLを作る (IPv6優先)。"""
        ip6 = str((data or {}).get("ipv6") or "")
        if ":" in ip6 and ip6 != "::":
            return f"http://[{ip6}]/"
        ip4 = str((data or {}).get("ipv4") or "")
        if ip4:
            return f"http://{ip4}/"
        return ""

    def links_status(self):
        """メイン画面下部の相互リンク (v1.25)。HA (単体版で HA_URL 設定時)
        / Altare (peer_url 設定時) / 各 ESP32 (ハートビートのアドレス優先、
        無ければ登録URL) を返す。"""
        links = []
        if self.ha_url:
            links.append({"label": "相手サーバー", "url": self.ha_url})
        if self.peer_url:
            links.append({"label": "連携先サーバー", "url": self.peer_url + "/"})
        hbs = self.heartbeat_list()
        for entry in self.all_devices():
            _name, data = bridge.heartbeat_for_entry(entry, hbs)
            url = self._hb_link_url(data) or device_parts(entry)[0]
            links.append({"label": self.device_label(entry), "url": url})
        for rec in self.devices_reg_load():
            if rec["kind"] != "pull":
                continue
            name = bridge.heartbeat_name_for_device_id(
                rec.get("device_id") or "", hbs)
            if not name:
                continue
            url = self._hb_link_url((hbs.get(name) or {}).get("data") or {})
            if url:
                links.append({"label": rec["name"], "url": url})
        return {"links": links}

    # ---------- デバイス別アルバム (v1.17) ----------
    def device_albums_load(self):
        """保存済みのデバイス別アルバム (検証済み) を返す。"""
        return bridge.load_device_albums(self.dev_albums_path)

    def _device_albums_recover(self):
        """v1.28: device_albums.json が JSON として読めない場合は
        device_albums.json.broken-<時刻> へ退避し、通知文を返す。
        正常 (またはファイル無し) なら None。退避後はファイルが
        無い状態になるため、画面は初期状態で開き、保存もそのまま
        通る (従来は壊れた内容が応答に混ざり画面が開けなかった)。"""
        path = self.dev_albums_path
        try:
            raw = json.loads(bridge.read_text_with_fallback(path))
            if isinstance(raw, dict):
                return None
            raise ValueError("top level is not an object")
        except FileNotFoundError:
            return None
        except Exception:
            stamp = time.strftime("%Y%m%d%H%M%S")
            broken = path.with_name(path.name + f".broken-{stamp}")
            try:
                path.rename(broken)
            except Exception as e:
                print(f"[ui] device_albums backup failed: {e}",
                      flush=True)
                return None
            print(f"[ui] device_albums.json corrupt; backed up to "
                  f"{broken.name}", flush=True)
            return (f"デバイス別アルバムの設定ファイルが壊れていたため、"
                    f"{broken.name} に退避して初期状態で読み込みました。"
                    f"設定を入れ直して保存してください")

    def device_albums_load_checked(self):
        """UI用の読み込み (検証済みdict, 復旧通知 or None)。"""
        notice = self._device_albums_recover()
        return self.device_albums_load(), notice

    def device_albums_status(self):
        """既知デバイスの一覧と、現在のデバイス別アルバムを返す。
        v1.27: 一覧は同一端末を1項目に一本化したグループで、設定値は
        別名キーのものも主キーへ併合して返す。Push送信先 (kind=push)
        が bridge の配信対象で、プル型の端末は端末を識別できないため
        設定しても共通アルバムのまま。"""
        albums, notice = self.device_albums_load_checked()
        groups = self._device_groups(extra_keys=list(albums))
        merged = {}
        for g in groups:
            for a in [g["key"]] + g["aliases"]:
                if albums.get(a):
                    merged[g["key"]] = albums[a]
                    break
        out = {"devices": groups, "albums": merged}
        if notice:
            out["notice"] = notice
        return out

    def device_albums_save(self, values):
        """デバイス別アルバムを保存する。空リストにしたキーは既定
        (共通アルバム) に戻る。bridge が毎サイクル読み直すため、
        再起動なしで反映される。v1.27: 保存時に別名キーの設定を
        主キーへ寄せる (一本化への移行)。"""
        if not isinstance(values, dict):
            raise ValueError("values が不正です")
        self._device_albums_recover()  # v1.28: 壊れていれば先に退避する
        cur = {}
        try:
            raw = json.loads(bridge.read_text_with_fallback(self.dev_albums_path))
            if isinstance(raw, dict):
                cur = raw
        except Exception:
            cur = {}
        for k, v in values.items():
            g = self._group_for_key(str(k), extra_keys=list(cur))
            for a in g["aliases"]:
                cur.pop(a, None)
            cur[g["key"]] = v
        clean = bridge.sanitize_device_albums(cur)
        bridge.atomic_write_text(
            self.dev_albums_path,
            json.dumps(clean, ensure_ascii=False, indent=1))
        return self.device_albums_status()

    # ---------- デバイス別 天気の地域 (v1.18) ----------
    def device_weather_load(self):
        """保存済みのデバイス別 天気の地域設定 (検証済み) を返す。"""
        return bridge.load_device_weather(self.dev_weather_path)

    def device_weather_status(self):
        """既知デバイスの一覧と、現在のデバイス別地域設定を返す。
        v1.27: 一覧は同一端末を1項目に一本化したグループ (デバイス別
        アルバムと同じ土台に、保存済みキーを加えたもの) で、設定値は
        別名キーのものも主キーへ併合して返す。"""
        settings = self.device_weather_load()
        groups = self._device_groups(extra_keys=list(settings))
        merged = {}
        for g in groups:
            for a in [g["key"]] + g["aliases"]:
                if a in settings:
                    merged[g["key"]] = settings[a]
                    break
        return {"devices": groups, "settings": merged}

    def device_weather_save(self, values):
        """デバイス別 天気の地域を保存する。住所は保存時に前方
        ジオコーディングで緯度経度へ変換し、一緒に保存する (変換
        できない住所はエラーにして保存しない)。住所を空にすると
        そのキーの設定を消し、全体設定の地域に戻る。
        v1.27: 保存時に別名キーの設定を主キーへ寄せる。"""
        if not isinstance(values, dict):
            raise ValueError("values が不正です")
        cur = self.device_weather_load()
        for key, ent in values.items():
            key = str(key)
            if not isinstance(ent, dict):
                raise ValueError("設定の形式が不正です")
            g = self._group_for_key(key, extra_keys=list(cur))
            addr = str(ent.get("address") or "").strip()
            for a in g["aliases"]:
                cur.pop(a, None)
            # v1.49: 候補検索で選んだ緯度経度が明示されていればそれを
            # 正として保存する (住所は表示ラベルとして保持)。住所のみの
            # 場合は従来どおり保存時に変換する。どちらも無ければ解除。
            elat = elon = None
            try:
                if ent.get("lat") is not None:
                    elat = float(ent["lat"])
                if ent.get("lon") is not None:
                    elon = float(ent["lon"])
            except Exception:
                elat = elon = None
            if elat is not None and not (-90.0 <= elat <= 90.0):
                elat = None
            if elon is not None and not (-180.0 <= elon <= 180.0):
                elon = None
            if elat is None or elon is None:
                elat = elon = None
            if elat is not None:
                cur[g["key"]] = {"address": addr, "lat": elat, "lon": elon}
                continue
            if not addr:
                continue
            got = bridge.forward_geocode(addr, self.geo_cache_path)
            if not got:
                raise ValueError(
                    f"住所を緯度経度に変換できませんでした: {addr}")
            cur[g["key"]] = {"address": addr, "lat": got[0], "lon": got[1]}
        clean = bridge.sanitize_device_weather(cur)
        bridge.atomic_write_text(
            self.dev_weather_path,
            json.dumps(clean, ensure_ascii=False, indent=1))
        return self.device_weather_status()

    def weather_geocode(self, address):
        """住所 → 地名候補のリスト (v1.49、POST /api/weather/geocode)。
        国土地理院の住所検索を優先し、無ければ Nominatim を使う。"""
        addr = str(address or "").strip()
        if not addr:
            raise ValueError("住所を入力してください")
        return {"candidates": bridge.geocode_candidates(addr)}

    def weather_test(self, req):
        """保存前の取得確認 (v1.49、POST /api/weather/test)。緯度経度
        (または住所) で実際に Open-Meteo の予報を取得し、解決した
        地名・座標と予報の要約を返す。保存はしない。"""
        if not isinstance(req, dict):
            raise ValueError("リクエストが不正です")
        lat = lon = None
        try:
            if req.get("lat") is not None:
                lat = float(req["lat"])
            if req.get("lon") is not None:
                lon = float(req["lon"])
        except Exception:
            lat = lon = None
        if lat is not None and not (-90.0 <= lat <= 90.0):
            lat = None
        if lon is not None and not (-180.0 <= lon <= 180.0):
            lon = None
        if lat is None or lon is None:
            lat = lon = None
        label = str(req.get("label") or "").strip()
        addr = str(req.get("address") or "").strip()
        if lat is None:
            if not addr:
                raise ValueError("住所か緯度経度を入力してください")
            cands = bridge.geocode_candidates(addr)
            if cands:
                lat, lon = cands[0]["lat"], cands[0]["lon"]
                label = label or cands[0]["label"]
            else:
                got = bridge.forward_geocode(addr, self.geo_cache_path)
                if not got:
                    raise ValueError(
                        f"住所を緯度経度に変換できませんでした: {addr}")
                lat, lon = got
        if not label:
            label = addr or f"{lat:.4f}, {lon:.4f}"
        try:
            wx = bridge.fetch_weather_openmeteo(lat, lon)
        except Exception as e:
            raise ValueError(f"予報を取得できませんでした: {str(e)[:80]}")
        return {"ok": True, "label": label, "lat": lat, "lon": lon,
                "summary": bridge.weather_test_summary(wx)}

    # ---------- デバイス別 表示設定 (v1.32、⑦⑧) ----------
    def device_settings_load(self):
        """保存済みのデバイス別 表示設定 (検証済み) を返す。"""
        return bridge.load_device_settings(self.dev_settings_path)

    @staticmethod
    def _settings_winner(settings, key_order):
        """別名キー群の中から表示・保存の基準にするエントリを選ぶ
        (v1.50)。優先規則は端末側取り込み (adopt_device_srv) と同じ:
        _rev の大きい方勝ち、同 rev ならサーバー保存側 (_src="server")、
        それも同点なら候補順 (主キー→別名順)。エントリが無ければ None。"""
        best = None
        best_rank = None
        for idx, a in enumerate(key_order):
            ent = settings.get(a)
            if not isinstance(ent, dict):
                continue
            try:
                rev = int(ent.get("_rev") or 0)
            except Exception:
                rev = 0
            rank = (rev, 1 if ent.get("_src") == "server" else 0, -idx)
            if best_rank is None or rank > best_rank:
                best, best_rank = ent, rank
        return best

    def device_settings_status(self):
        """既知デバイスの一覧と、現在のデバイス別 表示設定を返す。
        一覧はデバイス別 天気の地域と同じ一本化グループで、設定値は
        別名キーのものも主キーへ併合して返す。_rev / _src (⑧の競合
        判定と、どちらで変更されたかの表示用) も含める。
        v1.50: 別名キーに分かれたエントリが複数ある場合は、候補順の
        最初ではなく優先規則 (rev の大きい方、同 rev はサーバー側)
        で勝ちエントリを表示する。"""
        settings = self.device_settings_load()
        groups = self._device_groups(extra_keys=list(settings))
        merged = {}
        for g in groups:
            win = self._settings_winner(
                settings, [g["key"]] + list(g["aliases"]))
            if win is not None:
                merged[g["key"]] = win
        return {"devices": groups, "settings": merged}

    def device_settings_save(self, values):
        """デバイス別 表示設定を保存する。{キー: {項目: 値}} で、値が
        None / 空文字の項目は「全体に従う」として落とし、全項目が
        落ちた端末はエントリごと消す (全体設定に戻る)。保存のたびに
        _rev を +1 し _src="server" にする (⑧の競合判定用)。別名
        キーは主キーへ寄せる (デバイス別 天気の地域と同じ流儀)。
        ハートビート取り込みと競合しないよう bridge のロックを使う。"""
        if not isinstance(values, dict):
            raise ValueError("values が不正です")
        with bridge.DEVICE_SETTINGS_LOCK:
            cur = self.device_settings_load()
            for key, ent in values.items():
                key = str(key)
                if not isinstance(ent, dict):
                    raise ValueError("設定の形式が不正です")
                g = self._group_for_key(key, extra_keys=list(cur))
                prev = self._settings_winner(
                    cur, [g["key"]] + list(g["aliases"])) or {}
                for a in g["aliases"]:
                    cur.pop(a, None)
                clean = {k: v for k, v in ent.items()
                         if v is not None and v != ""}
                if clean:
                    try:
                        rev = int(prev.get("_rev") or 0)
                    except Exception:
                        rev = 0
                    clean["_rev"] = rev + 1
                    clean["_src"] = "server"
                    cur[g["key"]] = clean
            bridge.save_device_settings(
                self.dev_settings_path,
                bridge.sanitize_device_settings(cur))
        return self.device_settings_status()

    # ---------- 端末ごとの帯表示 ON/OFF (v1.22) ----------
    def band_devices_load(self):
        """保存済みの端末別 帯表示設定 (検証済み) を返す。OFF の
        端末だけが {キー: {"band": false}} で入る。"""
        return bridge.load_band_devices(self.band_devices_path)

    def band_devices_status(self):
        """既知デバイスの一覧と、現在の帯表示設定を返す。一覧は
        デバイス別 天気の地域と同じ (一本化済み)。v1.27: 別名キーの
        どれかが OFF なら主キーで OFF として返す。settings に無い
        キーは ON (既定) として画面側で表示する。"""
        groups = self.device_weather_status()["devices"]
        stored = self.band_devices_load()
        merged = {}
        for g in groups:
            if any(a in stored for a in g["aliases"]):
                merged[g["key"]] = {"band": False}
        return {"devices": groups, "settings": merged}

    def band_devices_save(self, values):
        """端末ごとの帯表示 ON/OFF を保存する。{キー: {"band": 真偽}}
        または {キー: 真偽} を受け、OFF だけを記録する (ON に戻すと
        記録が消え、既定 = ON になる)。bridge が毎サイクル読み直す
        ため、再起動なしで反映される。Push 端末で OFF にすると、
        次のサイクルで無地の帯ファイルが1回送られ、帯が即座に
        見えなくなる。v1.27: 保存時に別名キーの記録を主キーへ寄せる。"""
        if not isinstance(values, dict):
            raise ValueError("values が不正です")
        cur = self.band_devices_load()
        for key, ent in values.items():
            key = str(key).strip()
            if not key:
                continue
            if isinstance(ent, dict):
                on = ent.get("band") is not False
            else:
                on = ent is not False
            g = self._group_for_key(key, extra_keys=list(cur))
            for a in g["aliases"]:
                cur.pop(a, None)
            if not on:
                cur[g["key"]] = {"band": False}
        clean = bridge.sanitize_band_devices(cur)
        bridge.atomic_write_text(
            self.band_devices_path,
            json.dumps(clean, ensure_ascii=False, indent=1))
        return self.band_devices_status()

    def _band_on(self, entry):
        """送信先エントリの帯表示が ON か (同一端末の別名キーの
        いずれかが OFF に記録されていれば OFF)。"""
        keys = self._alias_keys(entry) if entry else [entry]
        return bridge.band_enabled(self.band_devices_load(), keys)

    def _alias_keys(self, key):
        """照合用に同一端末の別名キー全体を返す (v1.27)。"""
        return bridge.device_alias_keys(
            key, self.heartbeat_list(), self.devices_reg_load(),
            self.all_devices())

    # ---------- メッセージボード (v1.21) ----------
    def messages_load(self):
        """保存済みのメッセージ (検証済み) を返す。"""
        return bridge.load_messages(self.messages_path)

    def _messages_known_devices(self):
        """対象端末の検証に使う既知デバイスキーの集合 (デバイス別
        天気の地域の一覧 + 既存メッセージで使われているキー)。"""
        known = set()
        try:
            for d in self.device_weather_status()["devices"]:
                known.add(d["key"])
        except Exception:
            pass
        for m in self.messages_load():
            known.update(m.get("devices") or [])
        return known

    def messages_status(self):
        """メッセージ一覧と既知デバイス、現在時刻を返す。"""
        return {"messages": self.messages_load(),
                "devices": self.device_weather_status()["devices"],
                "now": int(time.time())}

    @staticmethod
    def _parse_dt(v):
        """日時入力 → UNIX時間 (秒)。数値 (秒) でも ISO形式
        ("2026-11-24T18:00" 等、 naive はローカル時刻として解釈)
        でもよい。解釈できなければ ValueError。"""
        if isinstance(v, (int, float)):
            return int(v)
        s = str(v or "").strip()
        if not s:
            raise ValueError("日時が指定されていません")
        try:
            return int(float(s))
        except ValueError:
            pass
        from datetime import datetime
        try:
            dt = datetime.fromisoformat(s)
        except ValueError:
            raise ValueError(f"日時の形式が不正です: {s}")
        return int(dt.timestamp())

    def _messages_write(self, msgs):
        bridge.atomic_write_text(
            self.messages_path,
            json.dumps(msgs, ensure_ascii=False, indent=1))

    def messages_save(self, req):
        """メッセージの追加・編集・削除・有効切替。検証エラーは
        ValueError (呼び出し側で 400 + JSON にする)。"""
        if not isinstance(req, dict):
            raise ValueError("リクエストが不正です")
        action = str(req.get("action") or "")
        msgs = self.messages_load()
        if action == "delete":
            mid = str(req.get("id") or "")
            kept = [m for m in msgs if m["id"] != mid]
            if len(kept) == len(msgs):
                raise ValueError("メッセージが見つかりません")
            self._messages_write(kept)
            return self.messages_status()
        if action == "toggle":
            mid = str(req.get("id") or "")
            for m in msgs:
                if m["id"] == mid:
                    m["enabled"] = bool(req.get("enabled"))
                    self._messages_write(msgs)
                    return self.messages_status()
            raise ValueError("メッセージが見つかりません")
        if action != "upsert":
            raise ValueError("action が不正です")
        m = req.get("message")
        if not isinstance(m, dict):
            raise ValueError("message が不正です")
        text = str(m.get("text") or "").strip()
        if not text:
            raise ValueError("文字が入力されていません")
        if len(text) > bridge.MESSAGE_TEXT_MAX:
            raise ValueError(
                f"文字は {bridge.MESSAGE_TEXT_MAX} 文字までです")
        start = self._parse_dt(m.get("start"))
        end = self._parse_dt(m.get("end"))
        if end <= start:
            raise ValueError("終了日時は開始日時より後にしてください")
        devs_in = m.get("devices")
        if devs_in is None:
            devs_in = []
        if not isinstance(devs_in, list):
            raise ValueError("devices の形式が不正です")
        known = self._messages_known_devices()
        devs = []
        for d in devs_in:
            d = str(d).strip()
            if d and d in known and d not in devs:
                devs.append(d)
        if devs_in and not devs:
            raise ValueError("対象端末が既知の端末にありません")
        mid = str(m.get("id") or "")
        clean = {"id": mid, "text": text, "start": start, "end": end,
                 "devices": devs,
                 "enabled": bool(m.get("enabled", True)),
                 "merge_weather": bool(m.get("merge_weather", False))}
        if mid and any(x["id"] == mid for x in msgs):
            msgs = [clean if x["id"] == mid else x for x in msgs]
        else:
            clean["id"] = (f"m{int(time.time() * 1000):x}"
                           f"{random.randint(0, 0xffff):04x}")
            msgs.append(clean)
        self._messages_write(bridge.sanitize_messages(msgs))
        return self.messages_status()

    def strip_preview(self, params, text_marker, merge_weather):
        """帯だけのプレビュー PNG を作る。描画は本番の帯描画
        (bridge.render_band_strip → パック → render_preview で帯の
        行だけ切り出し) と同一経路で、プレビューと実表示が食い違わ
        ない。text_marker が文字列なら未保存の入力文字で描き (マージ
        は merge_weather 引数)、None なら現在の帯の内容 (全端末対象
        で有効なメッセージ > 天気 > 無地) を描く。戻り値は
        (PNGバイト列, kind, 表示テキスト)。"""
        p = self._preview_params(params)
        panel = p["panel"]
        wx = None
        msg = None
        kind = "blank"
        disp_text = None
        if text_marker is not None:
            t = str(text_marker or "").strip()
            if t:
                msg = {"text": t,
                       "merge_weather": bool(merge_weather)}
                if msg["merge_weather"] and p.get("weather"):
                    wx = bridge.current_weather(p, self.wx_cache_path)
                kind = "merged" if wx else "message"
                disp_text = t
            elif p.get("weather"):
                wx = bridge.current_weather(p, self.wx_cache_path)
                kind = "weather" if wx else "blank"
        else:
            if p.get("msg_board"):
                cur = bridge.active_message(self.messages_load(), None)
                if cur:
                    msg = cur
                    disp_text = cur["text"]
                    if cur.get("merge_weather") and p.get("weather"):
                        wx = bridge.current_weather(p, self.wx_cache_path)
                    kind = "merged" if wx else "message"
            if msg is None and p.get("weather"):
                wx = bridge.current_weather(p, self.wx_cache_path)
                kind = "weather" if wx else "blank"
        pw, ph = bridge.PANELS[panel]
        bg, _fg = bridge.weather_colors(p)
        base = Image.new("RGB", (pw, ph), bg)
        data = bridge.dither_pack(base, panel, method="none", strength=0)
        if p["orientation"] != bridge.PANEL_NATIVE[panel]:
            # パネル本来と違う向き (縦設置など、v1.31): 回転帯を合成し、
            # viewer 座標へ戻してから帯の行範囲を切り出す (実機の
            # 見た目と一致させる)
            rotate = self._cycle_cfg()["portrait_rotate"]
            wfile = bridge.band_file_build(
                panel, p, wx=wx, msg=msg, generated=int(time.time()),
                orientation=p["orientation"], portrait_rotate=rotate)
            if wfile:
                data = bridge.weather_file_composite(data, wfile)
            img = bridge.render_preview(data, panel)
            img = img.rotate(-rotate, expand=True)
            sh = bridge.weather_strip_height(panel, p)
            vw, vh = img.size
            y0, y1 = ((0, sh) if p.get("weather_pos") == "top"
                      else (vh - sh, vh))
            img = img.crop((0, y0, vw, y1))
            if y1 - y0 < 100:
                img = img.resize((vw * 2, (y1 - y0) * 2), Image.NEAREST)
            buf = io.BytesIO()
            img.save(buf, "PNG")
            return buf.getvalue(), kind, disp_text
        data = bridge.apply_band_patch(data, panel, p, wx=wx, msg=msg)
        img = bridge.render_preview(data, panel)
        y0, y1 = bridge.weather_strip_rows(panel, p)
        img = img.crop((0, y0, pw, y1))
        if y1 - y0 < 100:
            img = img.resize((pw * 2, (y1 - y0) * 2), Image.NEAREST)
        buf = io.BytesIO()
        img.save(buf, "PNG")
        return buf.getvalue(), kind, disp_text

    def _entry_fw(self, entry):
        """送信先エントリ → (ハートビート名, FW版数, デバイスID)。
        ハートビートのIP対応付け (今すぐ配信と同じ仕組み) で引く。
        v1.28.2: IP対応付けできない場合は、同一端末グループから
        確定したデバイスIDでハートビートを引き直す (送信元IPが
        変わった・対応付けの材料が別名側にある場合の保険)。"""
        hbs = bridge.load_heartbeats(self.hb_path)
        name, data = bridge.heartbeat_for_entry(entry, hbs)
        if not data:
            did = self._entry_device_id(entry)
            if did:
                n2 = bridge.heartbeat_name_for_device_id(did, hbs)
                if n2:
                    name = n2
                    data = (hbs.get(n2) or {}).get("data") or {}
        return name, str(data.get("fw") or ""), str(data.get("device_id") or "")

    def _entry_device_id(self, entry):
        """エントリと同一物理端末のデバイスIDを、自サーバーの記録
        (フィード接触記録 feed_devices.json とプル型のデバイス登録)
        から引く。帯画面のグループ化 (v1.27) と同じ別名集合を使い、
        グループの別名に含まれる既知のデバイスIDを返す。無ければ ""。"""
        try:
            aliases = set(self._group_for_key(entry)["aliases"])
        except Exception:
            aliases = {entry}
        ids = set()
        try:
            d = json.loads(
                bridge.read_text_with_fallback(self.feed_devices_path))
            if isinstance(d, dict):
                ids.update(str(k) for k in d)
        except Exception:
            pass
        for rec in self.devices_reg_load():
            if rec.get("kind") == "pull" and rec.get("device_id"):
                ids.add(str(rec["device_id"]))
        for a in sorted(aliases):
            if a in ids:
                return a
        return ""

    @staticmethod
    def _hb_data_for(entry, hbs, did=""):
        """ハートビート記録の集合から、エントリに対応する端末の
        data を引く。IP対応付け → デバイスID → エントリのホスト名を
        名前解決して送信元IPと照合 (DDNS名のエントリ用) の順に試す。
        見つからなければ {}。"""
        _n, data = bridge.heartbeat_for_entry(entry, hbs)
        if data:
            return data
        if did:
            n2 = bridge.heartbeat_name_for_device_id(did, hbs)
            if n2:
                return (hbs.get(n2) or {}).get("data") or {}
        try:
            import socket
            from urllib.parse import urlsplit
            host = urlsplit(
                entry if "//" in entry else "//" + entry).hostname or ""
            if not host:
                return {}
            ips = set()
            for _fam, _t, _p, _c, sa in socket.getaddrinfo(host, None):
                ips.add(str(sa[0]).lower())
            if not ips:
                return {}
            for rec in (hbs or {}).values():
                if not isinstance(rec, dict):
                    continue
                d = rec.get("data") or {}
                cand = {str(rec.get("ip") or "").lower(),
                        str(d.get("ipv4") or "").lower(),
                        str(d.get("ipv6") or "").lower()}
                if ips & cand:
                    return d
        except Exception:
            pass
        return {}

    def _resolve_fw(self, entry):
        """帯プッシュ用に端末の FW 版数をできる限り確定する。
        (FW版数, デバイスID) を返し、確定できなければ版数は ""。
        順に試す: 自サーバーのハートビート (IP対応付け・デバイスID
        経由) → 連携先のハートビート (同じ引き方) → 端末本体の
        /api/status (デバイス状態の確認と同じ問い合わせ)。
        端末がハートビートを連携先へだけ送っている構成 (HA に記録が
        無い) でも、連携先の記録か本体への問い合わせで確定できる。"""
        _name, fw, devid = self._entry_fw(entry)
        if fw:
            return fw, devid
        did = devid or self._entry_device_id(entry)
        data = self._hb_data_for(
            entry, bridge.load_heartbeats(self.hb_path), did)
        if data:
            return (str(data.get("fw") or ""),
                    str(data.get("device_id") or "") or did)
        if self.peer_url:
            try:
                obj = self.relay_heartbeats(timeout=8)
                phbs = {}
                for item in obj.get("devices") or []:
                    phbs[str(item.get("name") or "")] = {
                        "ip": item.get("ip", ""),
                        "data": item.get("data") or {}}
                data = self._hb_data_for(entry, phbs, did)
                if data:
                    return (str(data.get("fw") or ""),
                            str(data.get("device_id") or "") or did)
            except Exception:
                pass
        try:
            import requests as _rq
            url, _panel = device_parts(entry)
            headers = {"X-API-Token": self.token} if self.token else {}
            r = _rq.get(url.rstrip("/") + "/api/status",
                        headers=headers, timeout=8)
            if r.status_code == 200:
                j = r.json()
                return (str(j.get("fw") or ""),
                        str(j.get("device_id") or "") or did)
        except Exception:
            pass
        return "", did

    def _device_wx(self, keys, adj):
        """端末の地域の天気と取得時刻。デバイス別設定があればその
        地域、無ければ全体設定。"""
        ent = bridge.device_weather_entry(self.device_weather_load(), keys)
        if ent is None:
            wx = bridge.current_weather(adj, self.wx_cache_path)
            fetched = 0
            try:
                c = json.loads(bridge.read_text_with_fallback(self.wx_cache_path))
                fetched = int(float(c.get("fetched", 0)))
            except Exception:
                pass
            return wx, fetched or (int(time.time()) if wx else 0)
        lat, lon = bridge.device_latlon(ent, adj, self.geo_cache_path)
        return bridge.current_weather_at(lat, lon, self.loc_cache_path)

    def _band_for(self, entry, adj):
        """端末向けの帯内容 (msg, wx, fetched) を決める。有効な
        メッセージ (マスターON時) があれば天気より優先し、その
        merge_weather が ON のときだけ天気も取り込む。メッセージが
        無ければ従来どおり端末の地域の天気 (天気OFFなら None)。"""
        keys = [entry]
        if entry:
            keys = self._alias_keys(entry)
        if adj.get("msg_board"):
            msg = bridge.active_message(self.messages_load(), keys)
            if msg:
                if msg.get("merge_weather") and adj.get("weather"):
                    wx, fetched = self._device_wx(keys, adj)
                    return msg, wx, fetched
                return msg, None, 0
        if adj.get("weather"):
            wx, fetched = self._device_wx(keys, adj)
            return None, wx, fetched
        return None, None, 0

    def _patch_weather(self, data, panel, adj, entry=None):
        """端末へ送る写真バイト列。v1.22 でサーバー側の帯合成
        (スプライス) を廃止したため、常に土台のまま (帯なし) 返す。
        帯は _send_weather_file が帯ファイルとして別に送り、端末側で
        写真の上に合成する。画面上のプレビューだけは従来どおり
        合成した見た目を表示する (preview / strip_preview 側の処理で、
        配信には使わない)。"""
        return data

    def _send_weather_file(self, entry, adj, fw_hint=""):
        """FW v2.11 以上の端末へ帯ファイルだけを送る (v1.18天気 /
        v1.21メッセージ / v1.22端末別 ON/OFF)。対象外・帯が不要な
        設定・予報が無い場合は何もしない。戻り値は結果表示に付け
        足す文字列 (無ければ空)。メッセージも天気も無いがボードに
        登録がある場合は、期間終了後に端末へ残ったメッセージを消す
        ため無地の帯を送る。端末別の帯表示が OFF の端末 (v1.22) に
        は帯ファイルを送らず、代わりに無地の帯を1回送って端末に
        残った帯を即座に消す。全面モード (band_overlay, v1.24) では
        どちらの消去も、無地で写真の端を覆わないよう、生成時刻が
        過去 (鮮度切れ) の帯ファイルを送る方法に替える (端末は
        描画時に鮮度切れと判定して合成しない)。
        fw_hint (v1.28.2): 呼び出し側 (帯プッシュ) が連携先の記録や
        本体への問い合わせで確定した FW 版数。自サーバーのハート
        ビートから引けない場合の版数判定に使う。通常サイクルの
        呼び出しは渡さない (従来どおり自サーバーの記録で判定)。"""
        if not (adj.get("weather") or adj.get("msg_board")):
            return ""
        name, fw, devid = self._entry_fw(entry)
        if fw_hint:
            fw = fw_hint
        if not bridge.fw_device_side(fw):
            return ""
        url, panel = device_parts(entry)
        # v1.31: 帯の向きは通常サイクルと同じ解決 (運用設定優先) で渡す
        cfg = self._cycle_cfg()
        ori_kw = {"orientation": cfg["orientation"],
                  "portrait_rotate": cfg["portrait_rotate"]}
        if not self._band_on(entry):
            if adj.get("band_overlay"):
                wfile = bridge.band_expire_file_build(panel, adj, **ori_kw)
                label = "帯の消去"
            else:
                wfile = bridge.band_file_build(
                    panel, adj, blank=True,
                    generated=bridge.strip_generated(
                        int(time.time()),
                        refresh_sec=bridge.weather_refresh_sec(adj)),
                    **ori_kw)
                label = "無地の帯"
            if wfile is None:
                return ""
            try:
                bridge.push_weather_to_esp32(url, wfile, token=self._push_token(entry))
                return f" (帯表示OFFのため{label}を送信しました)"
            except Exception as e:
                return f" ({label}の送信に失敗: {str(e)[:60]})"
        msg, wx, fetched = self._band_for(entry, adj)
        blank = (msg is None and wx is None and adj.get("msg_board")
                 and not adj.get("weather")
                 and bool(self.messages_load()))
        if msg is None and wx is None and not blank:
            if adj.get("weather"):
                return " (帯ファイル: 予報を取得できず未送信)"
            return ""
        base = int(fetched or 0)
        if msg is not None:
            base = max(base, int(msg["start"]))
        if blank and adj.get("band_overlay"):
            # 全面モードの残帯消去は生成時刻が過去の帯ファイルで
            wfile = bridge.band_expire_file_build(panel, adj, **ori_kw)
        else:
            wfile = bridge.band_file_build(
                panel, adj, wx=wx, msg=msg, blank=blank,
                generated=bridge.strip_generated(
                    base, refresh_sec=bridge.weather_refresh_sec(adj)),
                **ori_kw)
        if wfile is None:
            return " (帯ファイル: 作成できませんでした)"
        try:
            bridge.push_weather_to_esp32(url, wfile, token=self._push_token(entry))
            return " (帯ファイルも送信しました)"
        except Exception as e:
            return f" (帯ファイルの送信に失敗: {str(e)[:60]})"

    # ---------- 今すぐ配信 (v1.15) ----------
    def _cycle_cfg(self):
        """bridge.py のサイクル設定のうち state キーと候補選定に関わるもの。
        run_* が base_cfg 経由で渡す。無い場合は bridge.py の既定値を使う。
        運用設定 (v1.16) で panels / burst_window_sec が指定されていれば、
        bridge.py の通常サイクルと同じくそちらを優先する。
        v1.19: 変換系 (fit / aspect / orientation / portrait_rotate) も
        運用設定を優先する。"""
        bc = self.base_cfg or {}
        videos = bc.get("videos") if bc.get("videos") in ("skip", "poster") else "skip"
        aspect = bc.get("aspect") if bc.get("aspect") in (
            "all", "portrait", "landscape") else "all"
        panels = [p for p in bridge.PANELS if p in (bc.get("panels") or [])]
        if not panels:
            panels = list(bridge.PANELS)
        fit = bc.get("fit") if bc.get("fit") in ("blur", "fit", "crop") else "blur"
        try:
            burst = int(bc.get("burst_window_sec", 30))
        except Exception:
            burst = 30
        ops = self.ops_load()
        if ops.get("panels"):
            panels = ops["panels"]
        if "burst_window_sec" in ops:
            burst = ops["burst_window_sec"]
        if ops.get("fit") in ("blur", "fit", "crop"):
            fit = ops["fit"]
        if ops.get("aspect") in ("all", "portrait", "landscape"):
            aspect = ops["aspect"]
        ori = bc.get("orientation", "landscape")
        if ori not in ("landscape", "portrait"):
            ori = "landscape"
        if ops.get("orientation") in ("landscape", "portrait"):
            ori = ops["orientation"]
        try:
            rotate = int(bc.get("portrait_rotate", -90))
        except Exception:
            rotate = -90
        if "portrait_rotate" in ops:
            rotate = ops["portrait_rotate"]
        return {"videos": videos, "aspect": aspect, "panels": panels,
                "fit": fit, "burst": burst, "orientation": ori,
                "portrait_rotate": rotate}

    def _preview_params(self, params):
        """プレビュー系 (パネルプレビュー / 帯プレビュー / プレビュー
        配信 / アップロード送信) のパラメータ解決 (v1.30.2)。
        実配信 (bridge.main が ops を最優先する) と同じく、運用設定に
        orientation があればそちらを最優先する。以前は sanitize の
        結果 (リクエスト値 / 保存値 / 基本値) だけを見ていたため、
        運用設定で縦設置にしてもプレビューが横のままだった。
        運用設定が未指定なら従来どおりリクエスト/保存値が効く。
        portrait_rotate は呼び出し側が _cycle_cfg() 経由で既に
        運用設定優先になっているため、ここでは扱わない。"""
        p = sanitize(params, self.base_cfg)
        ops = self.ops_load()
        if ops.get("orientation") in ("landscape", "portrait"):
            p["orientation"] = ops["orientation"]
        return p

    def _bridge_adj(self):
        """bridge.main が組み立てる adj と同じ dict を再現する
        (CLI既定に adjust.json の保存値を ADJUST_KEYS だけ重ねたもの)。
        state キーのハッシュが通常サイクルと一致するために必要。
        fit の基準は運用設定を混ぜない基本値 (bridge.main の adj と同じ)。
        運用設定の fit は _setting_key 側で head にだけ効かせる。"""
        bc = self.base_cfg or {}
        base_fit = bc.get("fit") if bc.get("fit") in (
            "blur", "fit", "crop") else "blur"
        adj = {"dither": "floyd", "strength": 1.0, "brightness": 0,
               "contrast": 1.0, "saturation": 1.0, "gamma": 1.0,
               "fit": base_fit}
        saved = load_settings(self.settings_path)
        for k in bridge.ADJUST_KEYS:
            if k in saved:
                adj[k] = saved[k]
        return adj

    def _setting_key(self, adj):
        """bridge.main の setting_key と同じ文字列を組み立てる
        (組み立ては bridge.make_setting_key を正とする)。
        fit は bridge.main と同じ優先順位 (運用設定 > 調整ファイル >
        基本値) にするため、運用設定があればそちらを使う。"""
        cfg = self._cycle_cfg()
        ops = self.ops_load()
        fit = ops.get("fit") or adj.get("fit", cfg["fit"])
        return bridge.make_setting_key(
            adj, fit, cfg["orientation"],
            cfg["videos"], cfg["aspect"], cfg["panels"],
            portrait_rotate=cfg["portrait_rotate"])

    def _state_load(self):
        try:
            return bridge.load_state(self.state_path)
        except Exception:
            return set()

    def _state_record(self, entry, base_key):
        """今すぐ配信した写真を seen.json に記録する (端末プレフィックス付き)。
        seen_pull.json がある構成 (both/pull) では基本キーも入れて、
        プル側のスプールにも同じ写真が入らないようにする。"""
        with self._lock:
            done = self._state_load()
            done.add(f"{entry}||{base_key}")
            bridge.save_state(self.state_path, done)
            pull_path = self.settings_path.parent / "seen_pull.json"
            if pull_path.is_file():
                try:
                    pdone = bridge.load_state(pull_path)
                    pdone.add(base_key)
                    bridge.save_state(pull_path, pdone)
                except Exception:
                    pass

    def push_entry_for(self, hb_data):
        """ハートビートの送信元IP (ipv4/ipv6) から登録デバイスのエントリを
        引く。対応付けできなければ None (プル専用・URL不明の扱い)。"""
        ips = {str(hb_data.get("ipv4") or ""), str(hb_data.get("ipv6") or "")}
        ips.discard("")
        if not ips:
            return None
        from urllib.parse import urlparse
        for entry in self.all_devices():
            url, _panel = device_parts(entry)
            host = urlparse(url).hostname or ""
            if host and host in ips:
                return entry
        return None

    def push_now(self, entry):
        """登録端末へ「次の写真」を即時Pushする。

        候補の並び・除外 (動画/向き/連射)・state キーは bridge.py の通常
        サイクル (mode=new) と同じ規則。未配信があればその先頭、無ければ
        ローテーションの先頭に戻る。配信できたら seen.json に記録するので、
        次の通常サイクルで同じ写真は再送されない。"""
        if entry not in self.all_devices():
            raise ValueError(f"未登録の送信先です: {entry}")
        url, panel = device_parts(entry)
        cfg = self._cycle_cfg()
        adj = self._bridge_adj()
        skey = self._setting_key(adj)
        # 候補は bridge.device_album_items で集める。デバイス別アルバムが
        # 設定された端末ではそのアルバムだけが候補になる (v1.17)。
        # v1.27: 設定キーは同一端末の別名のどれでもよい
        _albums = self.device_albums_load()
        sources = None
        for _k in self._alias_keys(entry):
            if _albums.get(_k):
                sources = _albums[_k]
                break
        sources = sources or self.album_urls
        try:
            items = bridge.device_album_items(sources)
        except Exception:
            items = []
        if not items:
            raise ValueError("アルバムを取得できませんでした、"
                             "または写真がありません")
        cand = []  # (基本キー, (kind, ref, ts, w, h))
        for pid, kind, ref, ts, w, h, is_video in items:
            if is_video and cfg["videos"] == "skip":
                continue
            cand.append((f"{pid}|{skey}", (kind, ref, ts, w, h)))
        if cfg["aspect"] != "all":
            def _ok(c):
                w, h = c[1][3], c[1][4]
                if not w or not h or w == h:
                    return True
                return h > w if cfg["aspect"] == "portrait" else w > h
            cand = [c for c in cand if _ok(c)]
        bcand, _nb = bridge.burst_filter(
            [(k, v[0], v[1], v[2]) for k, v in cand], cfg["burst"])
        keep = {c[0] for c in bcand}
        cand = [c for c in cand if c[0] in keep]
        if not cand:
            raise ValueError("配信できる写真がありません")
        with self._lock:
            done = self._state_load()
            peer_keys = self.peer_seen_load()

        def delivered(base_key):
            return (f"{entry}||{base_key}" in done or base_key in done
                    or base_key in peer_keys)

        pick = next((c for c in cand if not delivered(c[0])), None)
        wrapped = pick is None
        if wrapped:
            pick = cand[0]
        base_key, (kind, ref, ts, _w, _h) = pick
        pid = base_key.split("|", 1)[0]
        if kind == "video_file":
            img = bridge.video_frame_from_file(Path(ref))
            if img is None:
                raise ValueError("動画のフレームを取り出せませんでした")
        elif ref.startswith("http"):
            raw = requests.get(ref + "=w1600", timeout=30).content
            img = Image.open(io.BytesIO(raw))
        else:
            img = Image.open(ref)
        stamp = bridge.build_stamp_text(img, ts, adj, self.geo_cache_path)
        stem, _dt = bridge.photo_stem(pid, img, ts)
        img = img.convert("RGB")
        ops = self.ops_load()
        eff_fit = ops.get("fit") or adj.get("fit", cfg["fit"])
        data = bridge.convert_to_bin(
            img, fit=eff_fit, orientation=cfg["orientation"],
            portrait_rotate=cfg["portrait_rotate"],
            panel=panel, adj=adj, stamp_text=stamp)
        data = self._patch_weather(data, panel, adj, entry=entry)
        r = self._push_one(url, data,
                           name=self._push_name(entry, url, panel, stem), entry=entry)
        if not r["ok"]:
            return {"ok": False, "device": entry, "detail": r["detail"]}
        self._state_record(entry, base_key)
        extra = self._send_weather_file(entry, adj)
        return {"ok": True, "device": entry, "photo": pid,
                "wrapped": wrapped,
                "detail": r["detail"] + (f" (写真 {pid})" if pid else "")
                + extra}

    # ---------- リモート管理 (v1.15) ----------
    def remote_heartbeats(self):
        """GET /api/remote/heartbeats の本体。/heartbeats 画面と同内容を
        JSON で返す (お気に入り状態と、対応付けできた送信先エントリ付き)。"""
        now = time.time()
        favs = self.favorites_load()
        out = []
        data = self.heartbeat_list()
        for name in sorted(data):
            e = data[name]
            d = e.get("data") or {}
            at = float(e.get("received_at") or 0)
            cur = str(d.get("current", "") or "").lstrip("/")
            out.append({
                "name": name, "received_at": at, "ip": e.get("ip", ""),
                "stale": (now - at) > AdjustUI.HB_STALE_SEC if at else True,
                "data": d,
                "favorite": bool(cur.endswith(".bin") and cur in favs),
                "push_entry": self.push_entry_for(d),
            })
        # version (v1.20): /remote 画面で相手側の版数を表示するため。
        # 旧版はこのフィールドを返さないので、受け側は「不明 (旧版)」
        # と表示する (後方互換)。
        return {"devices": out, "version": bridge.VERSION}

    def _remote_call(self, method, path, body=None, timeout=15, files=None):
        """連携先 (peer_url) の調整WebUIへ X-API-Token 付きで中継する。
        戻り値: (HTTPステータス, JSON dict)。接続失敗は例外にする。"""
        import requests as _rq
        tok = self.peer_token or self.token
        headers = dict(self.peer_extra_headers)
        if tok:
            headers["X-API-Token"] = tok
        r = _rq.request(method, self.peer_url + path, json=body,
                        files=files, headers=headers, timeout=timeout)
        try:
            obj = r.json()
        except Exception:
            obj = {"error": f"HTTP {r.status_code} (応答がJSONではありません)"}
        return r.status_code, obj

    def _relay_guard(self):
        if not self.peer_url:
            raise ValueError("peer_url が未設定です (アドオン設定 / PEER_URL)")

    # ---------- 報告+キュー方式 (v1.41) ----------
    def _inbox_mode(self):
        """直接中継ではなく報告+キューで連携する状態か。"""
        return self.peer_inbox and not self.peer_url

    def _peer_queue_load(self):
        q = bridge.load_json_file(self.peer_queue_path, None)
        if not isinstance(q, dict):
            q = {}
        if not isinstance(q.get("pending"), list):
            q["pending"] = []
        if not isinstance(q.get("history"), list):
            q["history"] = []
        return q

    def _peer_queue_save(self, q):
        bridge.atomic_write_text(
            self.peer_queue_path,
            json.dumps(q, ensure_ascii=False, indent=1))

    def peer_enqueue(self, kind, params):
        """リモート画面の操作をキューへ入れる (inbox モード)。"""
        import uuid
        op = {"id": uuid.uuid4().hex[:12], "kind": kind,
              "params": params or {}, "requested_at": time.time()}
        with self._peer_lock:
            q = self._peer_queue_load()
            q["pending"].append(op)
            q["pending"] = q["pending"][-50:]
            self._peer_queue_save(q)
        # v1.44.1: 通信履歴 (キュー追加もサーバー間連携の記録に残す)
        dev = (params or {}).get("device") or "HA"
        self.comms_record(str(dev), "peer_op", True,
                          f"キュー追加: {kind}")
        return op

    def peer_store_report(self, report):
        """連携先からの報告を保存し、結果を取り込み、未完了の
        キューを返す (POST /api/peer/report の本体)。"""
        report = report if isinstance(report, dict) else {}
        with self._peer_lock:
            q = self._peer_queue_load()
            for r in report.get("results") or []:
                if not isinstance(r, dict):
                    continue
                rid = str(r.get("id", ""))
                op = next((o for o in q["pending"] if o["id"] == rid),
                          None)
                if op is None:
                    continue
                q["pending"].remove(op)
                q["history"].append({
                    **op, "ok": bool(r.get("ok")),
                    "detail": str(r.get("detail", ""))[:300],
                    "finished_at": time.time()})
            q["history"] = q["history"][-20:]
            self._peer_queue_save(q)
            # v1.44: 実行された連携操作を通信履歴へ (出典は HA)
            for r in report.get("results") or []:
                if not isinstance(r, dict):
                    continue
                op = next((o for o in q["history"]
                           if o["id"] == str(r.get("id", ""))), None)
                if op is not None:
                    dev = str((op.get("params") or {}).get("device")
                              or "HA")
                    self.comms_record(
                        dev, "peer_op", bool(r.get("ok")),
                        f"{op.get('kind', '')}: "
                        f"{str(r.get('detail', ''))[:120]}")
            saved = {"received_at": time.time(),
                     "version": str(report.get("version", "")),
                     "heartbeats": report.get("heartbeats") or {},
                     "spool": report.get("spool") or [],
                     # v1.44: 連携先の通信履歴 (履歴画面で出典つき表示)
                     "comms": report.get("comms") or {}}
            # v1.44.1: 通信履歴 (連携先の版数が変わったら報告受信を記録)
            _ver = str(report.get("version", ""))
            if _ver and self.peer_reported().get("version") != _ver:
                self.comms_record("HA", "peer", True,
                                  f"HA から報告を受信 (v{_ver})")
            # v1.55: 連携先のセルフ更新結果を取り込む。同じ結果
            # (同じ at) は繰り返し記録しない
            lsu = report.get("last_self_update")
            if isinstance(lsu, dict) and lsu.get("at"):
                saved["last_self_update"] = lsu
                prev_lsu = (self.peer_reported()
                            .get("last_self_update") or {})
                if str(lsu.get("at")) != str(prev_lsu.get("at")):
                    self.comms_record(
                        "HA", "peer", lsu.get("result") != "error",
                        "セルフ更新 (連携先): "
                        f"{lsu.get('from', '')} → {lsu.get('to', '')} "
                        f"[{lsu.get('result', '')}] "
                        f"{str(lsu.get('detail', ''))[:80]}")
            # v1.52: 上書きする前に前回の受信時刻を控える (再接続
            # ラウンドの判定に使う)
            prev_received = self.peer_reported().get("received_at")
            bridge.atomic_write_text(
                self.peer_report_path,
                json.dumps(saved, ensure_ascii=False))
            # v1.43: 設定の自動同期と生成物ミラーのための付随情報
            pull, push = self._peer_config_sync(report, prev_received)
            if pull or push:
                detail = (
                    f"設定同期: 主系→連携先 {','.join(pull) or '-'} / "
                    f"連携先→主系 {','.join(push) or '-'}")
                if getattr(self, "_last_sync_reconnect", False):
                    detail += " (再接続: 報告側優先)"
                self.comms_record("HA", "peer", True, detail)
            # v1.54: ファーム登録の自動同期 (設定同期と並べて評価)。
            # 新規操作はこの応答の ops へ足して連携先へ渡す
            fw_events, fw_ops = self._peer_fw_sync(report)
            for ev in fw_events:
                self.comms_record("HA", "peer", True, ev)
            return {"ops": list(q["pending"]) + fw_ops,
                    "config_pull": pull, "config_push": push,
                    "spool_files": self.spool_files_manifest(),
                    "album_cache": {
                        "fetched_at": self.album_cache_fetched_at()}}

    # ---------- 設定の自動同期・生成物ミラー (v1.43) ----------
    @staticmethod
    def _config_sha(data):
        raw = json.dumps(data, sort_keys=True, ensure_ascii=False,
                         default=str).encode()
        return hashlib.sha256(raw).hexdigest()[:16]

    def config_hashes(self):
        """同期対象の全種類について、現在値のハッシュを返す。"""
        out = {}
        for kind in CONFIG_SYNC_KINDS:
            try:
                out[kind] = self._config_sha(self.config_content(kind))
            except Exception:
                out[kind] = ""
        return out

    def _peer_config_sync(self, report, prev_received_at=None):
        """報告に含まれる設定ハッシュと自分の現在値を比べ、連携先へ
        送る種類 (pull) と連携先から受け取る種類 (push) を決める。
        こちら (主系) が変えた種類と、両方で食い違う種類は pull
        (こちら優先)。連携先だけが変えた種類は push で取り込む。
        連携先が送ってきた実データ (config_data) はここで適用する。
        v1.52: 前回の報告受信から PEER_RECONNECT_GAP_SEC を超えて
        途絶えた後の再接続ラウンドでは、両方で食い違う種類は報告側
        (途絶中に実際に稼働していた側) を優先して push にする。
        主系側のハッシュが版数更新などでユーザーの編集なしに動いた
        場合でも、途絶中の連携先の変更を上書きしないため。通常の
        ラウンド (途絶なし) は従来どおり主系優先。"""
        reconnect = False
        try:
            reconnect = prev_received_at is not None and \
                (time.time() - float(prev_received_at)) \
                > PEER_RECONNECT_GAP_SEC
        except Exception:
            reconnect = False
        self._last_sync_reconnect = reconnect
        for kind, data in (report.get("config_data") or {}).items():
            if kind in CONFIG_SYNC_KINDS and data is not None:
                try:
                    self.config_apply(kind, data)
                except Exception:
                    pass
        sync = bridge.load_json_file(self.peer_sync_path, None)
        if not isinstance(sync, dict) \
                or not isinstance(sync.get("kinds"), dict):
            sync = {"kinds": {}}
        mine = self.config_hashes()
        theirs = report.get("config") or {}
        pull, push = [], []
        for kind in CONFIG_SYNC_KINDS:
            m = mine.get(kind, "")
            t = str(theirs.get(kind, ""))
            last = sync["kinds"].get(kind, "")
            if not t:
                continue
            if m == t:
                sync["kinds"][kind] = m
            elif reconnect and m != last and t != last:
                # 再接続ラウンドの両側変更: 報告側を優先 (v1.52)
                push.append(kind)
            elif m != last:
                pull.append(kind)
            elif t != last:
                push.append(kind)
        bridge.atomic_write_text(
            self.peer_sync_path,
            json.dumps(sync, ensure_ascii=False))
        return pull, push

    def _peer_fw_sync(self, report):
        """報告に含まれる連携先のファーム登録状況と自分の登録を
        比べ、揃えるための操作をキューへ入れる (v1.54)。
        peer_store_report の _peer_lock 内から呼ばれる前提。
        戻り値は (通信履歴へ記録するイベント文字列のリスト,
        新しくキューへ入れた操作のリスト)。呼び出し側は新規操作を
        応答の ops へ足すこと (キューの読み込み時点ではまだ無い)。
        自分が新しい (または相手が未登録) なら fw_pull (相手が
        こちらから取得して登録)、相手が新しいなら fw_push (相手が
        こちらへ分割アップロードで登録)。同版で sha256 が違う
        異常ケースは主系 (こちら) を正として fw_pull に倒す。
        同じ操作がキューに残っている間は重ねて入れない。"""
        import uuid
        theirs = report.get("firmware")
        if not isinstance(theirs, dict):
            return [], []
        mine = self.fw_sync_status()
        q = self._peer_queue_load()
        pending = {(str(o.get("kind")),
                    str((o.get("params") or {}).get("board")))
                   for o in q["pending"]}
        events = []
        new_ops = []
        changed = False
        for board in FW_BOARDS:
            m = mine.get(board)
            t = theirs.get(board)
            if not isinstance(t, dict) or not t.get("version"):
                t = None
            if m and t and m["sha256"] \
                    and m["sha256"] == str(t.get("sha256") or ""):
                continue  # 同一内容 (同版・同 sha256)
            if m and t:
                direction = "pull" \
                    if fw_ver_key(m["version"]) \
                    >= fw_ver_key(t.get("version")) else "push"
            elif m:
                direction = "pull"
            elif t:
                direction = "push"
            else:
                continue
            kind = "fw_pull" if direction == "pull" else "fw_push"
            if (kind, board) in pending:
                continue
            op = {"id": uuid.uuid4().hex[:12], "kind": kind,
                  "params": {"board": board},
                  "requested_at": time.time()}
            q["pending"].append(op)
            new_ops.append(op)
            pending.add((kind, board))
            changed = True
            if direction == "pull":
                events.append(
                    f"ファーム同期: 主系→連携先 {board} {m['version']}")
            else:
                events.append(
                    f"ファーム同期: 連携先→主系 {board} "
                    f"{t.get('version')}")
        if changed:
            q["pending"] = q["pending"][-50:]
            self._peer_queue_save(q)
        return events, new_ops

    def spool_files_manifest(self):
        """スプール内の生成物 (.bin) の名前とサイズの一覧。"""
        out = []
        try:
            if self.spool_dir.is_dir():
                for f in sorted(self.spool_dir.glob("*.bin")):
                    out.append({"name": f.name,
                                "size": f.stat().st_size})
        except Exception:
            pass
        return out[:300]

    def spool_file_bytes(self, name):
        name = str(name or "")
        if name != Path(name).name or not name.endswith(".bin"):
            raise ValueError("bad name")
        p = self.spool_dir / name
        if not p.is_file():
            return None
        return p.read_bytes()

    def album_cache_fetched_at(self):
        try:
            data = bridge.load_json_file(
                self.settings_path.parent / bridge.ALBUM_CACHE_NAME,
                None)
            if isinstance(data, dict):
                return float(data.get("fetched_at", 0) or 0)
        except Exception:
            pass
        return 0.0

    def album_cache_text(self):
        try:
            return bridge.read_text_with_fallback(
                self.settings_path.parent / bridge.ALBUM_CACHE_NAME)
        except Exception:
            return None

    def peer_reported(self):
        rep = bridge.load_json_file(self.peer_report_path, None)
        return rep if isinstance(rep, dict) else {}

    def peer_queue_status(self):
        with self._peer_lock:
            q = self._peer_queue_load()
        rep = self.peer_reported()
        return {"pending": q["pending"], "history": q["history"],
                "reported_at": rep.get("received_at"),
                "peer_version": rep.get("version", "")}

    def relay_heartbeats(self, timeout=15):
        if self._inbox_mode():
            rep = self.peer_reported()
            hb = rep.get("heartbeats") or {}
            return {"devices": hb.get("devices", []),
                    "version": hb.get("version"),
                    "reported_at": rep.get("received_at")}
        self._relay_guard()
        code, obj = self._remote_call("GET", "/api/remote/heartbeats",
                                      timeout=timeout)
        if code != 200:
            raise ValueError(f"連携先から取得できませんでした (HTTP {code}): "
                             f"{obj.get('error', '')}")
        return obj

    def _own_compare_values(self):
        """差分比較用の自サーバーの値 (小文字キー -> 文字列) と比較元の表示名。
        単体版は自分の .env、アドオン版は base_cfg (アドオン設定由来)。"""
        if self.env_file is not None and self.env_file.is_file():
            vals = {}
            for line in bridge.read_text_with_fallback(self.env_file).splitlines():
                s = line.strip()
                if s and not s.startswith("#") and "=" in s:
                    k, v = s.split("=", 1)
                    vals[k.strip().lower()] = v.strip()
            return vals, "このサーバーの .env"
        bc = self.base_cfg or {}
        vals = {}
        for k, v in bc.items():
            if isinstance(v, (list, tuple)):
                vals[str(k).lower()] = ",".join(str(x) for x in v)
            elif v is not None:
                vals[str(k).lower()] = str(v)
        return vals, "このサーバーのアドオン設定"

    @staticmethod
    def _values_equal(a, b):
        """値の比較。整数化できるものは整数で、カンマ区切りは順序を無視して
        比較する (表記ゆれで相違扱いにしないため)。"""
        a, b = str(a).strip(), str(b).strip()
        if a == b:
            return True
        try:
            return int(a) == int(b)
        except ValueError:
            pass
        if "," in a and "," in b:
            return (sorted(x.strip() for x in a.split(","))
                    == sorted(x.strip() for x in b.split(",")))
        return False

    def relay_env_get(self):
        if self._inbox_mode():
            return {"available": False, "version": bridge.VERSION,
                    "entries": [],
                    "reason": "報告+キュー方式では .env は扱いません。"
                              "設定は連携先の画面で変更してください。"}
        self._relay_guard()
        code, obj = self._remote_call("GET", "/api/remote/env", timeout=15)
        if code != 200:
            raise ValueError(f"連携先から取得できませんでした (HTTP {code}): "
                             f"{obj.get('error', '')}")
        # 差分強調 (v1.16): 対応する自サーバーの値と突き合わせ、異なる
        # entries に diff / own_value を付ける。対応が無いキーは付けない。
        if obj.get("available") and isinstance(obj.get("entries"), list):
            own, src_label = self._own_compare_values()
            for e in obj["entries"]:
                k = str(e.get("key", "")).lower()
                if k in own:
                    e["own_value"] = own[k]
                    e["diff"] = not self._values_equal(e.get("value", ""),
                                                       own[k])
            obj["compare_note"] = f"比較元: {src_label} の対応する値"
        return obj

    def relay_env_post(self, values, restart):
        self._relay_guard()
        try:
            code, obj = self._remote_call(
                "POST", "/api/remote/env",
                body={"values": values or {}, "restart": bool(restart)},
                timeout=30)
        except Exception as e:
            # 再起動を伴う保存では応答が切れることがある。成功扱いになり得る
            note = ("再起動を伴う保存のため応答が切れました。保存・再起動が"
                    "行われた可能性があります。少し待ってから確認してください"
                    ) if restart else f"連携先へ接続できませんでした: {str(e)[:100]}"
            return {"ok": not restart, "unknown": bool(restart), "detail": note}
        if code != 200:
            raise ValueError(f"連携先で保存できませんでした (HTTP {code}): "
                             f"{obj.get('error', '')}")
        return obj

    def relay_update(self, b64):
        """zip更新を連携先へ中継する (v1.26: 分割送信)。

        フォント同梱で約3.4MBになった zip を一括 multipart で送ると、
        連携先までのプロキシが HTML のエラー応答を返すなどして失敗した
        ため、ファームウェア登録の中継と同じ 192KB チャンクで
        /api/remote/update/chunk へ順に送る。連携先が旧版 (分割受信に
        未対応で 404) の場合は、従来の一括 multipart にフォールバック
        する。連携先は更新後に再起動するため、最終応答が切れた場合は
        従来どおり「行われた可能性がある」結果 (unknown) を返す。"""
        self._relay_guard()
        raw = base64.b64decode(b64 or "")
        if not raw:
            raise ValueError("zipデータが空です")
        if len(raw) > self.UPDATE_MAX_ZIP:
            raise ValueError(f"zipが大きすぎます ({len(raw)} bytes)")
        import random as _rnd
        uid = (time.strftime("%H%M%S")
               + f"{_rnd.randint(0, 0xffffff):06x}")
        chunk = self.UPDATE_RELAY_CHUNK
        total = max(1, (len(raw) + chunk - 1) // chunk)
        final = None
        try:
            for i in range(total):
                part = raw[i * chunk:(i + 1) * chunk]
                code, obj = self._remote_call(
                    "POST", "/api/remote/update/chunk",
                    body={"upload_id": uid, "index": i, "total": total,
                          "size": len(raw),
                          "data": base64.b64encode(part).decode()},
                    timeout=60)
                if code == 404 and i == 0:
                    return self._relay_update_oneshot(raw)
                if code != 200 or not obj.get("ok"):
                    raise ValueError(
                        f"連携先で更新できませんでした (HTTP {code}, "
                        f"チャンク {i + 1}/{total}): {obj.get('error', '')}")
                if obj.get("complete"):
                    final = obj
        except ValueError:
            raise
        except Exception as e:
            return {"ok": True, "unknown": True,
                    "detail": "応答が切れました。更新と再起動が行われた可能性が"
                              f"あります。少し待ってから確認してください ({str(e)[:80]})"}
        if final is None:
            raise ValueError("連携先から更新完了の応答がありませんでした")
        return final

    def _relay_update_oneshot(self, raw):
        """旧版の連携先向けの一括 multipart 送信 (フォールバック)。"""
        files = {"file": ("update.zip", raw, "application/zip")}
        try:
            code, obj = self._remote_call("POST", "/api/remote/update",
                                          files=files, timeout=30)
        except Exception as e:
            return {"ok": True, "unknown": True,
                    "detail": "応答が切れました。更新と再起動が行われた可能性が"
                              f"あります。少し待ってから確認してください ({str(e)[:80]})"}
        if code != 200:
            raise ValueError(f"連携先で更新できませんでした (HTTP {code}): "
                             f"{obj.get('error', '')}")
        return obj

    def relay_push_now(self, device):
        if self._inbox_mode():
            op = self.peer_enqueue("push_now", {"device": device})
            return {"ok": True, "queued": True, "id": op["id"],
                    "device": device,
                    "detail": "キューに入れました"
                              " (連携先が約1分以内に実行します)"}
        self._relay_guard()
        try:
            code, obj = self._remote_call("POST", "/api/remote/push_now",
                                          body={"device": device}, timeout=90)
        except Exception as e:
            raise ValueError(f"連携先へ接続できませんでした: {str(e)[:100]}")
        if code != 200:
            raise ValueError(f"連携先で配信できませんでした (HTTP {code}): "
                             f"{obj.get('error', '')}")
        return obj

    # ---------- 帯ファイルの今すぐ送信 (v1.27) ----------
    def band_push(self, entry):
        """選んだ Push 端末へ現在の帯ファイルを今すぐ送る。

        送信は通常配信と同じ _send_weather_file (端末の天気受け口への
        帯ファイル送信) を使い、帯表示 OFF の端末には消去用の帯が
        送られる (通常サイクルと同じ意味)。戻り値の detail は画面
        表示用の結果文字列。
        v1.28.2: 対象外の理由を分けて返す。FW 版数は _resolve_fw で
        自サーバー・連携先のハートビートと端末本体への問い合わせから
        確定を試みる (端末が連携先へだけハートビートする構成では、
        自サーバーの記録だけでは版数が分からず、以前は「帯の設定が
        無効か FW が v2.11 未満」という合体した推測文になっていた)。"""
        if entry not in self.all_devices():
            raise ValueError(f"未登録の送信先です: {entry}")
        adj = self._bridge_adj()
        if not (adj.get("weather") or adj.get("msg_board")):
            return {"ok": False, "device": entry,
                    "detail": "帯の設定が無効です (天気とメッセージの"
                              "両方が OFF です)"}
        fw, _devid = self._resolve_fw(entry)
        if fw and not bridge.fw_device_side(fw):
            return {"ok": False, "device": entry,
                    "detail": f"端末のファームウェアが古いです "
                              f"(FW {fw} では帯ファイルを受け取れません)"}
        if not fw:
            return {"ok": False, "device": entry,
                    "detail": "端末のファーム版数を確認できませんでした "
                              "(ハートビート記録が無く、端末への問い合わせ"
                              "にも応答がありません)"}
        note = self._send_weather_file(entry, adj, fw_hint=fw).strip()
        if "送信しました" in note:
            return {"ok": True, "device": entry, "detail": note}
        if note:
            return {"ok": False, "device": entry, "detail": note}
        return {"ok": False, "device": entry,
                "detail": "送信する帯の内容がありませんでした"}

    def relay_band_push(self, device):
        if self._inbox_mode():
            op = self.peer_enqueue("band_push", {"device": device})
            return {"ok": True, "queued": True, "id": op["id"],
                    "device": device,
                    "detail": "キューに入れました"
                              " (連携先が約1分以内に実行します)"}
        self._relay_guard()
        try:
            code, obj = self._remote_call("POST", "/api/remote/band_push",
                                          body={"device": device},
                                          timeout=60)
        except Exception as e:
            raise ValueError(f"連携先へ接続できませんでした: {str(e)[:100]}")
        if code != 200:
            raise ValueError(f"連携先で送信できませんでした (HTTP {code}): "
                             f"{obj.get('error', '')}")
        return obj

    # ---------- スプール管理の中継 (v1.16) ----------
    def relay_spool_get(self):
        if self._inbox_mode():
            rep = self.peer_reported()
            return {"photos": rep.get("spool") or []}
        self._relay_guard()
        code, obj = self._remote_call("GET", "/api/remote/spool", timeout=15)
        if code != 200:
            raise ValueError(f"連携先から取得できませんでした (HTTP {code}): "
                             f"{obj.get('error', '')}")
        return obj

    def relay_spool_delete(self, labels):
        if self._inbox_mode():
            op = self.peer_enqueue("spool_delete",
                                   {"labels": labels or []})
            return {"ok": True, "queued": True, "id": op["id"],
                    "detail": "キューに入れました"
                              " (連携先が約1分以内に実行します)"}
        self._relay_guard()
        code, obj = self._remote_call(
            "POST", "/api/remote/spool/delete",
            body={"labels": labels or []}, timeout=30)
        if code != 200:
            raise ValueError(f"連携先で削除できませんでした (HTTP {code}): "
                             f"{obj.get('error', '')}")
        return obj

    def relay_spool_clear(self):
        if self._inbox_mode():
            op = self.peer_enqueue("spool_clear", {})
            return {"ok": True, "queued": True, "id": op["id"],
                    "detail": "キューに入れました"
                              " (連携先が約1分以内に実行します)"}
        self._relay_guard()
        code, obj = self._remote_call("POST", "/api/remote/spool/clear",
                                      body={}, timeout=30)
        if code != 200:
            raise ValueError(f"連携先で初期化できませんでした (HTTP {code}): "
                             f"{obj.get('error', '')}")
        return obj

    def relay_spool_preview(self, name):
        """連携先のスプールプレビューPNGを中継取得する (バイナリ)。"""
        self._relay_guard()
        name = self._spool_label_clean(name)
        if not name.endswith("_preview.png"):
            raise ValueError("プレビュー名が不正です")
        import requests as _rq
        from urllib.parse import quote as _q
        tok = self.peer_token or self.token
        headers = dict(self.peer_extra_headers)
        if tok:
            headers["X-API-Token"] = tok
        r = _rq.get(self.peer_url + "/spool_preview/" + _q(name),
                    headers=headers, timeout=15)
        if r.status_code != 200:
            raise ValueError(f"連携先からプレビューを取得できませんでした "
                             f"(HTTP {r.status_code})")
        return r.content

    # ---------- ファームウェア登録の peer 連携 (v1.23) ----------
    def fw_relay_board(self, board):
        """登録済みファームウェア (ボード・バージョン・bin) を連携先の
        登録簿へ中継登録する。bin は約2.2MBあるため、連携先の分割
        アップロード (/api/remote/fw/upload/chunk) にブラウザの
        ローカル登録と同じ 192KB チャンクで順に送る (大きな単発
        POST が中継で空になる問題を避けるため)。完了時に連携先が
        返した md5 が手元の md5 と一致するか確認する。
        戻り値: {ok, board, version, detail}。連携先側の失敗は
        ok=False で返し、ローカル側の前提不足 (未登録・peer未設定)
        は ValueError。bin の内容やトークンはログに出さない。"""
        if board not in FW_BOARDS:
            raise ValueError("unknown board")
        self._relay_guard()
        meta = self.fw_meta(board)
        raw = self.fw_bin(board)
        if meta is None or raw is None:
            raise ValueError(f"{board} のファームウェアが未登録です")
        version = str(meta.get("version") or "")
        # v1.36 (S2): 中継前に手元でも署名を検証する。未署名・不正な
        # 署名の登録は連携先へ送らない (連携先も登録時に検証する)。
        if not bridge.verify_release_sig(
                "esp32-firmware",
                {"version": version, "board": board,
                 "size": len(raw),
                 "sha256": meta.get("sha256") or ""},
                meta.get("sig")):
            return {"ok": False, "board": board, "version": version,
                    "detail": "手元の登録に有効な署名がありません。"
                              "署名付きマニフェストで登録し直してください"}
        import random as _rnd
        uid = (time.strftime("%H%M%S")
               + f"{_rnd.randint(0, 0xffffff):06x}")
        total = max(1, (len(raw) + FW_RELAY_CHUNK - 1) // FW_RELAY_CHUNK)
        peer_meta = None
        try:
            for i in range(total):
                part = raw[i * FW_RELAY_CHUNK:(i + 1) * FW_RELAY_CHUNK]
                code, obj = self._remote_call(
                    "POST", "/api/remote/fw/upload/chunk",
                    body={"upload_id": uid, "board": board,
                          "version": version, "index": i, "total": total,
                          "size": len(raw), "sig": meta.get("sig") or "",
                          "data": base64.b64encode(part).decode()},
                    timeout=30)
                if code == 404:
                    return {"ok": False, "board": board, "version": version,
                            "detail": "連携先が未対応です (旧版)。"
                                      "連携先サーバーを更新してください"}
                if code != 200 or not obj.get("ok"):
                    return {"ok": False, "board": board, "version": version,
                            "detail": f"連携先で登録できませんでした "
                                      f"(HTTP {code}): {obj.get('error', '')}"}
                if obj.get("meta"):
                    peer_meta = obj["meta"]
        except Exception as e:
            return {"ok": False, "board": board, "version": version,
                    "detail": f"連携先へ接続できませんでした: {str(e)[:100]}"}
        if peer_meta is None:
            return {"ok": False, "board": board, "version": version,
                    "detail": "連携先から登録完了の応答がありませんでした"}
        if peer_meta.get("md5") != meta.get("md5") \
                or peer_meta.get("sig") != meta.get("sig"):
            return {"ok": False, "board": board, "version": version,
                    "detail": "連携先に登録された内容の md5/署名が一致しません"}
        return {"ok": True, "board": board, "version": version,
                "detail": f"連携先にも登録しました ({board} v{version})"}

    def fw_auto_relay(self, board):
        """ローカル登録の成功後に呼ぶ自動中継。peer_url 未設定なら
        None、中継の成否は {ok, detail} で返す (例外は出さない)。
        中継が失敗してもローカル登録は成功として扱うための入口。"""
        if not self.peer_url:
            return None
        try:
            return self.fw_relay_board(board)
        except Exception as e:
            return {"ok": False, "board": board,
                    "detail": f"連携先への送信に失敗しました: {str(e)[:100]}"}

    def relay_firmware_status(self):
        """自分と連携先のファームウェア登録状況を返す。
        連携先が旧版で /api/remote/firmware が無い場合は
        peer_supported=False (未対応 (旧版)) とし、画面は壊れない。"""
        out = {"peer_configured": bool(self.peer_url),
               "peer_supported": False, "peer_version": None,
               "local": self.fw_list(), "peer": None, "error": None}
        if not self.peer_url:
            return out
        try:
            code, obj = self._remote_call("GET", "/api/remote/firmware",
                                          timeout=15)
        except Exception as e:
            out["error"] = f"連携先へ接続できませんでした: {str(e)[:100]}"
            return out
        if code == 404:
            return out
        if code != 200:
            out["error"] = (f"連携先から登録状況を取得できませんでした "
                            f"(HTTP {code}): {obj.get('error', '')}")
            return out
        out["peer_supported"] = True
        out["peer_version"] = obj.get("version")
        out["peer"] = obj.get("boards")
        return out

    # ---------- 初期設定チェック / 設定バックアップ (v1.45) ----------
    def setup_check(self):
        """初期設定の診断 (v1.45)。主要な設定項目が揃っているかを
        ローカルの状態だけで判定し、[{label, status, detail}] を返す。
        status は ok / warn / ng / info (対象外・任意)。ネットワーク
        への確認は自サーバーのフィードへの自己リクエストだけ。"""
        out = []

        def add(label, status, detail):
            out.append({"label": label, "status": status,
                        "detail": detail})

        # アルバム URL
        if self.album_urls:
            add("アルバム URL", "ok",
                f"{len(self.album_urls)} 件設定されています")
        else:
            add("アルバム URL", "ng",
                "未設定です。共有アルバムの URL を設定してください"
                "（写真を取得できません）")
        # アルバム一覧の取得状態 (キャッシュで判定)
        cache = None
        try:
            data = json.loads(bridge.read_text_with_fallback(
                self.settings_path.parent / bridge.ALBUM_CACHE_NAME))
            if isinstance(data, dict) and data.get("items"):
                cache = data
        except Exception:
            cache = None
        if not self.album_urls:
            add("アルバム一覧の取得", "info", "アルバム URL が未設定です")
        elif cache is None:
            add("アルバム一覧の取得", "warn",
                "まだ取得の記録がありません。"
                "初回サイクルの実行後に確認してください")
        elif list(cache.get("urls") or []) != list(self.album_urls):
            add("アルバム一覧の取得", "warn",
                "URL が前回の取得時から変わっています。"
                "次回サイクルで再取得されます")
        else:
            age = time.time() - float(cache.get("fetched_at", 0) or 0)
            hours = age / 3600.0
            when = (f"{hours:.1f} 時間前" if hours >= 1
                    else f"{max(0, int(age // 60))} 分前")
            ttl = bridge._album_cache_ttl_sec()
            if ttl > 0 and age > ttl:
                add("アルバム一覧の取得", "warn",
                    f"{len(cache['items'])} 件のキャッシュがありますが"
                    f"古くなっています（{when}、次回サイクルで再取得）")
            else:
                add("アルバム一覧の取得", "ok",
                    f"{len(cache['items'])} 件取得できています（{when}）")
        # API トークン
        if len(self.token or "") >= 16:
            add("API トークン", "ok", "設定されています")
        else:
            add("API トークン", "ng",
                "未設定か短すぎます（16文字以上必要です）")
        # 端末の登録
        reg = []
        try:
            reg = self.devices_reg_load()
        except Exception:
            reg = []
        if reg or self.devices:
            parts = []
            if reg:
                parts.append(f"登録 {len(reg)} 台")
            if self.devices:
                parts.append(f"起動時指定 {len(self.devices)} 件")
            add("端末の登録", "ok", "、".join(parts) + "あります")
        else:
            add("端末の登録", "ng",
                "端末が登録されていません。"
                "メイン画面の「デバイス登録」から追加してください")
        # フィードの自己到達性
        add("フィード", *self._setup_check_feed(reg))
        # GAS ミラー (v1.57、B/D)
        add("GASミラー", *self._setup_check_gas())
        # 証明書 (記録がある場合のみ)
        certs = {}
        try:
            raw = json.loads(bridge.read_text_with_fallback(
                self.settings_path.parent / bridge.CERT_STATUS_NAME))
            if isinstance(raw, dict):
                certs = {k: v for k, v in raw.items()
                         if isinstance(v, dict) and v.get("not_after")}
        except Exception:
            certs = {}
        if not certs:
            add("証明書", "info",
                "証明書の記録がありません"
                "（証明書の自動更新を使わない構成では対象外です）")
        else:
            # v1.47: 複数端末の証明書を対象ごとに表示する (判定は
            # 最も残日数が短いものに合わせる)
            rows = []
            for did, rec in certs.items():
                try:
                    exp = time.mktime(time.strptime(
                        str(rec["not_after"]), "%Y-%m-%dT%H:%M:%SZ"))
                    exp -= time.timezone  # strptime はローカル解釈、値は UTC
                    days = int((exp - time.time()) // 86400)
                except Exception:
                    continue
                rows.append((days, did))
            if not rows:
                add("証明書", "info", "証明書の有効期限を読み取れませんでした")
            else:
                rows.sort()
                listing = "、".join(
                    f"{did} は残り {days} 日" for days, did in rows)
                if rows[0][0] < 0:
                    add("証明書", "ng",
                        f"有効期限が切れている証明書があります（{listing}）。"
                        "証明書の自動更新の状態を確認してください")
                elif rows[0][0] <= 30:
                    add("証明書", "warn", listing)
                else:
                    add("証明書", "ok", listing)
        # 連携先
        if self.peer_inbox:
            add("連携先", "ok",
                "郵便受けモードです（連携先からの報告を受け付けています）")
        elif self.peer_url:
            add("連携先", "ok", f"設定されています: {self.peer_url}")
        else:
            add("連携先", "info",
                "未設定です（任意。複数サーバーで連携する場合に設定します）")
        # 通知 Webhook (v1.45: 汎用化。値は表示しない)
        if self.discord_webhook or bridge.notify_webhook_url():
            add("通知 Webhook", "ok",
                "設定されています（障害時の通知に使います）")
        else:
            add("通知 Webhook", "info",
                "未設定です（任意。障害時に通知を受けたい場合に設定します）")
        return out

    def _setup_check_gas(self):
        """GAS ミラーの状態 (v1.57、B/D)。ミラーが毎分書く
        gas_status.json を読む。戻り値は (status, detail)。"""
        st = {}
        try:
            raw = json.loads(bridge.read_text_with_fallback(
                self.settings_path.parent / bridge.GAS_STATUS_NAME))
            if isinstance(raw, dict):
                st = raw
        except Exception:
            st = {}
        if not st:
            return ("info", "GASミラーの記録がありません"
                    "（GAS連携を使わない構成では対象外です）")
        now = time.time()
        if not st.get("ok"):
            since = float(st.get("fail_since") or st.get("ts") or now)
            mins = max(0, int((now - since) // 60))
            return ("ng", f"GASミラーが失敗しています（{mins} 分継続）"
                    f": {st.get('error') or '到達不可'}")
        age = now - float(st.get("ts") or now)
        parts = [f"GAS側の写真 {st.get('remote_bins', 0)} 件"]
        if st.get("puts_pending"):
            parts.append(f"送信待ち {st['puts_pending']} 件")
        if st.get("acks_drained"):
            parts.append(f"直近の ack 回収 {st['acks_drained']} 件")
        parts.append("最終成功 1分以内" if age < 60
                     else f"最終成功 {int(age // 60)} 分前")
        # 端末別の最終アクセス (D): スコープ (dv タグ) を端末名へ
        act = st.get("activity") or {}
        if isinstance(act, dict) and act:
            names = {}
            try:
                hbs = bridge.load_heartbeats(
                    self.settings_path.parent / bridge.HEARTBEATS_NAME)
                for nm, rec in (hbs or {}).items():
                    did = ((rec or {}).get("data") or {}).get("device_id")
                    if did:
                        names[bridge.device_variant_suffix(
                            str(did))] = str(nm)
            except Exception:
                names = {}
            seen = []
            for scope, ms in sorted(act.items()):
                if not scope:
                    continue
                tag = str(scope).split("-")[0]
                label = names.get(tag, tag)
                try:
                    ago = max(0, int((now - float(ms) / 1000.0) // 60))
                except (TypeError, ValueError):
                    continue
                seen.append(f"{label} {ago} 分前" if ago
                            else f"{label} 1分以内")
            if seen:
                parts.append("端末の最終アクセス: " + "、".join(seen))
        return ("ok", "、".join(parts))

    def _setup_check_feed(self, reg):
        """フィードの自己到達性 (v1.45)。自サーバーの
        /feed/list.txt へ、登録端末の導出トークンで自己リクエストし
        てみる。届かない構成 (Push のみ等) ではスプールの内容で
        代替判定する。戻り値は (status, detail)。"""
        spool_n = 0
        try:
            names = {f.name for f in self.spool_dir.glob("*.bin")}
            names |= {n for n, _s, _m
                      in bridge.mem_blobs_under(self.spool_dir)}
            spool_n = len(names)
        except Exception:
            spool_n = 0
        port = 0
        try:
            port = int((self.base_cfg or {}).get("feed_port") or 0)
        except Exception:
            port = 0
        if port:
            did = ""
            for rec in reg or []:
                if isinstance(rec, dict) and rec.get("device_id"):
                    did = str(rec["device_id"])
                    if rec.get("kind") == "pull":
                        break
            headers = {}
            if did:
                dt = bridge.device_token(self.token, did)
                if dt:
                    headers = {"X-API-Token": dt, "X-Device-Id": did}
            if not headers and self.token:
                headers = {"X-API-Token": self.token}
            try:
                import requests as _rq
                r = _rq.get(f"http://127.0.0.1:{port}/feed/list.txt",
                            headers=headers, timeout=4)
                if r.status_code == 200:
                    lines = [ln for ln in
                             (r.text or "").splitlines() if ln.strip()]
                    return ("ok",
                            f"応答できています（一覧 {len(lines)} 件、"
                            f"配信ファイル {spool_n} 件）")
                return ("warn",
                        f"フィードが HTTP {r.status_code} を返しました"
                        f"（配信ファイル {spool_n} 件）")
            except Exception:
                pass
        if spool_n:
            return ("warn",
                    "フィードへの自己接続は確認できませんでしたが、"
                    f"配信ファイルは {spool_n} 件あります")
        return ("warn",
                "配信ファイルがまだありません"
                "（サイクルが実行されると生成されます）")

    def backup_export(self):
        """設定バックアップの書き出し (v1.45)。CONFIG_SYNC_KINDS の
        7種 + デバイス登録 + お気に入りを1つの JSON にまとめる。
        API トークン・.env・Webhook URL などの秘密情報は含めない。"""
        cfg = {}
        for kind in CONFIG_SYNC_KINDS:
            try:
                cfg[kind] = self.config_content(kind)
            except Exception:
                cfg[kind] = None
        return {
            "format": "epd-config-backup-1",
            "version": bridge.VERSION,
            "exported_at": int(time.time()),
            "note": ("APIトークン・.env・Webhook URL などの秘密情報は"
                     "含まれていません。復元先で別途設定してください。"),
            "config": cfg,
            "devices": self.devices_reg_load(),
            "favorites": sorted(self.favorites_load()),
        }

    def backup_import(self, payload):
        """設定バックアップの復元 (v1.45)。形式を検証し、設定は
        config_apply (連携先との同期と同じ検証・保存経路) で、
        デバイス登録は validate_devices で、お気に入りは通常の保存で
        反映する。不正な内容は ValueError で弾き、呼び出し側が
        400 を返す。戻り値は適用した内訳。"""
        if not isinstance(payload, dict) or \
                payload.get("format") != "epd-config-backup-1":
            raise ValueError(
                "バックアップの形式が違います "
                "(epd-config-backup-1 ではありません)")
        applied = []
        cfg = payload.get("config") or {}
        if not isinstance(cfg, dict):
            raise ValueError("config の形式が不正です")
        for kind in CONFIG_SYNC_KINDS:
            if kind in cfg and cfg[kind] is not None:
                self.config_apply(kind, cfg[kind])
                applied.append(kind)
        devs = payload.get("devices")
        if devs is not None:
            if not isinstance(devs, list):
                raise ValueError("devices の形式が不正です")
            clean = bridge.validate_devices(devs)
            bridge.atomic_write_text(
                self.devices_reg_path,
                json.dumps(clean, ensure_ascii=False, indent=1))
            applied.append("devices")
        favs = payload.get("favorites")
        if favs is not None:
            if not isinstance(favs, list):
                raise ValueError("favorites の形式が不正です")
            self.favorites_save(
                {str(x) for x in favs if isinstance(x, str)})
            applied.append("favorites")
        if not applied:
            raise ValueError("復元できる内容がありませんでした")
        return {"ok": True, "applied": applied}

    # ---------- 画面設定の peer 同期 (v1.23) ----------
    def _config_backup_write(self, kind, cur):
        """適用前の内容 cur を config_backups/ へ控える (v1.52)。
        config_apply が適用を終えた後に呼び、適用後の現在値と
        ハッシュが違う (実際に上書きされた) 場合だけ、cur を
        <kind>-<日時>.json として保存する。種類ごとに直近
        CONFIG_BACKUP_KEEP 件だけ残す。控えの失敗で適用結果に
        影響しないよう、例外はすべて飲み込む。"""
        try:
            after = self.config_content(kind)
            if self._config_sha(after) == self._config_sha(cur):
                return
        except Exception:
            return
        try:
            bdir = self.settings_path.parent / "config_backups"
            bdir.mkdir(parents=True, exist_ok=True)
            now = time.time()
            stamp = time.strftime("%Y%m%d-%H%M%S",
                                  time.localtime(now)) \
                + f"-{int(now * 1000) % 1000:03d}"
            bridge.atomic_write_text(
                bdir / f"{kind}-{stamp}.json",
                json.dumps(cur, ensure_ascii=False, indent=1))
            olds = sorted(bdir.glob(f"{kind}-*.json"))
            for old in olds[:-CONFIG_BACKUP_KEEP]:
                try:
                    old.unlink()
                except Exception:
                    pass
        except Exception:
            pass

    def config_content(self, kind):
        """同期用に、自分の保存済み設定 (検証済みの現在値) を返す。"""
        if kind == "settings":
            return load_settings(self.settings_path)
        if kind == "presets":
            return self.presets_load()
        if kind == "ops":
            return self.ops_load()
        if kind == "device_albums":
            return self.device_albums_load()
        if kind == "device_weather":
            return self.device_weather_load()
        if kind == "band_devices":
            return self.band_devices_load()
        if kind == "messages":
            return self.messages_load()
        raise ValueError(f"unknown kind: {kind}")

    def config_apply(self, kind, data):
        """連携先から受け取った設定を、ローカル保存と全く同じ保存先・
        形式・検証で書き込む (その種類の設定は受け取った内容で
        置き換える)。不正な内容は ValueError (呼び出し側で 400) に
        し、既存の設定は変更しない。どの保存先も bridge / WebUI が
        毎サイクル・毎表示で読み直すため、再起動なしで反映される。
        v1.28: data が文字列で届いた場合は、書き込む前に JSON として
        読めることを確かめる。読めない内容は記録して拒否し、設定
        ファイルへは一切書き込まない (壊れた内容の混入防止)。
        v1.52: 適用で内容が実際に変わる場合は、適用前の内容を
        config_backups/ へ自動で控える (同期の取り込み・プル適用・
        リモート適用・バックアップ復元の全経路がここを通る)。"""
        if isinstance(data, str):
            try:
                data = json.loads(data)
            except Exception:
                print(f"[sync] rejected non-JSON config payload "
                      f"(kind={kind})", flush=True)
                raise ValueError(
                    f"{kind} の内容がJSONとして読めませんでした")
        cur = None
        if kind in CONFIG_SYNC_KINDS:
            try:
                cur = self.config_content(kind)
            except Exception:
                cur = None
        result = self._config_apply_inner(kind, data)
        if cur is not None:
            self._config_backup_write(kind, cur)
        return result

    def _config_apply_inner(self, kind, data):
        if kind == "settings":
            if not isinstance(data, dict):
                raise ValueError("settings の形式が不正です")
            clean = sanitize(data, self.base_cfg)
            save_settings(self.settings_path, clean)
            return {"settings": clean}
        if kind == "presets":
            if not isinstance(data, dict):
                raise ValueError("presets の形式が不正です")
            clean = {}
            for name, params in data.items():
                name = str(name or "").strip()[:50]
                if not name:
                    raise ValueError("プリセット名が空です")
                if not isinstance(params, dict):
                    raise ValueError(f"プリセットの形式が不正です: {name}")
                clean[name] = sanitize(params, self.base_cfg)
            bridge.atomic_write_text(
                self.presets_path,
                json.dumps(clean, ensure_ascii=False, indent=1))
            return {"presets": clean}
        if kind == "ops":
            if not isinstance(data, dict):
                raise ValueError("ops の形式が不正です")
            unknown = set(data) - set(OPS_UI_ORDER)
            if unknown:
                raise ValueError(
                    f"運用設定に無い項目です: {', '.join(sorted(unknown))}")
            clean = bridge.sanitize_ops(data)
            bridge.atomic_write_text(
                self.ops_path,
                json.dumps(clean, ensure_ascii=False, indent=1))
            return self.ops_status()
        if kind == "device_albums":
            if not isinstance(data, dict):
                raise ValueError("device_albums の形式が不正です")
            clean = bridge.sanitize_device_albums(data)
            bridge.atomic_write_text(
                self.dev_albums_path,
                json.dumps(clean, ensure_ascii=False, indent=1))
            return self.device_albums_status()
        if kind == "device_weather":
            if not isinstance(data, dict):
                raise ValueError("device_weather の形式が不正です")
            # 住所と変換済みの緯度経度が一緒に届くため、再変換はせず
            # そのまま保存する (形式はローカル保存と同一)
            clean = bridge.sanitize_device_weather(data)
            bridge.atomic_write_text(
                self.dev_weather_path,
                json.dumps(clean, ensure_ascii=False, indent=1))
            return self.device_weather_status()
        if kind == "band_devices":
            if not isinstance(data, dict):
                raise ValueError("band_devices の形式が不正です")
            clean = bridge.sanitize_band_devices(data)
            bridge.atomic_write_text(
                self.band_devices_path,
                json.dumps(clean, ensure_ascii=False, indent=1))
            return self.band_devices_status()
        if kind == "messages":
            if not isinstance(data, list):
                raise ValueError("messages の形式が不正です")
            for m in data:
                if not isinstance(m, dict):
                    raise ValueError("メッセージの形式が不正です")
                text = str(m.get("text") or "").strip()
                if not text:
                    raise ValueError("文字が入力されていません")
                if len(text) > bridge.MESSAGE_TEXT_MAX:
                    raise ValueError(
                        f"文字は {bridge.MESSAGE_TEXT_MAX} 文字までです")
                start = self._parse_dt(m.get("start"))
                end = self._parse_dt(m.get("end"))
                if end <= start:
                    raise ValueError(
                        "終了日時は開始日時より後にしてください")
                devs = m.get("devices")
                if devs is not None and not isinstance(devs, list):
                    raise ValueError("devices の形式が不正です")
            clean = bridge.sanitize_messages(data)
            if len(clean) != len(data):
                raise ValueError("メッセージに検証を通らない項目があります")
            self._messages_write(clean)
            return self.messages_status()
        raise ValueError(f"unknown kind: {kind}")

    def relay_config_apply(self, kind):
        """自分の保存済み設定1種類を連携先へ送って適用する。
        戻り値: {ok, kind, label, detail} (例外は出さない)。"""
        label = CONFIG_SYNC_LABELS.get(kind, kind)
        if kind not in CONFIG_SYNC_KINDS:
            return {"ok": False, "kind": kind, "label": label,
                    "detail": f"unknown kind: {kind}"}
        if not self.peer_url:
            return {"ok": False, "kind": kind, "label": label,
                    "detail": "peer_url が未設定です (アドオン設定 / PEER_URL)"}
        try:
            data = self.config_content(kind)
            code, obj = self._remote_call(
                "POST", "/api/remote/config",
                body={"kind": kind, "data": data}, timeout=30)
        except Exception as e:
            return {"ok": False, "kind": kind, "label": label,
                    "detail": f"連携先へ接続できませんでした: {str(e)[:100]}"}
        if code == 404:
            return {"ok": False, "kind": kind, "label": label,
                    "detail": "連携先が未対応です (旧版)。"
                              "連携先サーバーを更新してください"}
        if code != 200 or not obj.get("ok"):
            return {"ok": False, "kind": kind, "label": label,
                    "detail": f"連携先で適用できませんでした "
                              f"(HTTP {code}): {obj.get('error', '')}"}
        return {"ok": True, "kind": kind, "label": label,
                "detail": "適用しました"}

    def relay_config_apply_all(self):
        """全種類の設定を連携先へ送る。種類ごとの結果を集めて返す
        (1種類の失敗で残りを止めない)。"""
        results = [self.relay_config_apply(k) for k in CONFIG_SYNC_KINDS]
        return {"ok": all(r["ok"] for r in results), "results": results}

    # ---------- .env 編集 (v1.11、単体版のみ) ----------
    def env_status(self):
        if self.env_file is None:
            return {"available": False, "version": bridge.VERSION,
                    "reason": "HAアドオン版では .env は使用しません。"
                              "設定はアドオンの「設定」タブで変更してください。"}
        if not self.env_file.is_file():
            return {"available": False, "version": bridge.VERSION,
                    "reason": ".env ファイルが見つかりません。環境変数で設定されている"
                              "構成では、画面からの編集はできません。"}
        return {"available": True, "version": bridge.VERSION,
                "entries": self._env_parse()}

    def _env_parse(self):
        entries = []
        for line in bridge.read_text_with_fallback(self.env_file).splitlines():
            s = line.strip()
            if not s or s.startswith("#") or "=" not in s:
                continue
            k, v = s.split("=", 1)
            k, v = k.strip(), v.strip()
            entries.append({"key": k, "value": v,
                            "control": env_control(k, v)})
        return entries

    def env_save(self, values: dict):
        st = self.env_status()
        if not st["available"]:
            raise ValueError(st["reason"])
        import re as _re
        clean = {}
        for k, v in (values or {}).items():
            if not _re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", str(k)):
                raise ValueError(f"キー名が不正です: {k}")
            v = str(v)
            if "\n" in v or "\r" in v:
                raise ValueError("値に改行は使えません")
            clean[str(k)] = v
        existing = {e["key"] for e in self._env_parse()}
        unknown = set(clean) - existing
        if unknown:
            raise ValueError(f".env に無いキーは追加できません: {', '.join(sorted(unknown))}")
        out, done = [], set()
        for line in bridge.read_text_with_fallback(self.env_file).splitlines():
            s = line.strip()
            if s and not s.startswith("#") and "=" in s:
                k = s.split("=", 1)[0].strip()
                if k in clean:
                    out.append(f"{k}={clean[k]}")
                    done.add(k)
                    continue
            out.append(line)
        # v1.36 (S7): 一時ファイル + 置換の原子書き込みにし、資格情報
        # を含むためファイルモード 0600 を維持する
        bridge.atomic_write_text(self.env_file,
                                 "\n".join(out) + "\n", mode=0o600)
        return {"saved": sorted(done)}

    # ---------- zipアップロード自己更新 (v1.11.1、単体版のみ) ----------
    UPDATE_FILES = ("adjust_ui.py", "bridge.py", "run_standalone.py", "main.py",
                    "requirements.txt", "README.md", "NotoSansJP-Regular.ttf")
    # v1.26: フォントはファイル名でなく拡張子でも許可する (将来のフォント
    # 差し替え・追加でも「更新対象外」にならないように)。許可リストに
    # 名前がある NotoSansJP-Regular.ttf は従来どおり対象。
    UPDATE_EXTS = (".ttf",)
    UPDATE_MAX_ZIP = 20 * 1024 * 1024
    UPDATE_MAX_FILE = 10 * 1024 * 1024
    # v1.26: zip更新の分割アップロード (fw の分割登録と同じ考え方)。
    # 1チャンクの生バイト上限と、中継時に peer へ送る1チャンクの大きさ。
    UPDATE_CHUNK_MAX = 256 * 1024
    UPDATE_RELAY_CHUNK = 192 * 1024

    def update_status(self):
        # モード出し分けは /env と同じ (env_file が渡される単体版だけ有効)
        if self.env_file is None:
            return {"available": False,
                    "reason": "HAアドオン版ではWebUIからの更新はできません。"
                              "アドオンの更新は Home Assistant 側で行ってください。"}
        return {"available": True,
                "files": [f for f in self.UPDATE_FILES
                          if (self.app_dir / f).is_file()]}

    def update_apply(self, b64):
        """署名を検証した zip だけを、ステージ経由で差し替える。

        v1.36 (S3):
        - ZIP 内の update_manifest.json (type=python-update) の発行者
          署名を検証する。署名のない ZIP は拒否する
        - マニフェストの全ファイルについて size/sha256 の一致を確認
          する (一覧に無いファイル・欠けているファイルも拒否)
        - .env が含まれていたら ZIP 全体を拒否する (従来は読み飛ばし)
        - 適用対象をステージディレクトリへ展開・検証してから切り
          替える。差し替え前に現行ファイルを backup-<日時>/ へ退避
          する (再起動の仕組みは従来どおり。v1.40.1: 退避は環境
          変数 UPDATE_BACKUP=1 のときだけ、既定は作らない)
        従来どおり、許可するのはアプリ直下の UPDATE_FILES のみ
        (サブフォルダ不可)、パストラバーサルは拒否リスト行き、
        .py に構文エラーがあれば全体を中止する。
        """
        import shutil
        import zipfile
        from pathlib import Path as _Path
        if self.env_file is None:
            raise ValueError("HAアドオン版ではWebUIからの更新はできません")
        raw = base64.b64decode(b64 or "")
        if not raw:
            raise ValueError("zipデータが空です")
        if len(raw) > self.UPDATE_MAX_ZIP:
            raise ValueError(f"zipが大きすぎます ({len(raw)} bytes)")
        try:
            zf = zipfile.ZipFile(io.BytesIO(raw))
        except Exception:
            raise ValueError("zipとして読み込めませんでした")
        infos = {}
        for info in zf.infolist():
            if not info.filename or info.filename.endswith("/"):
                continue
            infos[info.filename] = info
        for name in infos:
            if _Path(name).name == ".env":
                raise ValueError(
                    ".env を含む ZIP は適用できません (設定保護のため "
                    "ZIP 全体を拒否します)")
        man_info = infos.get("update_manifest.json")
        if man_info is None:
            raise ValueError(
                "update_manifest.json がありません "
                "(署名付き ZIP が必要です)")
        try:
            manifest = json.loads(
                zf.read(man_info).decode("utf-8"))
        except Exception:
            raise ValueError("update_manifest.json が読み取れません")
        mver = manifest.get("version")
        mfiles = manifest.get("files")
        if manifest.get("type") != "python-update" or not mver \
                or not isinstance(mfiles, list) or not mfiles:
            raise ValueError("update_manifest.json の形式が不正です")
        if not bridge.verify_release_sig(
                "python-update",
                {"version": mver, "files": mfiles},
                manifest.get("sig")):
            raise ValueError("更新 ZIP の署名検証に失敗しました")
        listed = {}
        for f in mfiles:
            if isinstance(f, dict) and f.get("name"):
                listed[str(f["name"])] = f
        if set(listed) != set(infos) - {"update_manifest.json"}:
            raise ValueError(
                "ZIP の内容とマニフェストのファイル一覧が一致しません")
        contents = {}
        for name, info in infos.items():
            if name == "update_manifest.json":
                continue
            data = zf.read(info)
            f = listed[name]
            try:
                want_size = int(f.get("size"))
            except (TypeError, ValueError):
                want_size = -1
            if len(data) != want_size \
                    or hashlib.sha256(data).hexdigest() != f.get("sha256"):
                raise ValueError(
                    f"{name} のサイズ/ハッシュがマニフェストと"
                    "一致しません")
            contents[name] = data
        payloads, skipped, rejected = {}, [], []
        for name, data in contents.items():
            parts = [p for p in name.replace("\\", "/").split("/")
                     if p not in ("", ".")]
            if name.startswith("/") or ".." in parts or len(parts) != 1:
                rejected.append(name)
                continue
            base = parts[0]
            if (base not in self.UPDATE_FILES
                    and not base.lower().endswith(self.UPDATE_EXTS)):
                skipped.append(f"{base} (更新対象外)")
                continue
            if len(data) > self.UPDATE_MAX_FILE:
                rejected.append(f"{base} (大きすぎます)")
                continue
            if base.endswith(".py"):
                try:
                    compile(data, base, "exec")
                except SyntaxError as e:
                    raise ValueError(
                        f"{base} に構文エラーがあります。更新を中止しました: {e}")
            payloads[base] = data
        result = {"updated": [], "skipped": skipped, "rejected": rejected,
                  "backup": None, "version": mver}
        if payloads:
            ts = time.strftime("%Y%m%d-%H%M%S")
            # v1.40.1: 差し替え前の backup-<日時> 退避は任意にした
            # (環境変数 UPDATE_BACKUP=1 のときだけ作る)。既定は作ら
            # ない: 退避フォルダの蓄積がディスク圧迫の主因のため。
            make_backup = os.environ.get("UPDATE_BACKUP", "") == "1"
            bdir = self.app_dir / f"backup-{ts}"
            if make_backup:
                bdir.mkdir(parents=True, exist_ok=True)
            stage = self.app_dir / f".update-stage-{ts}"
            if stage.exists():
                shutil.rmtree(stage)
            stage.mkdir(parents=True)
            try:
                for base, data in payloads.items():
                    (stage / base).write_bytes(data)
                for base in payloads:
                    cur = self.app_dir / base
                    if cur.is_file() and make_backup:
                        shutil.copy2(cur, bdir / base)
                    (stage / base).replace(cur)
                    result["updated"].append(base)
            finally:
                shutil.rmtree(stage, ignore_errors=True)
            if make_backup:
                result["backup"] = bdir.name
        return result

    # ---------- zip更新の分割アップロード (v1.26) ----------
    # フォント同梱で zip が約3.4MBになり、一括 multipart の中継が
    # プロキシ側で HTML 応答になるなど不安定だったため、ファームウェア
    # 登録の分割方式 (192KBチャンク) を zip 更新にも適用する。
    # 一時フォルダは fw と同じ置き場の .update_uploads/<upload_id>/。
    # 全チャンクが揃った時点で組み立て、従来の update_apply で検証・
    # 適用する (許可リスト・.env保護・バックアップ・構文チェックは共通)。
    def _update_upload_dir(self, upload_id):
        import re as _re
        if not _re.fullmatch(r"[A-Za-z0-9_\-]{8,64}", str(upload_id or "")):
            raise ValueError("upload_id が不正です")
        return self.fw_dir / ".update_uploads" / str(upload_id)

    def _update_upload_cleanup(self):
        root = self.fw_dir / ".update_uploads"
        if not root.is_dir():
            return
        now = time.time()
        for d in root.iterdir():
            try:
                if d.is_dir() and now - d.stat().st_mtime > FW_UPLOAD_TTL:
                    for f in d.iterdir():
                        f.unlink()
                    d.rmdir()
            except Exception:
                pass

    def update_upload_chunk(self, req):
        """zip更新の1チャンクを受け取る。完了時は update_apply の結果に
        {complete: True} を付けて返す (再起動の要否は updated で判断)。"""
        import shutil
        try:
            index = int(req.get("index"))
            total = int(req.get("total"))
            size = int(req.get("size"))
        except (TypeError, ValueError):
            raise ValueError("index / total / size が不正です")
        if not (1 <= total <= 256) or not (0 <= index < total):
            raise ValueError("チャンク番号が不正です")
        if not (0 < size <= self.UPDATE_MAX_ZIP):
            raise ValueError(f"サイズが不正です ({size} bytes, "
                             f"上限 {self.UPDATE_MAX_ZIP})")
        try:
            raw = base64.b64decode(req.get("data") or "", validate=True)
        except Exception:
            raise ValueError("チャンクの base64 が不正です")
        if not raw or len(raw) > self.UPDATE_CHUNK_MAX:
            raise ValueError(f"チャンクが大きすぎます ({len(raw)} bytes, "
                             f"上限 {self.UPDATE_CHUNK_MAX})")
        self._update_upload_cleanup()
        d = self._update_upload_dir(req.get("upload_id"))
        d.mkdir(parents=True, exist_ok=True)
        meta_f = d / "meta.json"
        want = {"total": total, "size": size}
        if meta_f.exists():
            try:
                have = json.loads(meta_f.read_text(encoding="utf-8"))
            except Exception:
                have = None
            if have != want:
                raise ValueError("同じ upload_id で内容の違うアップロードです")
        else:
            meta_f.write_text(json.dumps(want), encoding="utf-8")
        part = d / f"{index:04d}.part"
        tmp = d / f"{index:04d}.tmp"
        tmp.write_bytes(raw)
        tmp.replace(part)
        present = sorted(int(f.name.split(".")[0])
                         for f in d.glob("*.part"))
        if len(present) < total:
            return {"ok": True, "complete": False,
                    "received": len(present), "total": total}
        missing = [i for i in range(total) if i not in present]
        if missing:
            return {"ok": True, "complete": False,
                    "received": len(present), "total": total,
                    "missing": missing}
        blob = b"".join((d / f"{i:04d}.part").read_bytes()
                        for i in range(total))
        shutil.rmtree(d, ignore_errors=True)
        if len(blob) != size:
            raise ValueError(f"組み立て後のサイズが一致しません "
                             f"({len(blob)} != {size})")
        out = self.update_apply(base64.b64encode(blob).decode())
        return {"ok": True, "complete": True, **out}

    def preview(self, params: dict, source: str):
        p = self._preview_params(params)
        img, ts = self.sample_image(source)
        # プレビュー配信 (v1.18.3) 用に、生成に使った画像そのものを覚える
        self._preview_img = img
        self._preview_ts = ts
        t = time.time()
        report = {}
        # 撮影場所 (v1.17): GPS があれば地名、無ければ None。プレビューに
        # 偽の地名は焼かず、呼び出し側が「場所なし」と分かるよう返す
        place = (bridge.photo_place_str(img, self.geo_cache_path)
                 if p.get("date_place") else None)
        stamp = bridge.build_stamp_text(img, ts, p, self.geo_cache_path)
        rotate = self._cycle_cfg()["portrait_rotate"]
        data = bridge.convert_to_bin(
            img, fit=p["fit"], orientation=p["orientation"],
            portrait_rotate=rotate,
            panel=p["panel"], adj=p, stamp_text=stamp,
            report=report)
        # 帯の見本: 全端末対象で有効なメッセージがあればそちらを
        # 優先し (v1.21)、無ければ天気ON時に現在の天気で帯をパッチ
        # した見本にする (v1.17)
        message = None
        msg = (bridge.active_message(self.messages_load(), None)
               if p.get("msg_board") else None)
        wxm = None
        if msg and msg.get("merge_weather") and p.get("weather"):
            wxm = bridge.current_weather(p, self.wx_cache_path)
        if p["orientation"] != bridge.PANEL_NATIVE[p["panel"]]:
            # パネル本来と違う向き (縦設置など、v1.31): 実機 (FW
            # v2.22) と同じ回転帯で合成する。帯ファイルを作って
            # weather_file_composite で合成するため、プレビューと
            # 実機の結果が一致する
            wfile = None
            if msg:
                wfile = bridge.band_file_build(
                    p["panel"], p, wx=wxm, msg=msg,
                    generated=int(time.time()),
                    orientation=p["orientation"],
                    portrait_rotate=rotate)
                message = msg["text"]
            elif p.get("weather"):
                wx = bridge.current_weather(p, self.wx_cache_path)
                if wx:
                    wfile = bridge.band_file_build(
                        p["panel"], p, wx=wx,
                        generated=int(time.time()),
                        orientation=p["orientation"],
                        portrait_rotate=rotate)
            if wfile:
                data = bridge.weather_file_composite(data, wfile)
        elif msg:
            data = bridge.apply_band_patch(data, p["panel"], p,
                                           wx=wxm, msg=msg)
            message = msg["text"]
        elif p.get("weather"):
            wx = bridge.current_weather(p, self.wx_cache_path)
            if wx:
                data = bridge.apply_weather_patch(data, p["panel"], p, wx)
        ms = int((time.time() - t) * 1000)
        counts = {}
        for b in data:
            for code in (b >> 4, b & 0xF):
                counts[code] = counts.get(code, 0) + 1
        total = sum(counts.values()) or 1
        colors = {COLOR_NAMES.get(c, str(c)): round(n * 100 / total, 1)
                  for c, n in sorted(counts.items(), key=lambda kv: -kv[1])}
        buf = io.BytesIO()
        png_img = bridge.render_preview(data, p["panel"])
        if p["orientation"] != bridge.PANEL_NATIVE[p["panel"]]:
            # パネル本来と違う向き (縦設置など) では、変換時に掛けた
            # 回転の逆回転をして、設置した人が見る向きで表示する
            # (v1.30.2。gdep の縦設置なら 480x800 のプレビューになる)
            png_img = png_img.rotate(-rotate, expand=True)
        png_img.save(buf, "PNG")
        # 自動モードON時は採用パラメータ (方式名つき) を返す。OFF時は None
        auto = None
        if report.get("auto"):
            auto = dict(report["auto"])
            auto["dither_label"] = bridge.DITHER_METHODS.get(
                auto["dither"], (auto["dither"], ""))[0]
        return buf.getvalue(), colors, ms, auto, place, message

    def preview_send(self, params: dict, entries):
        """プレビュー配信 (v1.18.3): プレビュー表示中の画像を、画面上の
        調整値 (params) そのままで変換し、選んだ Push 送信先へ送る。
        画像は最後にプレビュー生成に使ったもの (self._preview_img) を
        そのまま使うため、プレビューと配信で写真が食い違わない。
        天気の扱いは指定送信と同じ (_patch_weather / _send_weather_file)。"""
        if self._preview_img is None:
            raise ValueError("プレビューがまだ表示されていません "
                             "(先にプレビューを更新してください)")
        targets = self._resolve_targets(entries)
        p = self._preview_params(params)
        img = self._preview_img
        stamp = bridge.build_stamp_text(img, self._preview_ts, p,
                                        self.geo_cache_path)
        rotate = self._cycle_cfg()["portrait_rotate"]
        pv_id = "pv" + hashlib.md5(img.tobytes()).hexdigest()
        pv_stem, _pv_dt = bridge.photo_stem(pv_id, img, self._preview_ts)
        results = []
        for entry, url, panel in targets:
            data = bridge.convert_to_bin(
                img, fit=p["fit"], orientation=p["orientation"],
                portrait_rotate=rotate, panel=panel, adj=p,
                stamp_text=stamp)
            r = self._push_one(url, self._patch_weather(
                data, panel, p, entry=entry),
                name=self._push_name(entry, url, panel, pv_stem), entry=entry)
            if r["ok"]:
                extra = self._send_weather_file(entry, p)
                if extra:
                    r = {**r, "detail": r["detail"] + extra}
            results.append({"device": entry, **r})
        return results


def dither_options_html() -> str:
    """ディザ方式セレクトの選択肢 (optgroup: 誤差拡散 / 順序法、末尾に「なし」)。"""
    import html as _html

    def opts(kind):
        return "".join(
            f'<option value="{mid}">{_html.escape(label)}</option>'
            for mid, (label, k) in bridge.DITHER_METHODS.items() if k == kind)

    return ('<optgroup label="誤差拡散">' + opts("diffusion") + "</optgroup>"
            '<optgroup label="順序法 (Bayer / Matrix / Clustered dot)">'
            + opts("ordered") + "</optgroup>"
            '<option value="none">なし (最近色のみ)</option>')


PAGE = """<!DOCTYPE html><html lang="ja"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>EPD 変換調整</title><style>
body { font-family: sans-serif; padding: 20px; background: #f4f4f9; margin: 0; }
.card { background: white; padding: 15px; border-radius: 8px; box-shadow: 0 2px 5px rgba(0,0,0,0.1); margin-bottom: 20px; }
h2 { margin-top: 0; } h3 { margin-bottom: 6px; }
details.card > summary { cursor: pointer; font-size: 19px; font-weight: bold; margin-bottom: 10px; }
details.card:not([open]) > summary { margin-bottom: 0; }
details.card > summary { list-style: none; }
details.card > summary::-webkit-details-marker { display: none; }
details.card > summary::before { content: "▸ "; }
details.card[open] > summary::before { content: "▾ "; }
.btn { display: inline-block; padding: 8px 12px; text-decoration: none; border-radius: 4px; color: white; font-size: 14px; cursor: pointer; border: none; background: #2196F3; }
.btn-green { background: #4CAF50; } .btn-gray { background: #888; } .btn-red { background: #f44336; }
.btn-dirty { background: #e67e22 !important; }
.btn.active { outline: 3px solid #90caf9; }
.row { display: flex; align-items: center; gap: 10px; margin: 8px 0; }
.row label { width: 130px; font-size: 14px; }
/* v1.51: スライダー行 (ラベル/スライダー/数値) の並びを統一し、狭幅でも崩れないように */
.row input[type=range] { flex: 1 1 120px; min-width: 0; }
.row .val { flex: 0 0 52px; width: 52px; text-align: right; font-size: 13px; color: #333; }
select { padding: 6px; border: 1px solid #ccc; border-radius: 4px; font-size: 14px; }
input[type=text] { padding: 6px; border: 1px solid #ccc; border-radius: 4px; font-size: 14px; }
#preview { width: 100%; max-width: 800px; border: 1px solid #000; background: #fff; image-rendering: pixelated; }
.note { color: #555; font-size: 13px; }
#status { font-size: 13px; color: #333; min-height: 1.2em; }
.bar { display: flex; height: 14px; border: 1px solid #999; margin-top: 6px; max-width: 800px; }
/* v1.12: 狭幅でもページ全体がはみ出さないための共通対策 */
.tblwrap { overflow-x: auto; -webkit-overflow-scrolling: touch; max-width: 100%; }
.tblwrap > table { min-width: 540px; }
td, th { overflow-wrap: anywhere; }
.note, a, .lb { overflow-wrap: anywhere; }
img, canvas { max-width: 100%; }
@media (max-width: 640px) {
  body { padding: 10px; }
  .card { padding: 10px; }
  .row { flex-wrap: wrap; }
  .row > label:first-child { flex: 0 0 auto; }
  .row .note { flex: 1 1 100%; }
  select, input[type=text], input[type=number], input[type=file] { max-width: 100%; box-sizing: border-box; }
}
.qlink { font-size: 11px; color: #2196F3; text-decoration: none; border: 1px solid #90caf9; border-radius: 50%; width: 15px; height: 15px; display: inline-flex; align-items: center; justify-content: center; flex: 0 0 auto; }
/* v1.46: 狭幅 (スマホ) 対応。行は折り返し、項目名は潰さず、注記は行幅いっぱいに */
.row { flex-wrap: wrap; }
.row > label:first-child { flex: 0 0 auto; }
@media (max-width: 640px) {
  body { padding: 10px; }
  .card { padding: 10px; }
  .row label { width: 104px; }
  .row .note { flex: 1 1 100%; }
  .row input[type=range] { flex: 1 1 140px; }
  .row .val { flex-basis: 44px; width: 44px; }
  select, input[type=text], input[type=number], input[type=datetime-local] { max-width: 100%; box-sizing: border-box; }
}
</style></head><body>
<p class="note">配信: <a href="send">指定画像の送信 →</a> /
<a href="firmware">ファームウェア登録・今すぐ送信 →</a><br>
端末: <a href="history">通信履歴 →</a> /
<a href="devcfg">端末設定の遠隔配信 →</a>__REMOTE_LINK____GAS_LINK__<br>
その他: <a href="settings-guide">設定項目の説明 →</a> /
<a href="setup_check">初期設定チェック →</a>__ENV_LINK____UPDATE_LINK__ / バージョン __VERSION__</p>
<details class="card" id="card_adjust">
<summary>変換調整 (電子ペーパー表示プレビュー)</summary>
<p class="note">スライダーを動かすとプレビューが更新されます。「既定に保存」で自動取得にも反映されます。</p>
<div class="row"><label>自動調整</label><a class="qlink" href="settings-guide#g-auto" target="_blank" rel="noopener" title="この項目の説明を別タブで開く">?</a><input type="checkbox" id="auto">
<span class="note">ON の間は写真ごとに自動で最適化され、下の手動指定より優先されます</span></div>
<div class="row" id="row_auto_offset"><label>明るさの加減</label><input type="range" id="auto_bright_offset" min="-50" max="100" value="0"><span class="val" id="auto_bright_offset_v"></span>
<span class="note">自動調整の明るさ補正への加算 (自動調整ON時のみ)</span></div>
<div class="row" id="row_auto_factor"><label>自動調整の強さ</label><input type="range" id="auto_factor" min="0" max="200" value="100"><span class="val" id="auto_factor_v"></span>
<span class="note">自動の補正量全体への倍率 (100% が標準)</span></div>
<div class="row" id="row_auto_toggles"><label>自動の対象項目</label>
<label style="width:auto"><input type="checkbox" id="auto_use_dither"> 方式選択</label>
<label style="width:auto"><input type="checkbox" id="auto_use_brightness"> 明るさ</label>
<label style="width:auto"><input type="checkbox" id="auto_use_contrast"> コントラスト</label>
<label style="width:auto"><input type="checkbox" id="auto_use_saturation"> 彩度</label>
<label style="width:auto"><input type="checkbox" id="auto_use_gamma"> ガンマ</label>
<span class="note">OFF の項目は手動指定の値が使われます</span></div>
<div class="row" id="row_dither"><label>ディザ方式</label>
<select id="dither">__DITHER_OPTIONS__</select></div>
<div class="row" id="row_strength"><label>ディザ強さ</label><input type="range" id="strength" min="0" max="200" value="100"><span class="val" id="strength_v"></span></div>
<div class="row" id="row_brightness"><label>明るさ</label><input type="range" id="brightness" min="-100" max="100" value="0"><span class="val" id="brightness_v"></span></div>
<div class="row" id="row_contrast"><label>コントラスト</label><input type="range" id="contrast" min="20" max="300" value="100"><span class="val" id="contrast_v"></span></div>
<div class="row" id="row_saturation"><label>彩度</label><input type="range" id="saturation" min="0" max="300" value="100"><span class="val" id="saturation_v"></span></div>
<div class="row" id="row_gamma"><label>ガンマ</label><input type="range" id="gamma" min="20" max="300" value="100"><span class="val" id="gamma_v"></span></div>
<div class="row"><label>はめ込み</label><a class="qlink" href="settings-guide#g-fit" target="_blank" rel="noopener" title="この項目の説明を別タブで開く">?</a>
<select id="fit"><option value="blur">ぼかし背景</option><option value="fit">白背景フィット</option><option value="crop">切り抜き</option></select>
<label style="width:auto">パネル</label>
<select id="panel"><option value="gdep073e01">7.3" 800x480</option><option value="gdeb0709e01">7.09" 1200x1600</option></select>
<label style="width:auto">向き</label>
<select id="orientation"><option value="landscape">横</option><option value="portrait">縦</option></select>
<span class="note" id="orinote" style="display:none">運用設定で指定中 (プレビュー・配信では運用設定が優先されます)</span></div>
<p><button class="btn btn-green" id="save">この設定を既定に保存</button>
<button class="btn btn-gray" id="reset">既定に戻す</button></p>
<div class="row"><label>名前を付けて保存</label>
<input type="text" id="preset_name" placeholder="例: 屋外・明るめ" style="flex:1">
<button class="btn btn-green" id="preset_save">お気に入りに保存</button></div>
<p class="note">お気に入りは既定とは別に保存されます。呼び出し・削除はプレビュー側の「お気に入り」から行います。</p>
<p id="status"></p>
<p class="peerrow" style="display:none"><button class="btn" id="peerbtn_all">連携先へ全設定を今すぐ同期</button>
<span class="note" id="peerstat_all"></span><br>
<span class="note">設定は通常は自動で同期されます。このボタンは強制同期用です。</span></p>
</details>
<details class="card" open>
<summary>プレビュー (パネル表示の再現)</summary>
<p>
<button class="btn srcbtn active" data-src="latest">アルバムの最新</button>
<button class="btn btn-gray srcbtn" data-src="random">ランダム</button>
<label class="btn btn-gray" style="cursor:pointer">自分の画像<input type="file" id="file" accept="image/*" style="display:none"></label>
<button class="btn btn-gray" id="reconv">再変換</button>
</p>
<div class="row"><label>お気に入り</label>
<select id="preset" style="flex:1"></select>
<button class="btn" id="preset_apply">呼び出し</button>
<button class="btn btn-red" id="preset_del">削除</button>
<span class="note" id="preset_status"></span></div>
<p class="note">呼び出すと変換設定とプレビューに反映されます (既定には保存されません)。</p>
<p class="note" id="convstatus"></p>
<img id="preview" alt="preview">
<div class="bar" id="colorbar"></div>
<p class="note" id="colors"></p>
<p class="note" id="autoinfo"></p>
<p class="note" id="msginfo"></p>
<p class="note">帯プレビュー (帯だけを拡大表示)</p>
<img id="stripimg" alt="帯プレビュー">
<p class="note" id="stripkind"></p>
<div class="row"><label>配信先</label><select id="pvdevice"></select>
<button class="btn btn-green" id="pvsend">プレビューを ESP32 へ配信</button></div>
<p class="note">表示中のプレビューを選んだフレームへ送ります (Push 送信先だけが選べます)。</p>
<p class="note" id="pvsendstatus"></p>
</details>
<details class="card" id="card_band">
<summary>撮影日・天気帯の設定</summary>
<div class="row"><label>撮影日を表示</label><a class="qlink" href="settings-guide#g-date" target="_blank" rel="noopener" title="この項目の説明を別タブで開く">?</a><input type="checkbox" id="date_stamp">
<label style="width:auto">位置</label>
<select id="date_pos"><option value="bottom_left">左下</option><option value="bottom_center">下中央</option><option value="bottom_right">右下</option><option value="top_left">左上</option><option value="top_right">右上</option></select></div>
<div class="row"><label>撮影日のサイズ</label><input type="range" id="date_size" min="10" max="120" value="28"><span class="val" id="date_size_v"></span></div>
<div class="row"><label>撮影日の色</label>
<select id="date_color"><option value="black">黒</option><option value="white">白</option><option value="yellow">黄</option><option value="red">赤</option><option value="blue">青</option><option value="green">緑</option></select>
<label style="width:auto">縁の色</label>
<select id="date_outline_color"><option value="black">黒</option><option value="white">白</option><option value="yellow">黄</option><option value="red">赤</option><option value="blue">青</option><option value="green">緑</option></select>
<label style="width:auto">縁の太さ</label><input type="range" id="date_outline" min="0" max="8" value="2" style="flex:0 0 90px"><span class="val" id="date_outline_v"></span></div>
<p class="note">撮影日は変換時に画像へ焼き込まれます (例 2026/11/24)。色はパネルの6色から選びます。
プレビューにも反映されます (アップロード画像はEXIFが無いと表示されません)。</p>
<div class="row"><label>撮影場所を表示</label><a class="qlink" href="settings-guide#g-place" target="_blank" rel="noopener" title="この項目の説明を別タブで開く">?</a><input type="checkbox" id="date_place">
<span class="note">EXIFのGPSから市区町村レベルの地名を撮影日の下に重ねます</span></div>
<p class="note">撮影場所は写真の EXIF GPS を逆引きして得ます。GPS の無い写真では何も表示されません。</p>
<p class="note" id="placeinfo"></p>
<div class="row"><label>天気予報を表示</label><a class="qlink" href="settings-guide#g-weather" target="_blank" rel="noopener" title="この項目の説明を別タブで開く">?</a><input type="checkbox" id="weather">
<label style="width:auto">帯の位置</label>
<select id="weather_pos"><option value="bottom">下端</option><option value="top">上端</option></select>
<label style="width:auto">帯の背景</label>
<select id="weather_bg"><option value="white">白</option><option value="black">黒</option></select></div>
<div class="row"><label>天気の表示</label><a class="qlink" href="settings-guide#g-wxstyle" target="_blank" rel="noopener" title="この項目の説明を別タブで開く">?</a>
<span id="weather_styles"><label style="width:auto"><input type="checkbox" class="wxstyle" value="arrow"> 今日明日</label><label style="width:auto"><input type="checkbox" class="wxstyle" value="ampm"> 午前・午後</label><label style="width:auto"><input type="checkbox" class="wxstyle" value="hourly"> 1時間ごと</label><label style="width:auto"><input type="checkbox" class="wxstyle" value="weekly"> 1週間</label></span>
<span class="note">複数選ぶと帯の更新ごとに順番に切り替わります</span></div>
<div class="row"><label>帯の調整</label><a class="qlink" href="settings-guide#g-band-size" target="_blank" rel="noopener" title="この項目の説明を別タブで開く">?</a>
<label style="width:auto">帯のサイズ</label><input type="range" id="band_height" min="50" max="200" step="5" value="100" style="flex:0 0 110px"><span class="val" id="band_height_v"></span>
<label style="width:auto">予報の有効期限</label><input type="number" id="weather_valid_hours" min="1" max="72" step="1" style="flex:0 0 70px"><span class="note">時間</span></div>
<div class="row"><label>天気の地域</label><a class="qlink" href="settings-guide#g-weather" target="_blank" rel="noopener" title="この項目の説明を別タブで開く">?</a>
<label style="width:auto">緯度</label><input type="number" id="weather_lat" step="0.0001" min="-90" max="90" style="flex:0 0 110px">
<label style="width:auto">経度</label><input type="number" id="weather_lon" step="0.0001" min="-180" max="180" style="flex:0 0 110px">
<span class="note">既定は東京 (35.6812, 139.7671)</span></div>
<div class="row"><label>住所で指定</label>
<input type="text" id="weather_addr" placeholder="住所 (例: 東京都千代田区)" style="flex:1 1 200px">
<button class="btn" id="weather_geo_btn" type="button">検索</button>
<button class="btn" id="weather_test_btn" type="button">取得を確認</button></div>
<div class="row" id="weather_cands" style="display:none"><label></label><span id="weather_cands_list"></span></div>
<div class="row"><label></label><span class="note" id="weather_test_result">候補を選ぶと緯度・経度に反映されます。「取得を確認」で保存前に予報が取れるか確かめられます</span></div>
<p class="note">天気は Open-Meteo の予報を画面端の帯に表示します。帯は端末側で合成されます。詳しくは<a href="settings-guide#g-weather" target="_blank" rel="noopener">設定ガイド</a>へ。</p>
<div class="row"><label>メッセージボード</label><a class="qlink" href="settings-guide#g-msg" target="_blank" rel="noopener" title="この項目の説明を別タブで開く">?</a><input type="checkbox" id="msg_board">
<span class="note">ON の間、表示期間中のメッセージが天気の代わりに帯へ表示されます (登録は下の「メッセージボード」カードから)</span></div>
<div class="row"><label>帯を写真に重ねる</label><a class="qlink" href="settings-guide#g-overlay" target="_blank" rel="noopener" title="この項目の説明を別タブで開く">?</a><input type="checkbox" id="band_overlay">
<span class="note">ON にすると帯の土台 (無地) を予約せず写真を全面に表示し、帯は写真の端に重なって表示されます (既定は OFF で、従来どおり土台を用意します)</span></div>
<p class="note">重ねる設定では、撮影日・撮影場所が帯と重なる位置にある場合、帯が表示されている間はその部分が帯に覆われます。ON/OFF を切り替えると、写真が一度だけ全件作り直し・送り直しになります。</p>
<p><button class="btn btn-green" id="save2">この設定を既定に保存</button></p>
<p id="status2"></p>
</details>
<details class="card">
<summary>運用設定 (よく変更する項目)</summary>
<p class="note">配信間隔やサイクルの上限などは、アドオン設定を変更しなくても
ここで変更できます。変更は次のサイクルから再起動なしで反映されます。
「未設定に戻す」と、基本値 (アドオン設定 / .env の値) が効くようになります。</p>
<div id="opsarea"><p class="note">読み込み中...</p></div>
<p id="opsstatus"></p>
</details>
<details class="card">
<summary>デバイス別アルバム</summary>
<p class="note">フレームごとに専用のアルバム (URL またはフォルダパス、1行に1つ) を設定できます。空欄で既定のアルバムに戻ります。</p>
<div id="devalbums"><p class="note">読み込み中...</p></div>
<p id="devstatus"></p>
</details>
<details class="card">
<summary>デバイス別 天気の地域</summary>
<p class="note">フレームごとに設置場所 (住所) を設定すると、その地域の予報が帯に表示されます。空欄で全体設定に戻ります。</p>
<div id="devweather"><p class="note">読み込み中...</p></div>
<p id="devwxstatus"></p>
</details>
<details class="card">
<summary>デバイス別 帯表示</summary>
<p class="note">端末ごとに帯の表示 ON/OFF を選べます (既定は表示 ON)。OFF にした端末には帯ファイルが送られなくなります。</p>
<div id="devband"><p class="note">読み込み中...</p></div>
<p id="devbandstatus"></p>
</details>
<details class="card">
<summary>デバイス別 表示設定</summary>
<p class="note">端末ごとに全体設定を上書きできます。各項目は「全体に従う」が既定で、変えた項目だけがその端末に効きます。</p>
<p class="note">プレビューは全体設定での見え方のままです。端末側の WebUI から変更された場合は、ハートビート経由でここへ反映されます。</p>
<div id="devsettings"><p class="note">読み込み中...</p></div>
<p id="devsetstatus"></p>
</details>
<details class="card">
<summary>メッセージボード</summary>
<p class="note">天気の帯の代わりに任意の文字を表示します。表示期間中のメッセージが天気より優先されます。登録内容は設定の自動同期で連携先にも伝わります。</p>
<div id="msglist"><p class="note">読み込み中...</p></div>
<h3 id="msgformtitle">メッセージを追加</h3>
<div class="row"><label>文字</label><input type="text" id="msg_text" maxlength="100" placeholder="例: 今日は燃えるゴミの日" style="flex:1"></div>
<div class="row"><label>表示期間</label><input type="datetime-local" id="msg_start"><span style="margin:0 6px">〜</span><input type="datetime-local" id="msg_end"></div>
<div class="row"><label>対象端末</label><label style="width:auto"><input type="checkbox" id="msg_all" checked> 全端末</label><span id="msg_devices"></span></div>
<div class="row"><label>天気も表示</label><input type="checkbox" id="msg_merge"><span class="note">帯の中に天気予報も一緒に表示します</span>
<label style="width:auto">有効</label><input type="checkbox" id="msg_enabled" checked></div>
<p class="note">帯プレビュー (入力中の文字で表示)</p>
<img id="msgstripimg" alt="帯プレビュー">
<p class="note" id="msgstripkind"></p>
<p><button class="btn btn-green" id="msg_save">保存</button>
<button class="btn btn-gray" id="msg_cancel" style="display:none">編集をやめる</button></p>
<p id="msgstatus"></p>
</details>
<details class="card">
<summary>デバイス登録</summary>
<p class="note">フレーム (ESP32) を登録すると配信対象に含まれます。拠点名は表示名に使われます。</p>
<div id="reglist"><p class="note">読み込み中...</p></div>
<h3 id="regformtitle">デバイスを追加</h3>
<div class="row"><label>拠点名</label><input type="text" id="reg_name" placeholder="例: 実家 リビング" style="flex:1"></div>
<div class="row"><label>種別</label>
<select id="reg_kind"><option value="push">Push (サーバーから送信)</option><option value="pull">Pull (端末が取得)</option></select>
<label style="width:auto">パネル</label>
<select id="reg_panel"><option value="gdep073e01">gdep073e01 (7色 800x480)</option><option value="gdeb0709e01">gdeb0709e01 (Spectra6 1600x1200)</option></select></div>
<div class="row" id="reg_url_row"><label>URL</label><input type="text" id="reg_url" placeholder="例: http://192.168.0.50 または http://example.duckdns.org/" style="flex:1"></div>
<div class="row" id="reg_id_row" style="display:none"><label>デバイスID</label><input type="text" id="reg_device_id" placeholder="例: epd-1a2b3c" style="flex:1">
<span class="note" id="reg_id_note">端末のハートビートに含まれる device_id です</span></div>
<p><button class="btn btn-green" id="reg_save">登録</button>
<button class="btn btn-gray" id="reg_cancel" style="display:none">編集をやめる</button></p>
<p id="regstatus"></p>
</details>
<div class="card">
<h2>リンク</h2>
<div id="linklist"><p class="note">読み込み中...</p></div>
</div>
<script>
const $ = id => document.getElementById(id);
const BASE_PATH = "__INGRESS__";
const PEER_SYNC = __PEER_SYNC__;
let source = "latest", timer = null, seq = 0;
const BASE = __BASE_CFG__;
function token() { return localStorage.getItem("epd_token") || ""; }
async function api(path, body) {
  const opt = { method: body ? "POST" : "GET", headers: { "Content-Type": "application/json", "X-API-Token": token() } };
  if (body) opt.body = JSON.stringify(body);
  let r = await fetch(BASE_PATH + path, opt);
  if (r.status === 403 || r.status === 401) {
    const t = prompt("APIトークンを入力してください (アドオン設定の api_token)");
    if (t) { localStorage.setItem("epd_token", t); return api(path, body); }
  }
  return r;
}
function params() {
  return { auto: $("auto").checked,
    auto_bright_offset: parseInt($("auto_bright_offset").value),
    auto_factor: $("auto_factor").value / 100,
    auto_use_dither: $("auto_use_dither").checked,
    auto_use_brightness: $("auto_use_brightness").checked,
    auto_use_contrast: $("auto_use_contrast").checked,
    auto_use_saturation: $("auto_use_saturation").checked,
    auto_use_gamma: $("auto_use_gamma").checked,
    dither: $("dither").value, strength: $("strength").value / 100,
    brightness: parseInt($("brightness").value), contrast: $("contrast").value / 100,
    saturation: $("saturation").value / 100, gamma: $("gamma").value / 100,
    fit: $("fit").value, panel: $("panel").value, orientation: $("orientation").value,
    date_stamp: $("date_stamp").checked, date_pos: $("date_pos").value,
    date_size: parseInt($("date_size").value), date_color: $("date_color").value,
    date_outline_color: $("date_outline_color").value,
    date_outline: parseInt($("date_outline").value),
    date_place: $("date_place").checked,
    weather: $("weather").checked, weather_pos: $("weather_pos").value,
    weather_bg: $("weather_bg").value, msg_board: $("msg_board").checked,
    band_overlay: $("band_overlay").checked,
    weather_styles: ["arrow", "ampm", "hourly", "weekly"].filter(v => document.querySelector('.wxstyle[value="' + v + '"]').checked),
    weather_style: (document.querySelector(".wxstyle:checked") || {}).value || "arrow",
    band_height: parseInt($("band_height").value),
    weather_valid_hours: parseInt($("weather_valid_hours").value) || 6,
    weather_lat: parseFloat($("weather_lat").value) || 35.6812,
    weather_lon: parseFloat($("weather_lon").value) || 139.7671 };
}
function showVals() {
  $("strength_v").textContent = $("strength").value + "%";
  $("brightness_v").textContent = $("brightness").value;
  $("contrast_v").textContent = $("contrast").value + "%";
  $("saturation_v").textContent = $("saturation").value + "%";
  $("gamma_v").textContent = ($("gamma").value / 100).toFixed(2);
  $("date_size_v").textContent = $("date_size").value + "px";
  $("band_height_v").textContent = $("band_height").value + "%";
  $("date_outline_v").textContent = $("date_outline").value + "px";
  $("auto_bright_offset_v").textContent = $("auto_bright_offset").value;
  $("auto_factor_v").textContent = $("auto_factor").value + "%";
}
function applyAutoVisibility() {
  // v1.32 (③): 自動調整で効かない手動項目を隠す。隠した行の値も
  // 保存対象のまま (display の切り替えだけ)。
  // - 自動 OFF: 自動専用の3行 (加減・強さ・対象項目) を隠す
  // - 自動 ON: 対象トグルが ON の項目の手動行を隠す (手動値が自動値で
  //   上書きされるため)。明るさの加減は明るさトグル OFF だと効か
  //   ないので、そのときも隠す
  const auto = $("auto").checked;
  const show = (id, on) => { $(id).style.display = on ? "" : "none"; };
  show("row_auto_offset", auto && $("auto_use_brightness").checked);
  show("row_auto_factor", auto);
  show("row_auto_toggles", auto);
  show("row_dither", !(auto && $("auto_use_dither").checked));
  show("row_strength", !(auto && $("auto_use_dither").checked));
  show("row_brightness", !(auto && $("auto_use_brightness").checked));
  show("row_contrast", !(auto && $("auto_use_contrast").checked));
  show("row_saturation", !(auto && $("auto_use_saturation").checked));
  show("row_gamma", !(auto && $("auto_use_gamma").checked));
}
async function refresh() {
  showVals();
  const my = ++seq;
  $("convstatus").textContent = "変換中...";
  try {
    const r = await api("/api/preview", { source, params: params() });
    const j = await r.json();
    if (!r.ok) throw new Error(j.error || r.status);
    if (my !== seq) return;
    $("preview").src = "data:image/png;base64," + j.png;
    const cmap = { "黒": "#000", "白": "#fff", "黄": "#ff0", "赤": "#f00", "青": "#00f", "緑": "#008000", "灰": "#dcdcdc" };
    $("colorbar").innerHTML = Object.entries(j.colors).map(([k, v]) =>
      `<div style="width:${v}%;background:${cmap[k] || "#888"}" title="${k} ${v}%"></div>`).join("");
    $("colors").textContent = Object.entries(j.colors).map(([k, v]) => `${k} ${v}%`).join(" / ");
    if (j.auto) {
      const a = j.auto;
      $("autoinfo").textContent = `自動調整の採用値: 方式 ${a.dither_label || a.dither} / 強さ ${a.strength} / 明るさ ${a.brightness} / コントラスト ${a.contrast} / 彩度 ${a.saturation} / ガンマ ${a.gamma}` +
        (a.bright_offset !== undefined ? ` (明るさの加減 ${a.bright_offset} / 自動の強さ ${a.factor})` : "");
    } else {
      $("autoinfo").textContent = "";
    }
    if ($("date_place").checked) {
      $("placeinfo").textContent = j.place ? `撮影場所: ${j.place}` : "撮影場所: 場所なし (この写真にはGPS情報がありません)";
    } else {
      $("placeinfo").textContent = "";
    }
    $("msginfo").textContent = j.message ? `メッセージボード表示中: ${j.message}` : "";
    $("convstatus").textContent = `変換 ${j.ms} ms`;
    refreshStrip();
  } catch (e) { $("convstatus").textContent = "エラー: " + e.message; }
}
const STRIP_KIND_JA = { message: "メッセージ", merged: "メッセージ + 天気予報", weather: "天気予報", blank: "無地 (帯の内容なし)" };
async function refreshStrip() {
  try {
    const r = await api("/api/strip/preview", { params: params() });
    const j = await r.json();
    if (!r.ok) throw new Error(j.error || r.status);
    $("stripimg").src = "data:image/png;base64," + j.png;
    $("stripkind").textContent = "現在の帯: " + (STRIP_KIND_JA[j.kind] || j.kind) + (j.text ? ` 「${j.text}」` : "");
  } catch (e) { $("stripkind").textContent = "帯プレビューを表示できませんでした: " + e.message; }
}
let msgStripTimer = null;
function scheduleMsgStrip() { clearTimeout(msgStripTimer); msgStripTimer = setTimeout(refreshMsgStrip, 250); }
async function refreshMsgStrip() {
  try {
    const r = await api("/api/strip/preview", { params: params(), text: $("msg_text").value, merge_weather: $("msg_merge").checked });
    const j = await r.json();
    if (!r.ok) throw new Error(j.error || r.status);
    $("msgstripimg").src = "data:image/png;base64," + j.png;
    $("msgstripkind").textContent = "帯の見た目: " + (STRIP_KIND_JA[j.kind] || j.kind);
  } catch (e) { $("msgstripkind").textContent = "帯プレビューを表示できませんでした: " + e.message; }
}
function schedule() { clearTimeout(timer); timer = setTimeout(refresh, 250); }
function applyParams(p) {
  if (!p) return;
  if (p.auto !== undefined) $("auto").checked = !!p.auto;
  if (p.auto_bright_offset !== undefined) $("auto_bright_offset").value = p.auto_bright_offset;
  if (p.auto_factor !== undefined) $("auto_factor").value = Math.round(p.auto_factor * 100);
  for (const k of ["auto_use_dither", "auto_use_brightness", "auto_use_contrast", "auto_use_saturation", "auto_use_gamma"])
    if (p[k] !== undefined) $(k).checked = !!p[k];
  if (p.dither) $("dither").value = p.dither;
  if (p.strength !== undefined) $("strength").value = Math.round(p.strength * 100);
  if (p.brightness !== undefined) $("brightness").value = p.brightness;
  if (p.contrast !== undefined) $("contrast").value = Math.round(p.contrast * 100);
  if (p.saturation !== undefined) $("saturation").value = Math.round(p.saturation * 100);
  if (p.gamma !== undefined) $("gamma").value = Math.round(p.gamma * 100);
  if (p.fit) $("fit").value = p.fit;
  if (p.panel) $("panel").value = p.panel;
  if (p.orientation) $("orientation").value = p.orientation;
  if (p.date_stamp !== undefined) $("date_stamp").checked = !!p.date_stamp;
  if (p.date_pos) $("date_pos").value = p.date_pos;
  if (p.date_size !== undefined) $("date_size").value = p.date_size;
  if (p.date_color) $("date_color").value = p.date_color;
  if (p.date_outline_color) $("date_outline_color").value = p.date_outline_color;
  if (p.date_outline !== undefined) $("date_outline").value = p.date_outline;
  if (p.date_place !== undefined) $("date_place").checked = !!p.date_place;
  if (p.weather !== undefined) $("weather").checked = !!p.weather;
  if (p.msg_board !== undefined) $("msg_board").checked = !!p.msg_board;
  if (p.band_overlay !== undefined) $("band_overlay").checked = !!p.band_overlay;
  if (p.weather_pos) $("weather_pos").value = p.weather_pos;
  if (p.weather_bg) $("weather_bg").value = p.weather_bg;
  const wstyles = (p.weather_styles && p.weather_styles.length) ? p.weather_styles : [p.weather_style || "arrow"];
  document.querySelectorAll(".wxstyle").forEach(c => { c.checked = wstyles.includes(c.value); });
  if (p.band_height !== undefined) $("band_height").value = p.band_height;
  if (p.weather_valid_hours !== undefined) $("weather_valid_hours").value = p.weather_valid_hours;
  if (p.weather_lat !== undefined) $("weather_lat").value = p.weather_lat;
  if (p.weather_lon !== undefined) $("weather_lon").value = p.weather_lon;
  showVals();
  applyAutoVisibility();
}
document.querySelectorAll("input[type=range], input[type=checkbox], input[type=number], select").forEach(el => el.addEventListener("input", schedule));
document.querySelectorAll(".srcbtn").forEach(b => b.addEventListener("click", () => {
  document.querySelectorAll(".srcbtn").forEach(x => x.classList.remove("active"));
  b.classList.add("active"); source = b.dataset.src; refresh();
}));
$("reconv").addEventListener("click", () => {
  // 再変換 (v1.32、④): 表示中の写真そのものを現在の設定で変換し直す。
  // ランダムでも写真は変えない (サーバー側 src="same" が前回画像を返す)
  const s = source; source = "same"; refresh(); source = s;
});
$("auto").addEventListener("change", applyAutoVisibility);
for (const k of ["auto_use_dither", "auto_use_brightness", "auto_use_contrast", "auto_use_saturation", "auto_use_gamma"])
  $(k).addEventListener("change", applyAutoVisibility);
$("file").addEventListener("change", async e => {
  const f = e.target.files[0]; if (!f) return;
  const rd = new FileReader();
  rd.onload = async () => {
    await api("/api/upload", { data: rd.result.split(",")[1] });
    source = "upload"; refresh();
  };
  rd.readAsDataURL(f);
});
async function loadPvDevices() {
  try {
    const r = await api("/api/send/devices");
    const j = await r.json();
    const sel = $("pvdevice");
    sel.innerHTML = "";
    for (const d of (j.devices || [])) {
      const o = document.createElement("option");
      o.value = d.entry;
      o.textContent = (d.label || d.url) + (d.panel !== "gdep073e01" ? " (" + d.panel + ")" : "");
      sel.appendChild(o);
    }
    if (!sel.options.length) {
      const o = document.createElement("option");
      o.value = ""; o.textContent = "(Push送信先が設定されていません)";
      sel.appendChild(o);
    }
  } catch (e) {}
}
$("pvsend").addEventListener("click", async () => {
  const entry = $("pvdevice").value;
  if (!entry) { $("pvsendstatus").textContent = "配信先がありません (Push送信先デバイスが設定されていません)"; return; }
  $("pvsend").disabled = true;
  $("pvsendstatus").textContent = "配信中...";
  try {
    const r = await api("/api/preview/send", { params: params(), devices: [entry] });
    const t = await r.text();
    let j = null;
    try { j = t ? JSON.parse(t) : null; } catch (e) {}
    if (!j) throw new Error("サーバーから正しい応答が返りませんでした (HTTP " + r.status + (t ? "" : "、応答が空") + ")");
    if (!r.ok || j.error) throw new Error(j.error || ("HTTP " + r.status));
    $("pvsendstatus").textContent = (j.results || []).map(x =>
      x.device + ": " + (x.ok ? "配信しました" : "失敗") + " (" + x.detail + ")").join(" / ");
  } catch (e) { $("pvsendstatus").textContent = "エラー: " + e.message; }
  $("pvsend").disabled = false;
});
let presets = {};
function renderPresets() {
  const sel = $("preset");
  sel.innerHTML = "";
  const names = Object.keys(presets);
  if (!names.length) {
    const o = document.createElement("option");
    o.value = ""; o.textContent = "(保存なし)";
    sel.appendChild(o);
    return;
  }
  for (const n of names) {
    const o = document.createElement("option");
    o.value = n; o.textContent = n;
    sel.appendChild(o);
  }
}
async function loadPresets() {
  try {
    const r = await api("/api/presets");
    const j = await r.json();
    presets = j.presets || {};
    renderPresets();
  } catch (e) {}
}
$("preset_save").addEventListener("click", async () => {
  const name = $("preset_name").value.trim();
  if (!name) { $("status").textContent = "お気に入りの名前を入力してください"; return; }
  if (presets[name] && !confirm(`「${name}」は既にあります。上書きしますか`)) return;
  const r = await api("/api/presets", { action: "save", name, params: params() });
  const j = await r.json();
  if (r.ok) {
    presets = j.presets || {}; renderPresets(); $("preset").value = name;
    $("status").textContent = `お気に入り「${name}」を保存しました`;
  } else $("status").textContent = "お気に入りの保存に失敗しました: " + (j.error || r.status);
});
$("preset_apply").addEventListener("click", () => {
  const name = $("preset").value;
  if (!name || !presets[name]) { $("preset_status").textContent = "呼び出すお気に入りがありません"; return; }
  applyParams(presets[name]);
  $("preset_name").value = name;
  refresh();
  $("preset_status").textContent = `お気に入り「${name}」を呼び出しました (既定には保存されていません)`;
});
$("preset_del").addEventListener("click", async () => {
  const name = $("preset").value;
  if (!name) return;
  if (!confirm(`お気に入り「${name}」を削除しますか`)) return;
  const r = await api("/api/presets", { action: "delete", name });
  const j = await r.json();
  if (r.ok) {
    presets = j.presets || {}; renderPresets();
    $("preset_status").textContent = `お気に入り「${name}」を削除しました`;
  }
});
async function saveSettings() {
  const r = await api("/api/settings", { params: params() });
  const now = new Date();
  const hh = String(now.getHours()).padStart(2, "0");
  const mm = String(now.getMinutes()).padStart(2, "0");
  const msg = r.ok ? `保存しました (${hh}:${mm})。次の自動取得サイクルから反映されます` : "保存に失敗しました";
  $("status").textContent = msg;
  const s2 = $("status2"); if (s2) s2.textContent = msg;
  if (r.ok) clearSettingsDirty();
}
$("save").addEventListener("click", saveSettings);
$("save2").addEventListener("click", saveSettings);
// v1.58: 変換調整・帯設定のどちらかを変更したら、両カードの
// 保存ボタンに「未保存」と分かる見た目を付ける。
function markSettingsDirty() {
  for (const id of ["save", "save2"]) {
    const b = $(id); if (!b) continue;
    b.classList.add("btn-dirty");
    if (!b.dataset.dirty) { b.dataset.dirty = "1"; b.textContent = "この設定を既定に保存 (未保存の変更あり)"; }
  }
}
function clearSettingsDirty() {
  for (const id of ["save", "save2"]) {
    const b = $(id); if (!b) continue;
    b.classList.remove("btn-dirty");
    if (b.dataset.dirty) { delete b.dataset.dirty; b.textContent = "この設定を既定に保存"; }
  }
}
for (const cid of ["card_adjust", "card_band"]) {
  const card = $(cid);
  if (card) {
    card.addEventListener("input", markSettingsDirty);
    card.addEventListener("change", markSettingsDirty);
  }
}
let opsItems = {}, opsBaseLabel = "";
function opsControl(key, item) {
  const ctl = item.control, cur = item.value;
  const wrap = document.createElement("span");
  wrap.style.display = "flex"; wrap.style.alignItems = "center"; wrap.style.gap = "8px"; wrap.style.flex = "1";
  if (ctl.kind === "select") {
    const sel = document.createElement("select");
    for (const o of ctl.options) {
      const op = document.createElement("option");
      op.value = o; op.textContent = (ctl.labels && ctl.labels[o]) || o;
      sel.appendChild(op);
    }
    sel.value = cur;
    sel.addEventListener("change", () => opsSave(key, sel.value));
    wrap.appendChild(sel);
  } else if (ctl.kind === "range") {
    const rg = document.createElement("input");
    rg.type = "range"; rg.min = ctl.min; rg.max = ctl.max; rg.value = cur; rg.style.flex = "1";
    const num = document.createElement("input");
    num.type = "number"; num.min = ctl.min; num.max = ctl.max; num.value = cur;
    num.style.width = "90px";
    rg.addEventListener("input", () => num.value = rg.value);
    rg.addEventListener("change", () => opsSave(key, parseInt(num.value)));
    num.addEventListener("change", () => { rg.value = num.value; opsSave(key, parseInt(num.value)); });
    wrap.appendChild(rg); wrap.appendChild(num);
  } else if (ctl.kind === "text") {
    const inp = document.createElement("input");
    inp.type = "text"; inp.value = cur == null ? "" : cur; inp.style.flex = "1";
    inp.placeholder = "(空欄可)";
    inp.addEventListener("change", () => opsSave(key, inp.value));
    wrap.appendChild(inp);
  } else if (ctl.kind === "panels") {
    for (const p of ["gdep073e01", "gdeb0709e01"]) {
      const lb = document.createElement("label");
      lb.style.width = "auto";
      const ck = document.createElement("input");
      ck.type = "checkbox"; ck.checked = (cur || []).includes(p);
      ck.addEventListener("change", () => {
        const chosen = [...wrap.querySelectorAll("input[type=checkbox]")]
          .filter(x => x.checked).map(x => x.dataset.panel);
        if (!chosen.length) { ck.checked = true; $("opsstatus").textContent = "パネルは最低1つ選んでください"; return; }
        opsSave(key, chosen);
      });
      ck.dataset.panel = p;
      lb.appendChild(ck); lb.appendChild(document.createTextNode(" " + p));
      wrap.appendChild(lb);
    }
  }
  return wrap;
}
const OPS_GUIDE = { interval_minutes: "g-ops-cycle", limit_per_cycle: "g-ops-cycle",
  spool_limit: "g-ops-cycle",
  mode: "g-ops-mode", newest_per_cycle: "g-ops-cycle", random_per_cycle: "g-ops-cycle",
  burst_window_sec: "g-ops-cycle", delivery_mode: "g-ops-delivery", panels: "g-ops",
  aspect: "g-ops-orient", fit: "g-ops-orient", orientation: "g-ops-orient",
  portrait_rotate: "g-ops-rotate", alert_after_failures: "g-ops-alert",
  alert_notify_service: "g-ops-alert" };
function renderOps() {
  const area = $("opsarea");
  area.innerHTML = "";
  for (const key of Object.keys(opsItems)) {
    const item = opsItems[key];
    const row = document.createElement("div");
    row.className = "row";
    const lab = document.createElement("label");
    lab.textContent = item.label;
    row.appendChild(lab);
    const q = document.createElement("a");
    q.className = "qlink"; q.textContent = "?";
    q.href = "settings-guide#" + (OPS_GUIDE[key] || "g-ops");
    q.target = "_blank"; q.rel = "noopener";
    q.title = "この項目の説明を別タブで開く";
    row.appendChild(q);
    row.appendChild(opsControl(key, item));
    const src = document.createElement("span");
    src.className = "note";
    src.textContent = item.source === "webui" ? "WebUIで指定中" : ("基本値 (" + opsBaseLabel + ")");
    row.appendChild(src);
    if (item.source === "webui") {
      const un = document.createElement("button");
      un.className = "btn btn-gray"; un.textContent = "未設定に戻す";
      un.addEventListener("click", () => opsSave(key, null));
      row.appendChild(un);
    }
    area.appendChild(row);
  }
}
function syncOriNote() {
  // 運用設定で向きが指定されているときは、実配信と同じく運用設定が
  // 優先される。セレクタを実効値に合わせ、その旨を表示する (v1.30.2)
  const it = opsItems.orientation;
  const on = !!(it && it.source === "webui");
  $("orinote").style.display = on ? "" : "none";
  if (on) $("orientation").value = it.value;
}
async function loadOps() {
  try {
    const r = await api("/api/ops"); const j = await r.json();
    if (!r.ok) throw new Error(j.error || r.status);
    opsItems = j.items || {}; opsBaseLabel = j.base_label || "";
    renderOps();
    syncOriNote();
  } catch (e) { $("opsarea").innerHTML = "<p class='note'>読み込めませんでした: " + e.message + "</p>"; }
}
async function opsSave(key, value) {
  $("opsstatus").textContent = "保存中...";
  try {
    const r = await api("/api/ops", { values: { [key]: value } });
    const j = await r.json();
    if (!r.ok) throw new Error(j.error || r.status);
    opsItems = j.items || {}; opsBaseLabel = j.base_label || "";
    renderOps();
    syncOriNote();
    if (key === "orientation" || key === "portrait_rotate") refresh();
    $("opsstatus").textContent = "保存しました。次のサイクルから反映されます (再起動は不要です)";
  } catch (e) { $("opsstatus").textContent = "保存に失敗しました: " + e.message; }
}
$("reset").addEventListener("click", async () => {
  const r = await api("/api/settings"); const j = await r.json();
  applyParams(j.settings); syncOriNote(); refresh();
});
async function loadDevAlbums() {
  try {
    const r = await api("/api/device-albums"); const j = await r.json();
    if (!r.ok) throw new Error(j.error || r.status);
    renderDevAlbums(j);
  } catch (e) { $("devalbums").innerHTML = "<p class='note'>読み込めませんでした: " + e.message + "</p>"; }
}
function renderDevAlbums(j) {
  const wrap = $("devalbums");
  wrap.innerHTML = "";
  if (j.notice) {
    const np = document.createElement("p");
    np.className = "note"; np.style.color = "#c00";
    np.textContent = j.notice;
    wrap.appendChild(np);
  }
  const albums = j.albums || {};
  if (!(j.devices || []).length) {
    wrap.innerHTML = "<p class='note'>既知のデバイスがありません (Push送信先の登録やハートビート受信後に表示されます)</p>";
    return;
  }
  for (const d of j.devices) {
    const row = document.createElement("div");
    row.style.marginBottom = "10px";
    const kind = d.kind === "push" ? "Push送信先" : (d.kind === "heartbeat" ? "ハートビート (プル型・共通アルバム)" : (d.kind === "pull" ? "プル型 (共通アルバム)" : "保存済み"));
    const cur = (albums[d.key] || []).join("\\n");
    const escHtml = s => String(s).replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
    row.innerHTML = `<div><b>${escHtml(d.label)}</b> <span class="note">${kind}</span></div>`;
    const ta = document.createElement("textarea");
    ta.rows = 2; ta.style.width = "100%"; ta.style.boxSizing = "border-box";
    ta.placeholder = "空欄 = 既定のアルバム (1行に1つ: 共有アルバムURL / フォルダパス)";
    ta.value = cur;
    const btn = document.createElement("button");
    btn.className = "btn btn-green"; btn.textContent = "保存";
    btn.addEventListener("click", async () => {
      $("devstatus").textContent = "保存中...";
      try {
        const vals = ta.value.split(/[\\n,]/).map(s => s.trim()).filter(s => s);
        const r = await api("/api/device-albums", { values: { [d.key]: vals } });
        const jj = await r.json();
        if (!r.ok) throw new Error(jj.error || r.status);
        renderDevAlbums(jj);
        $("devstatus").textContent = "保存しました。次のサイクルから反映されます (再起動は不要です)";
      } catch (e) { $("devstatus").textContent = "保存に失敗しました: " + e.message; }
    });
    row.appendChild(ta); row.appendChild(btn);
    wrap.appendChild(row);
  }
}
async function loadDevWeather() {
  wireWeatherGeo();
  try {
    const r = await api("/api/device-weather"); const j = await r.json();
    if (!r.ok) throw new Error(j.error || r.status);
    renderDevWeather(j);
  } catch (e) { $("devweather").innerHTML = "<p class='note'>読み込めませんでした: " + e.message + "</p>"; }
}
function renderDevWeather(j) {
  const wrap = $("devweather");
  wrap.innerHTML = "";
  const settings = j.settings || {};
  if (!(j.devices || []).length) {
    wrap.innerHTML = "<p class='note'>既知のデバイスがありません (Push送信先の登録やハートビート受信後に表示されます)</p>";
    return;
  }
  const escHtml = s => String(s).replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  for (const d of j.devices) {
    const row = document.createElement("div");
    row.style.marginBottom = "10px";
    const kind = d.kind === "push" ? "Push送信先" : (d.kind === "heartbeat" ? "ハートビート" : (d.kind === "pull" ? "プル型 (フィードで確認)" : "保存済み"));
    const cur = settings[d.key] || {};
    const latlon = (cur.lat != null && cur.lon != null)
      ? `<div class="note">緯度経度: ${cur.lat.toFixed(4)}, ${cur.lon.toFixed(4)} (この地域の予報を使います)</div>`
      : `<div class="note">未設定 (全体設定の地域を使います)</div>`;
    row.innerHTML = `<div><b>${escHtml(d.label)}</b> <span class="note">${kind}</span></div>` + latlon;
    const inp = document.createElement("input");
    inp.type = "text"; inp.style.width = "100%"; inp.style.boxSizing = "border-box";
    inp.placeholder = "住所 (例: 東京都千代田区) — 空欄で全体設定に戻す";
    inp.value = cur.address || "";
    const llrow = document.createElement("div");
    llrow.style.marginTop = "4px";
    const latInp = document.createElement("input");
    latInp.type = "number"; latInp.step = "0.0001"; latInp.min = "-90"; latInp.max = "90";
    latInp.placeholder = "緯度"; latInp.style.width = "110px";
    latInp.value = cur.lat != null ? cur.lat : "";
    const lonInp = document.createElement("input");
    lonInp.type = "number"; lonInp.step = "0.0001"; lonInp.min = "-180"; lonInp.max = "180";
    lonInp.placeholder = "経度"; lonInp.style.width = "110px";
    lonInp.value = cur.lon != null ? cur.lon : "";
    llrow.appendChild(document.createTextNode("緯度 ")); llrow.appendChild(latInp);
    llrow.appendChild(document.createTextNode(" 経度 ")); llrow.appendChild(lonInp);
    llrow.appendChild(document.createTextNode(" (住所検索で見つからない場合の直接入力)"));
    const candBox = document.createElement("div");
    candBox.style.display = "none"; candBox.style.marginTop = "4px";
    const testOut = document.createElement("div");
    testOut.className = "note"; testOut.style.marginTop = "4px";
    const mkBtn = (label, cls) => {
      const b = document.createElement("button");
      b.className = cls || "btn"; b.textContent = label; b.style.marginRight = "6px";
      return b;
    };
    const geoBtn = mkBtn("検索");
    geoBtn.addEventListener("click", async () => {
      const addr = inp.value.trim();
      if (!addr) { testOut.textContent = "住所を入力してください"; return; }
      testOut.textContent = "検索中...";
      try {
        const r = await api("/api/weather/geocode", { address: addr });
        const jj = await r.json();
        if (!r.ok) throw new Error(jj.error || r.status);
        const cands = jj.candidates || [];
        candBox.innerHTML = "";
        if (!cands.length) {
          testOut.textContent = "候補が見つかりませんでした。住所を変えるか、緯度経度を直接入力してください";
          candBox.style.display = "none";
          return;
        }
        for (const c of cands) {
          const cb = document.createElement("button");
          cb.className = "btn"; cb.style.display = "block"; cb.style.marginBottom = "4px";
          cb.textContent = `${c.label} (${Number(c.lat).toFixed(4)}, ${Number(c.lon).toFixed(4)})`;
          cb.addEventListener("click", () => {
            inp.value = c.label; latInp.value = c.lat; lonInp.value = c.lon;
            candBox.style.display = "none";
            testOut.textContent = "候補を選びました。「取得を確認」で予報が取れるか確かめてから保存してください";
          });
          candBox.appendChild(cb);
        }
        candBox.style.display = "block";
        testOut.textContent = "候補から選んでください";
      } catch (e) { testOut.textContent = "検索に失敗しました: " + e.message; }
    });
    const testBtn = mkBtn("取得を確認");
    testBtn.addEventListener("click", async () => {
      testOut.textContent = "予報を取得中...";
      try {
        const body = { address: inp.value.trim() };
        if (latInp.value !== "" && lonInp.value !== "") {
          body.lat = parseFloat(latInp.value); body.lon = parseFloat(lonInp.value);
        }
        const r = await api("/api/weather/test", body);
        const jj = await r.json();
        if (!r.ok) throw new Error(jj.error || r.status);
        testOut.textContent = `取得できました: ${jj.label} (${Number(jj.lat).toFixed(4)}, ${Number(jj.lon).toFixed(4)}) — ${jj.summary}`;
        if (latInp.value === "") latInp.value = jj.lat;
        if (lonInp.value === "") lonInp.value = jj.lon;
      } catch (e) { testOut.textContent = "取得できませんでした: " + e.message; }
    });
    const btn = mkBtn("保存", "btn btn-green");
    btn.addEventListener("click", async () => {
      $("devwxstatus").textContent = "保存中... (住所の変換には数秒かかることがあります)";
      try {
        const ent = { address: inp.value.trim() };
        if (latInp.value !== "" && lonInp.value !== "") {
          ent.lat = parseFloat(latInp.value); ent.lon = parseFloat(lonInp.value);
        }
        const r = await api("/api/device-weather", { values: { [d.key]: ent } });
        const jj = await r.json();
        if (!r.ok) throw new Error(jj.error || r.status);
        renderDevWeather(jj);
        $("devwxstatus").textContent = "保存しました。次のサイクルから反映されます (再起動は不要です)";
      } catch (e) { $("devwxstatus").textContent = "保存に失敗しました: " + e.message; }
    });
    const btnRow = document.createElement("div");
    btnRow.style.marginTop = "4px";
    btnRow.appendChild(geoBtn); btnRow.appendChild(testBtn); btnRow.appendChild(btn);
    row.appendChild(inp); row.appendChild(llrow); row.appendChild(btnRow);
    row.appendChild(candBox); row.appendChild(testOut);
    wrap.appendChild(row);
  }
}
let _wxGeoWired = false;
function wireWeatherGeo() {
  if (_wxGeoWired) return;
  const gb = $("weather_geo_btn"), tb = $("weather_test_btn");
  if (!gb || !tb) return;
  _wxGeoWired = true;
  const out = $("weather_test_result");
  gb.addEventListener("click", async () => {
    const addr = $("weather_addr").value.trim();
    if (!addr) { out.textContent = "住所を入力してください"; return; }
    out.textContent = "検索中...";
    try {
      const r = await api("/api/weather/geocode", { address: addr });
      const jj = await r.json();
      if (!r.ok) throw new Error(jj.error || r.status);
      const cands = jj.candidates || [];
      const box = $("weather_cands"), list = $("weather_cands_list");
      list.innerHTML = "";
      if (!cands.length) {
        box.style.display = "none";
        out.textContent = "候補が見つかりませんでした。住所を変えるか、緯度経度を直接入力してください";
        return;
      }
      for (const c of cands) {
        const cb = document.createElement("button");
        cb.className = "btn"; cb.type = "button"; cb.style.display = "block"; cb.style.marginBottom = "4px";
        cb.textContent = `${c.label} (${Number(c.lat).toFixed(4)}, ${Number(c.lon).toFixed(4)})`;
        cb.addEventListener("click", () => {
          $("weather_addr").value = c.label;
          $("weather_lat").value = c.lat; $("weather_lon").value = c.lon;
          box.style.display = "none";
          out.textContent = "候補を緯度・経度に反映しました。「取得を確認」で確かめてから、このカードの設定を保存してください";
        });
        list.appendChild(cb);
      }
      box.style.display = "";
      out.textContent = "候補から選んでください";
    } catch (e) { out.textContent = "検索に失敗しました: " + e.message; }
  });
  tb.addEventListener("click", async () => {
    out.textContent = "予報を取得中...";
    try {
      const body = { address: $("weather_addr").value.trim() };
      const la = $("weather_lat").value, lo = $("weather_lon").value;
      if (la !== "" && lo !== "") { body.lat = parseFloat(la); body.lon = parseFloat(lo); }
      const r = await api("/api/weather/test", body);
      const jj = await r.json();
      if (!r.ok) throw new Error(jj.error || r.status);
      out.textContent = `取得できました: ${jj.label} (${Number(jj.lat).toFixed(4)}, ${Number(jj.lon).toFixed(4)}) — ${jj.summary}`;
      if (la === "") $("weather_lat").value = jj.lat;
      if (lo === "") $("weather_lon").value = jj.lon;
    } catch (e) { out.textContent = "取得できませんでした: " + e.message; }
  });
}
async function loadDevSettings() {
  try {
    const r = await api("/api/device-settings"); const j = await r.json();
    if (!r.ok) throw new Error(j.error || r.status);
    renderDevSettings(j);
  } catch (e) { $("devsettings").innerHTML = "<p class='note'>読み込めませんでした: " + e.message + "</p>"; }
}
const DEVSET_FIELDS = [
  ["orientation", "設置の向き", [["landscape", "横"], ["portrait", "縦"]]],
  ["rotate", "縦の回転方向", [["-90", "-90°"], ["90", "90°"]]],
  ["aspect", "写真の向き", [["all", "すべて"], ["portrait", "縦のみ"], ["landscape", "横のみ"]]],
  ["fit", "はめ込み", [["blur", "ぼかし背景"], ["fit", "白背景フィット"], ["crop", "切り抜き"]]],
  ["weather_pos", "帯の位置", [["top", "上端"], ["bottom", "下端"]]],
  ["weather_bg", "帯の背景", [["white", "白"], ["black", "黒"]]],
  ["weather_style", "帯のスタイル", [["arrow", "今日明日"], ["ampm", "午前・午後"], ["hourly", "1時間ごと"], ["weekly", "1週間"]]],
  ["band_layout", "帯のレイアウト", [["standard", "標準"], ["large_top", "大きく中央配置 (降水確率なし)"]]],
];
function renderDevSettings(j) {
  const wrap = $("devsettings");
  wrap.innerHTML = "";
  const settings = j.settings || {};
  if (!(j.devices || []).length) {
    wrap.innerHTML = "<p class='note'>既知のデバイスがありません (Push送信先の登録やハートビート受信後に表示されます)</p>";
    return;
  }
  const escHtml = s => String(s).replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  for (const d of j.devices) {
    const cur = settings[d.key] || {};
    const row = document.createElement("div");
    row.style.marginBottom = "14px";
    const kind = d.kind === "push" ? "Push送信先" : (d.kind === "heartbeat" ? "ハートビート" : (d.kind === "pull" ? "プル型 (フィードで確認)" : "保存済み"));
    const src = cur._src ? `<div class="note">出所: ${cur._src === "device" ? "端末側で変更" : "サーバーで変更"} (rev ${cur._rev || 0})</div>` : "";
    row.innerHTML = `<div><b>${escHtml(d.label)}</b> <span class="note">${kind}</span></div>` + src;
    const ctrls = {};
    const mk = (labelText, el) => {
      const r = document.createElement("div");
      r.className = "row";
      const lb = document.createElement("label");
      lb.textContent = labelText;
      r.appendChild(lb); r.appendChild(el);
      row.appendChild(r);
    };
    for (const [key, label, opts] of DEVSET_FIELDS) {
      const sel = document.createElement("select");
      sel.innerHTML = `<option value="">全体に従う</option>` + opts.map(([v, t]) => `<option value="${v}">${t}</option>`).join("");
      sel.value = cur[key] !== undefined ? String(cur[key]) : "";
      ctrls[key] = sel;
      mk(label, sel);
    }
    const ds = document.createElement("select");
    ds.innerHTML = `<option value="">全体に従う</option><option value="1">表示する</option><option value="0">表示しない</option>`;
    ds.value = cur.date_stamp !== undefined ? (cur.date_stamp ? "1" : "0") : "";
    ctrls.date_stamp = ds;
    mk("撮影日スタンプ", ds);
    const wp = document.createElement("select");
    wp.innerHTML = `<option value="">端末の既定に従う</option><option value="1">公開する</option><option value="0">公開しない (宅内のみ)</option>`;
    wp.value = cur.wan_public !== undefined ? (cur.wan_public ? "1" : "0") : "";
    ctrls.wan_public = wp;
    mk("宅外公開", wp);
    for (const [key, label, ph] of [["band_height", "帯のサイズ (%)", "50〜200"], ["date_size", "撮影日のサイズ (px)", "10〜120"], ["date_outline", "撮影日・場所の縁取り (px)", "0〜12"], ["brightness", "明るさ", "-100〜100"]]) {
      const inp = document.createElement("input");
      inp.type = "number"; inp.placeholder = "全体に従う (" + ph + ")";
      inp.style.flex = "1";
      if (cur[key] !== undefined) inp.value = cur[key];
      ctrls[key] = inp;
      mk(label, inp);
    }
    const alb = document.createElement("input");
    alb.type = "text"; alb.placeholder = "アルバムURL (空欄で全体に従う)"; alb.style.flex = "1";
    alb.value = cur.album || "";
    ctrls.album = alb;
    mk("アルバムURL", alb);
    const btn = document.createElement("button");
    btn.className = "btn btn-green"; btn.textContent = "保存";
    btn.addEventListener("click", async () => {
      const ent = {};
      for (const [key] of DEVSET_FIELDS) {
        const v = ctrls[key].value;
        if (v !== "") ent[key] = key === "rotate" ? parseInt(v, 10) : v;
      }
      if (ds.value !== "") ent.date_stamp = ds.value === "1";
      if (wp.value !== "") ent.wan_public = wp.value === "1";
      for (const key of ["band_height", "date_size", "date_outline", "brightness"]) {
        const v = ctrls[key].value.trim();
        if (v !== "") ent[key] = parseInt(v, 10);
      }
      if (alb.value.trim()) ent.album = alb.value.trim();
      $("devsetstatus").textContent = "保存中...";
      try {
        const r = await api("/api/device-settings", { values: { [d.key]: ent } });
        const jj = await r.json();
        if (!r.ok) throw new Error(jj.error || r.status);
        renderDevSettings(jj);
        $("devsetstatus").textContent = "保存しました。次のサイクルから反映されます (再起動は不要です)";
      } catch (e) { $("devsetstatus").textContent = "保存に失敗しました: " + e.message; }
    });
    row.appendChild(btn);
    wrap.appendChild(row);
  }
}
async function loadBandDevices() {
  try {
    const r = await api("/api/device-band"); const j = await r.json();
    if (!r.ok) throw new Error(j.error || r.status);
    renderBandDevices(j);
  } catch (e) { $("devband").innerHTML = "<p class='note'>読み込めませんでした: " + e.message + "</p>"; }
}
function renderBandDevices(j) {
  const wrap = $("devband");
  wrap.innerHTML = "";
  const settings = j.settings || {};
  if (!(j.devices || []).length) {
    wrap.innerHTML = "<p class='note'>既知のデバイスがありません (Push送信先の登録やハートビート受信後に表示されます)</p>";
    return;
  }
  const escHtml = s => String(s).replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  for (const d of j.devices) {
    const row = document.createElement("div");
    row.style.marginBottom = "10px";
    const kind = d.kind === "push" ? "Push送信先" : (d.kind === "heartbeat" ? "ハートビート" : (d.kind === "pull" ? "プル型 (フィードで確認)" : "保存済み"));
    const on = !(settings[d.key] && settings[d.key].band === false);
    row.innerHTML = `<div><b>${escHtml(d.label)}</b> <span class="note">${kind}</span></div>`;
    const lab = document.createElement("label");
    lab.style.width = "auto";
    const cb = document.createElement("input");
    cb.type = "checkbox"; cb.checked = on;
    lab.appendChild(cb);
    lab.appendChild(document.createTextNode(" 帯を表示する"));
    cb.addEventListener("change", async () => {
      $("devbandstatus").textContent = "保存中...";
      try {
        const r = await api("/api/device-band", { values: { [d.key]: { band: cb.checked } } });
        const jj = await r.json();
        if (!r.ok) throw new Error(jj.error || r.status);
        renderBandDevices(jj);
        $("devbandstatus").textContent = cb.checked
          ? "保存しました。次のサイクルから帯ファイルが送られます (再起動は不要です)"
          : "保存しました。Push 端末では次の配信タイミングで帯が消え、プル型では最大で予報の有効期限 (既定6時間) で消えます";
      } catch (e) { $("devbandstatus").textContent = "保存に失敗しました: " + e.message; }
    });
    row.appendChild(lab);
    if (d.entry) {
      const pb = document.createElement("button");
      pb.className = "btn"; pb.textContent = "帯を今すぐ送る";
      pb.style.marginLeft = "10px";
      pb.addEventListener("click", async () => {
        $("devbandstatus").textContent = "帯を送信中...";
        try {
          const r = await api("/api/band-push", { device: d.entry });
          const jj = await r.json();
          if (!r.ok) throw new Error(jj.error || r.status);
          $("devbandstatus").textContent = jj.detail || (jj.ok ? "送信しました" : "送信しませんでした");
        } catch (e) { $("devbandstatus").textContent = "帯の送信に失敗しました: " + e.message; }
      });
      row.appendChild(pb);
    }
    wrap.appendChild(row);
  }
}
let msgEditId = null;
const escHtmlMsg = s => String(s).replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const fmtDt = ts => { const d = new Date(ts * 1000); const p = n => String(n).padStart(2, "0"); return `${d.getFullYear()}/${p(d.getMonth() + 1)}/${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`; };
const toLocalInput = ts => { const d = new Date(ts * 1000); const p = n => String(n).padStart(2, "0"); return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`; };
async function loadMessages() {
  try {
    const r = await api("/api/messages"); const j = await r.json();
    if (!r.ok) throw new Error(j.error || r.status);
    renderMessages(j);
  } catch (e) { $("msglist").innerHTML = "<p class='note'>読み込めませんでした: " + e.message + "</p>"; }
}
function renderMessages(j) {
  const wrap = $("msglist");
  wrap.innerHTML = "";
  const msgs = j.messages || [];
  const devLabel = {};
  for (const d of (j.devices || [])) devLabel[d.key] = d.label;
  if (!msgs.length) {
    wrap.innerHTML = "<p class='note'>登録されているメッセージはありません</p>";
  }
  for (const m of msgs) {
    const row = document.createElement("div");
    row.style.marginBottom = "10px";
    let badge = "期間前";
    if (!m.enabled) badge = "無効";
    else if (j.now >= m.end) badge = "終了";
    else if (j.now >= m.start) badge = "表示中";
    const targets = (m.devices && m.devices.length)
      ? m.devices.map(k => devLabel[k] || k).join(", ") : "全端末";
    row.innerHTML = `<div><b>${escHtmlMsg(m.text)}</b> <span class="note">[${badge}]</span></div>` +
      `<div class="note">${fmtDt(m.start)} 〜 ${fmtDt(m.end)} / 対象: ${escHtmlMsg(targets)} / 天気も表示: ${m.merge_weather ? "あり" : "なし"}</div>`;
    const tog = document.createElement("input");
    tog.type = "checkbox"; tog.checked = !!m.enabled;
    tog.title = "有効/無効";
    tog.addEventListener("change", async () => {
      try {
        const r = await api("/api/messages", { action: "toggle", id: m.id, enabled: tog.checked });
        const jj = await r.json();
        if (!r.ok) throw new Error(jj.error || r.status);
        renderMessages(jj);
        $("msgstatus").textContent = "切り替えました。次のサイクルから反映されます";
        refresh();
      } catch (e) { $("msgstatus").textContent = "切り替えに失敗しました: " + e.message; }
    });
    const lbl = document.createElement("label");
    lbl.style.width = "auto"; lbl.appendChild(tog);
    lbl.appendChild(document.createTextNode(" 有効 "));
    const eb = document.createElement("button");
    eb.className = "btn"; eb.textContent = "編集";
    eb.addEventListener("click", () => startMsgEdit(m, j.devices || []));
    const db = document.createElement("button");
    db.className = "btn btn-red"; db.textContent = "削除";
    db.addEventListener("click", async () => {
      if (!confirm("このメッセージを削除しますか?")) return;
      try {
        const r = await api("/api/messages", { action: "delete", id: m.id });
        const jj = await r.json();
        if (!r.ok) throw new Error(jj.error || r.status);
        if (msgEditId === m.id) resetMsgForm(j.devices || []);
        renderMessages(jj);
        $("msgstatus").textContent = "削除しました";
        refresh();
      } catch (e) { $("msgstatus").textContent = "削除に失敗しました: " + e.message; }
    });
    row.appendChild(lbl); row.appendChild(eb); row.appendChild(db);
    wrap.appendChild(row);
  }
  renderMsgDevices(j.devices || []);
}
function renderMsgDevices(devices) {
  const wrap = $("msg_devices");
  wrap.innerHTML = "";
  for (const d of devices) {
    const lbl = document.createElement("label");
    lbl.style.width = "auto";
    const cb = document.createElement("input");
    cb.type = "checkbox"; cb.className = "msg_dev_cb"; cb.value = d.key;
    lbl.appendChild(cb);
    lbl.appendChild(document.createTextNode(" " + d.label + " "));
    wrap.appendChild(lbl);
  }
}
function resetMsgForm(devices) {
  msgEditId = null;
  $("msgformtitle").textContent = "メッセージを追加";
  $("msg_cancel").style.display = "none";
  $("msg_text").value = "";
  const now = Math.floor(Date.now() / 1000);
  $("msg_start").value = toLocalInput(now);
  $("msg_end").value = toLocalInput(now + 3 * 3600);
  $("msg_all").checked = true;
  $("msg_merge").checked = false;
  $("msg_enabled").checked = true;
  document.querySelectorAll(".msg_dev_cb").forEach(cb => cb.checked = false);
  scheduleMsgStrip();
}
function startMsgEdit(m, devices) {
  msgEditId = m.id;
  $("msgformtitle").textContent = "メッセージを編集";
  $("msg_cancel").style.display = "";
  $("msg_text").value = m.text;
  $("msg_start").value = toLocalInput(m.start);
  $("msg_end").value = toLocalInput(m.end);
  $("msg_all").checked = !(m.devices && m.devices.length);
  $("msg_merge").checked = !!m.merge_weather;
  $("msg_enabled").checked = !!m.enabled;
  document.querySelectorAll(".msg_dev_cb").forEach(cb => cb.checked = (m.devices || []).includes(cb.value));
  scheduleMsgStrip();
}
$("msg_save").addEventListener("click", async () => {
  const start = $("msg_start").value ? Math.floor(new Date($("msg_start").value).getTime() / 1000) : null;
  const end = $("msg_end").value ? Math.floor(new Date($("msg_end").value).getTime() / 1000) : null;
  const devices = $("msg_all").checked ? [] :
    Array.from(document.querySelectorAll(".msg_dev_cb")).filter(cb => cb.checked).map(cb => cb.value);
  const message = { text: $("msg_text").value.trim(), start, end, devices,
    enabled: $("msg_enabled").checked, merge_weather: $("msg_merge").checked };
  if (msgEditId) message.id = msgEditId;
  $("msgstatus").textContent = "保存中...";
  try {
    const r = await api("/api/messages", { action: "upsert", message });
    const j = await r.json();
    if (!r.ok) throw new Error(j.error || r.status);
    resetMsgForm(j.devices || []);
    renderMessages(j);
    $("msgstatus").textContent = "保存しました。次のサイクルから反映されます (再起動は不要です)";
    refresh();
  } catch (e) { $("msgstatus").textContent = "保存に失敗しました: " + e.message; }
});
$("msg_cancel").addEventListener("click", () => { resetMsgForm([]); $("msgstatus").textContent = ""; });
$("msg_text").addEventListener("input", scheduleMsgStrip);
$("msg_merge").addEventListener("change", scheduleMsgStrip);
if (PEER_SYNC) {
  document.querySelectorAll(".peerrow").forEach(r => r.style.display = "");
  // v1.51: 種別ごとに7個あった連携ボタンを1個に集約。全設定を一括で送る
  const pbtn = $("peerbtn_all"), pst = $("peerstat_all");
  if (pbtn) pbtn.addEventListener("click", async () => {
    pbtn.disabled = true;
    if (pst) pst.textContent = "連携先へ同期中...";
    try {
      const r = await api("/api/relay/config", { kind: "all" });
      const j = await r.json();
      if (!r.ok) throw new Error(j.error || r.status);
      if (pst) {
        if (j.ok) pst.textContent = "連携先に全設定を適用しました";
        else {
          const bad = (j.results || []).filter(x => !x.ok)
            .map(x => x.label || x.kind).join("、");
          pst.textContent = "一部の設定が適用できませんでした: " + bad;
        }
      }
    } catch (e) {
      if (pst) pst.textContent = "エラー: " + e.message;
    }
    pbtn.disabled = false;
  });
}
// ---------- デバイス登録 (v1.25) ----------
let regEditName = null;
const escReg = s => String(s).replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
function regKindSync() {
  const push = $("reg_kind").value === "push";
  $("reg_url_row").style.display = push ? "" : "none";
  // v1.32 (②): デバイスID欄は Pull では必須、Push では任意 (同じ
  // 物理端末のプル側と同一端末として結線するために使う)
  $("reg_id_row").style.display = "";
  $("reg_id_note").textContent = push
    ? "任意: 同じ端末がプル型としても現れる場合、その device_id を入れると1台にまとまります"
    : "端末のハートビートに含まれる device_id です";
}
$("reg_kind").addEventListener("change", regKindSync);
async function loadRegDevices() {
  try {
    const r = await api("/api/devices-reg"); const j = await r.json();
    if (!r.ok) throw new Error(j.error || r.status);
    renderRegDevices(j);
  } catch (e) { $("reglist").innerHTML = "<p class='note'>読み込めませんでした: " + escReg(e.message) + "</p>"; }
}
function renderRegDevices(j) {
  const wrap = $("reglist"); wrap.innerHTML = "";
  const devs = j.devices || [];
  if (!devs.length) wrap.innerHTML = "<p class='note'>登録済みのデバイスはありません</p>";
  for (const d of devs) {
    const row = document.createElement("div");
    row.style.marginBottom = "8px";
    const kind = d.kind === "push" ? "Push" : "Pull";
    const target = d.kind === "push"
      ? (d.url + (d.device_id ? " / デバイスID: " + d.device_id : ""))
      : ("デバイスID: " + d.device_id);
    row.innerHTML = `<b>${escReg(d.name)}</b> <span class="note">${kind} / ${escReg(d.panel)} / ${escReg(target)}</span> `;
    const eb = document.createElement("button");
    eb.className = "btn btn-gray"; eb.textContent = "編集";
    eb.addEventListener("click", () => startRegEdit(d));
    const db = document.createElement("button");
    db.className = "btn btn-red"; db.textContent = "削除";
    db.addEventListener("click", async () => {
      if (!confirm("「" + d.name + "」の登録とデバイス別設定 (帯表示・天気の地域・デバイス別アルバム・メッセージの対象) を削除しますか。\\n写真の配信記録とハートビート受信記録は削除されません。")) return;
      try {
        const r = await api("/api/devices-reg", { action: "delete", name: d.name });
        const jj = await r.json();
        if (!r.ok) throw new Error(jj.error || r.status);
        renderRegDevices(jj);
        const c = jj.cleanup || {};
        const parts = [];
        if (c.band) parts.push("帯表示 " + c.band + "件");
        if (c.weather) parts.push("天気の地域 " + c.weather + "件");
        if (c.albums) parts.push("デバイス別アルバム " + c.albums + "件");
        if (c.messages) parts.push("メッセージの対象 " + c.messages + "件");
        $("regstatus").textContent = "削除しました (登録とデバイス別設定を取り除きました"
          + (parts.length ? ": " + parts.join("、") : "")
          + "。写真の配信記録とハートビート受信記録は残っています)";
        loadDevAlbums(); loadDevWeather(); loadBandDevices(); loadMessages();
      } catch (e) { $("regstatus").textContent = "削除に失敗しました: " + e.message; }
    });
    row.appendChild(eb); row.appendChild(db);
    wrap.appendChild(row);
  }
  for (const l of (j.legacy || [])) {
    const row = document.createElement("div");
    row.style.marginBottom = "8px";
    row.innerHTML = `<b>${escReg(l.label)}</b> <span class="note">Push / ${escReg(l.panel)} / ${escReg(l.url)} (アドオン設定 / .env 由来のため、ここでは編集できません)</span>`;
    wrap.appendChild(row);
  }
}
function startRegEdit(d) {
  regEditName = d.name;
  $("regformtitle").textContent = "デバイスを編集: " + d.name;
  $("reg_name").value = d.name;
  $("reg_kind").value = d.kind;
  $("reg_panel").value = d.panel;
  $("reg_url").value = d.url || "";
  $("reg_device_id").value = d.device_id || "";
  $("reg_save").textContent = "保存";
  $("reg_cancel").style.display = "";
  regKindSync();
}
function resetRegForm() {
  regEditName = null;
  $("regformtitle").textContent = "デバイスを追加";
  $("reg_name").value = ""; $("reg_url").value = ""; $("reg_device_id").value = "";
  $("reg_kind").value = "push"; $("reg_panel").value = "gdep073e01";
  $("reg_save").textContent = "登録";
  $("reg_cancel").style.display = "none";
  regKindSync();
}
$("reg_cancel").addEventListener("click", () => { resetRegForm(); $("regstatus").textContent = ""; });
$("reg_save").addEventListener("click", async () => {
  const kind = $("reg_kind").value;
  const device = { name: $("reg_name").value.trim(), kind, panel: $("reg_panel").value };
  if (kind === "push") {
    device.url = $("reg_url").value.trim();
    const did = $("reg_device_id").value.trim();
    if (did) device.device_id = did;
  }
  else device.device_id = $("reg_device_id").value.trim();
  $("regstatus").textContent = "保存中...";
  try {
    const body = { action: "upsert", device };
    if (regEditName) body.orig_name = regEditName;
    const r = await api("/api/devices-reg", body);
    const j = await r.json();
    if (!r.ok) throw new Error(j.error || r.status);
    renderRegDevices(j);
    resetRegForm();
    loadPvDevices();
    $("regstatus").textContent = "保存しました。次のサイクルから反映されます (再起動は不要です)";
  } catch (e) { $("regstatus").textContent = "保存に失敗しました: " + e.message; }
});
async function loadLinks() {
  try {
    const r = await api("/api/links"); const j = await r.json();
    if (!r.ok) throw new Error(j.error || r.status);
    const wrap = $("linklist"); wrap.innerHTML = "";
    if (!(j.links || []).length) {
      wrap.innerHTML = "<p class='note'>リンク先がありません</p>";
      return;
    }
    for (const l of j.links) {
      const p = document.createElement("p");
      const a = document.createElement("a");
      a.href = l.url; a.target = "_blank"; a.rel = "noopener";
      a.textContent = l.label;
      p.appendChild(a);
      wrap.appendChild(p);
    }
  } catch (e) { $("linklist").innerHTML = "<p class='note'>読み込めませんでした: " + escReg(e.message) + "</p>"; }
}
regKindSync();
(async () => {
  if (BASE.panel) $("panel").value = BASE.panel;
  if (BASE.orientation) $("orientation").value = BASE.orientation;
  try { const r = await api("/api/settings"); const j = await r.json(); applyParams(j.settings); } catch (e) {}
  applyAutoVisibility();
  loadPresets();
  loadOps();
  loadDevAlbums();
  loadDevWeather();
  loadBandDevices();
  loadDevSettings();
  loadMessages();
  resetMsgForm([]);
  loadPvDevices();
  loadRegDevices();
  loadLinks();
  refresh();
})();
</script></body></html>"""


FW_PAGE = """<!DOCTYPE html><html lang="ja"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>EPD ファームウェア登録</title><style>
body { font-family: sans-serif; padding: 20px; background: #f4f4f9; margin: 0; }
.card { background: white; padding: 15px; border-radius: 8px; box-shadow: 0 2px 5px rgba(0,0,0,0.1); margin-bottom: 20px; }
h2 { margin-top: 0; }
details.card > summary { cursor: pointer; font-size: 19px; font-weight: bold; margin-bottom: 10px; }
details.card:not([open]) > summary { margin-bottom: 0; }
details.card > summary { list-style: none; }
details.card > summary::-webkit-details-marker { display: none; }
details.card > summary::before { content: "▸ "; }
details.card[open] > summary::before { content: "▾ "; }
.btn { display: inline-block; padding: 8px 12px; text-decoration: none; border-radius: 4px; color: white; font-size: 14px; cursor: pointer; border: none; background: #2196F3; }
.btn-green { background: #4CAF50; } .btn-red { background: #f44336; } .btn-gray { background: #888; }
table { border-collapse: collapse; width: 100%; font-size: 14px; }
th, td { border-bottom: 1px solid #ddd; padding: 6px; text-align: left; }
.note { color: #555; font-size: 13px; }
.badge { padding: 2px 8px; border-radius: 8px; color: white; font-size: 12px; }
.b-upd { background: #ff9800; } .b-ok { background: #4CAF50; } .b-ng { background: #f44336; } .b-unk { background: #888; }
/* v1.12: 狭幅でもページ全体がはみ出さないための共通対策 */
.tblwrap { overflow-x: auto; -webkit-overflow-scrolling: touch; max-width: 100%; }
.tblwrap > table { min-width: 540px; }
td, th { overflow-wrap: anywhere; }
.note, a, .lb { overflow-wrap: anywhere; }
img, canvas { max-width: 100%; }
@media (max-width: 640px) {
  body { padding: 10px; }
  .card { padding: 10px; }
  .row { flex-wrap: wrap; }
  .row > label:first-child { flex: 0 0 auto; }
  .row .note { flex: 1 1 100%; }
  select, input[type=text], input[type=number], input[type=file] { max-width: 100%; box-sizing: border-box; }
}
#status { font-size: 13px; min-height: 1.2em; }
select, input[type=text] { padding: 6px; border: 1px solid #ccc; border-radius: 4px; font-size: 14px; }
</style></head><body>
<div class="card">
<h2>ファームウェア登録・今すぐ送信</h2>
<p class="note">__NAV__</p>
<p class="note">ボードごとに .bin を登録しておくと、本体が定期チェックで自動更新します (本体の遠隔運用設定で「ファーム自動更新」を有効に)。
到達できる本体には「今すぐ送信」で即時に更新確認させることもできます。</p>
<p class="note">peer_url (連携先) が設定されている場合、登録したファームウェアは
連携先の登録簿にも自動で送られます (結果は登録時のメッセージに表示されます)。
自動送信に失敗した場合や、以前に登録した分は「連携先へ送信」ボタンで送り直せます。</p>
<h3>登録済みファームウェア</h3>
<div class="tblwrap"><table><thead><tr><th>ボード</th><th>バージョン</th><th>サイズ</th><th>登録日時</th><th></th></tr></thead>
<tbody id="fwbody"></tbody></table></div>
<p class="note" id="peerfw"></p>
<p>
<select id="board"><option value="esp32s3">ESP32-S3</option><option value="esp32c6">ESP32-C6</option></select>
<input type="text" id="version" placeholder="バージョン (例 2.7)" size="10">
<label class="btn btn-gray" style="cursor:pointer">.bin を選んで登録<input type="file" id="fwfile" accept=".bin" style="display:none"></label>
</p>
<p class="note">v1.36 から登録には署名付きマニフェストが必要です。下の欄に
sign_firmware.py の出力 JSON を貼り付けてから .bin を選んでください
(マニフェストのボード・バージョン・サイズが選択内容と一致しない場合は
登録しません)。</p>
<p><textarea id="fwmanifest" rows="4" style="width:100%;box-sizing:border-box"
placeholder="署名付きマニフェスト JSON を貼り付け"></textarea></p>
<p id="status"></p>
</div>
<div class="card">
<h3>本体の状態</h3>
<div class="tblwrap"><table><thead><tr><th>本体</th><th>状態</th><th>現在のFW</th><th>ボード</th><th>登録版</th><th>自動更新の最終結果</th><th></th></tr></thead>
<tbody id="devbody"></tbody></table></div>
<p><button class="btn" id="reload">状態を再読み込み</button>
<button class="btn btn-green" id="sendall">全台に今すぐ送信</button></p>
<p class="note">到達できない本体 (遠隔のpull専用など) は、自動更新の定期チェックで更新されます。</p>
</div>
<script>
const $ = id => document.getElementById(id);
const BASE_PATH = "__INGRESS__";
function token() { return localStorage.getItem("epd_token") || ""; }
async function api(path, body) {
  const opt = { method: body ? "POST" : "GET", headers: { "Content-Type": "application/json", "X-API-Token": token() } };
  if (body) opt.body = JSON.stringify(body);
  let r = await fetch(BASE_PATH + path, opt);
  if (r.status === 403 || r.status === 401) {
    const t = prompt("APIトークンを入力してください (アドオン設定の api_token)");
    if (t) { localStorage.setItem("epd_token", t); return api(path, body); }
  }
  return r;
}
async function apiJson(path, body) {
  const r = await api(path, body);
  const t = await r.text();
  let j = null;
  try { j = t ? JSON.parse(t) : null; } catch (e) {}
  if (!j) throw new Error("サーバーから正しい応答が返りませんでした (HTTP " + r.status + (t ? "、応答がJSONではありません" : "、応答が空") + ")");
  if (!r.ok || j.error) throw new Error(j.error || ("HTTP " + r.status));
  return j;
}
let devices = [];
let fwReg = {};  // v1.28: ボード -> 登録済みバージョン (入力欄の初期値用)
function nextVer(v) {
  const m = String(v == null ? "" : v).match(/^(\\d+)\\.(\\d+)$/);
  if (!m) return null;
  return m[1] + "." + (parseInt(m[2], 10) + 1);
}
function applyVerDefault() {
  const nv = nextVer(fwReg[$("board").value]);
  if (nv) $("version").value = nv;
}
const escFw = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
async function loadFw() {
  const j = await apiJson("/api/fw/list");
  fwReg = {};
  Object.entries(j.boards).forEach(([b, m]) => { if (m) fwReg[b] = m.version; });
  applyVerDefault();
  $("fwbody").innerHTML = Object.entries(j.boards).map(([b, m]) => m
    ? `<tr><td>${b}</td><td>${m.version}</td><td>${(m.size / 1024).toFixed(0)} KB</td><td>${m.uploaded}</td>
       <td><button class="btn peerfwbtn" onclick="sendPeerFw('${b}')">連携先へ送信</button>
       <button class="btn btn-red" onclick="delFw('${b}')">削除</button></td></tr>`
    : `<tr><td>${b}</td><td colspan="4" class="note">未登録</td></tr>`).join("");
}
async function loadPeerFw() {
  const el = $("peerfw");
  try {
    const j = await apiJson("/api/relay/firmware");
    if (!j.peer_configured) {
      el.textContent = "連携先 (peer_url) が未設定のため、自動送信は無効です。";
      document.querySelectorAll(".peerfwbtn").forEach(b => b.style.display = "none");
      return;
    }
    if (j.error) { el.textContent = "連携先の登録状況: " + j.error; return; }
    if (!j.peer_supported) {
      el.textContent = "連携先の登録状況: 未対応 (旧版) です。連携先サーバーを更新すると、登録状況の確認と自動送信が使えます。";
      return;
    }
    const parts = Object.keys(j.local || {}).map(b => {
      const lm = (j.local || {})[b], pm = (j.peer || {})[b];
      const lv = lm ? ("v" + lm.version) : "未登録";
      const pv = pm ? ("v" + pm.version) : "未登録";
      const same = lm && pm && lm.md5 === pm.md5;
      return b + ": このサーバー " + lv + " / 連携先 " + pv + (same ? " (一致)" : "");
    });
    el.textContent = "連携先の登録状況" + (j.peer_version ? " (連携先 v" + j.peer_version + ")" : "") + ": " + parts.join("、");
  } catch (e) {
    el.textContent = "連携先の登録状況を取得できませんでした: " + e.message;
  }
}
async function sendPeerFw(b) {
  $("status").textContent = "連携先へ送信中... (" + b + ")";
  try {
    const j = await apiJson("/api/fw/relay", { board: b });
    $("status").textContent = j.ok ? j.detail : ("連携先への送信に失敗しました: " + (j.detail || ""));
  } catch (e) {
    $("status").textContent = "連携先への送信に失敗しました: " + e.message;
  }
  loadPeerFw();
}
async function delFw(b) {
  if (!confirm(b + " の登録を削除しますか")) return;
  await apiJson("/api/fw/delete", { board: b }); loadFw().then(loadPeerFw); loadDevices();
}
async function loadDevices() {
  $("devbody").innerHTML = "<tr><td colspan='7' class='note'>読み込み中...</td></tr>";
  const j = await apiJson("/api/fw/devices");
  devices = j.devices;
  $("devbody").innerHTML = devices.map((d, i) => {
    let badge, label;
    if (!d.ok) { badge = "b-ng"; label = "到達不可"; }
    else if (d.update_available) { badge = "b-upd"; label = "更新あり"; }
    else if (d.registered) { badge = "b-ok"; label = "最新"; }
    else { badge = "b-unk"; label = "登録なし"; }
    const btn = d.ok && d.registered ? `<button class="btn btn-green" onclick="send(${i})">今すぐ送信</button>` : "";
    const nm = d.label && d.label !== d.url ? `${escFw(d.label)}<br><span class="note">${escFw(d.url)}</span>` : escFw(d.url);
    const otacell = d.ota_active ? `<span class="badge b-upd">更新中 ${d.ota_progress != null ? d.ota_progress : "?"}%</span>` : (d.ota_last || d.error || "-");
    return `<tr><td>${nm}</td><td><span class="badge ${badge}">${label}</span></td>
      <td>${d.fw || "-"}</td><td>${d.board || "-"}</td><td>${d.registered || "-"}</td>
      <td class="note">${otacell}</td><td>${btn}</td></tr>`;
  }).join("") || "<tr><td colspan='7' class='note'>本体が設定されていません</td></tr>";
}
async function send(i) {
  $("status").textContent = "送信中...";
  const j = await apiJson("/api/fw/send", { url: devices[i].url });
  $("status").textContent = devices[i].url + ": " + j.detail;
  setTimeout(loadDevices, 3000);
}
$("sendall").addEventListener("click", async () => {
  for (let i = 0; i < devices.length; i++) {
    if (devices[i].ok && devices[i].registered) await send(i);
  }
});
$("reload").addEventListener("click", () => { loadFw().then(loadPeerFw); loadDevices(); });
let fwPending = null;
const FW_CHUNK = 192 * 1024;  // 1リクエストを小さく保つ (Ingress対策)
function bytesToB64(bytes) {
  let s = "";
  for (let k = 0; k < bytes.length; k += 0x8000)
    s += String.fromCharCode.apply(null, bytes.subarray(k, k + 0x8000));
  return btoa(s);
}
async function uploadFw() {
  const f = fwPending; if (!f) return;
  const ver = $("version").value.trim();
  if (!ver) { $("status").textContent = "ファイル「" + f.name + "」を選択中です。バージョンを入力すると登録します"; return; }
  fwPending = null;
  const board = $("board").value;
  try {
    const bytes = new Uint8Array(await f.arrayBuffer());
    // v1.36 (S2): 署名付きマニフェストから sig を取り、内容の
    // 整合 (ボード・バージョン・サイズ) を先に確認する
    let sig = "";
    const mtxt = $("fwmanifest").value.trim();
    if (mtxt) {
      let man = null;
      try { man = JSON.parse(mtxt); } catch (e) {}
      if (!man || !man.sig) throw new Error("署名付きマニフェスト JSON が読み取れません");
      if (man.board && man.board !== board) throw new Error("マニフェストのボード (" + man.board + ") が選択中のボードと違います");
      if (man.version && String(man.version) !== ver) throw new Error("マニフェストのバージョン (" + man.version + ") が入力したバージョンと違います");
      if (man.size && man.size !== bytes.length) throw new Error("マニフェストのサイズ (" + man.size + ") が .bin のサイズと違います");
      sig = man.sig;
    }
    if (!sig) throw new Error("署名付きマニフェストが必要です (貼り付け欄を確認してください)");
    const total = Math.max(1, Math.ceil(bytes.length / FW_CHUNK));
    const uid = Date.now().toString(36) + Math.random().toString(36).slice(2, 10);
    let meta = null, relay = null;
    for (let i = 0; i < total; i++) {
      $("status").textContent = "登録中... " + (i + 1) + "/" + total + " (" + f.name + ")";
      const part = bytes.subarray(i * FW_CHUNK, Math.min(bytes.length, (i + 1) * FW_CHUNK));
      const j = await apiJson("/api/fw/upload/chunk", {
        upload_id: uid, board: board, version: ver, sig: sig,
        index: i, total: total, size: bytes.length, data: bytesToB64(part) });
      if (j.meta) meta = j.meta;
      if (j.fw_relay) relay = j.fw_relay;
    }
    if (!meta) throw new Error("登録が完了しませんでした");
    let msg = "登録しました: " + board + " v" + meta.version + " (" + (meta.size / 1024).toFixed(0) + " KB)";
    if (relay) msg += relay.ok ? " / " + relay.detail
      : " / 連携先への送信に失敗しました: " + (relay.detail || "") + " (「連携先へ送信」ボタンで再送できます)";
    $("status").textContent = msg;
  } catch (e) {
    $("status").textContent = "エラー: " + e.message + " (もう一度ファイルを選ぶと最初からやり直せます)";
    return;
  }
  loadFw().then(loadPeerFw); loadDevices();
}
$("fwfile").addEventListener("change", e => {
  const f = e.target.files[0];
  e.target.value = "";  // 同じファイルを選び直しても change が発火するようにする
  if (!f) return;
  fwPending = f;
  uploadFw();
});
$("version").addEventListener("input", () => { if (fwPending) uploadFw(); });
$("board").addEventListener("change", () => { applyVerDefault(); if (fwPending) uploadFw(); });
loadFw().then(loadPeerFw); loadDevices();
</script></body></html>"""


SEND_PAGE = """<!DOCTYPE html><html lang="ja"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>EPD 指定画像の送信</title><style>
body { font-family: sans-serif; padding: 20px; background: #f4f4f9; margin: 0; }
.card { background: white; padding: 15px; border-radius: 8px; box-shadow: 0 2px 5px rgba(0,0,0,0.1); margin-bottom: 20px; }
h2 { margin-top: 0; }
details.card > summary { cursor: pointer; font-size: 19px; font-weight: bold; margin-bottom: 10px; }
details.card:not([open]) > summary { margin-bottom: 0; }
details.card > summary { list-style: none; }
details.card > summary::-webkit-details-marker { display: none; }
details.card > summary::before { content: "▸ "; }
details.card[open] > summary::before { content: "▾ "; }
.btn { display: inline-block; padding: 8px 12px; text-decoration: none; border-radius: 4px; color: white; font-size: 14px; cursor: pointer; border: none; background: #2196F3; }
.btn-green { background: #4CAF50; } .btn-gray { background: #888; }
.note { color: #555; font-size: 13px; }
#status { font-size: 13px; min-height: 1.2em; white-space: pre-wrap; }
.grid { display: flex; flex-wrap: wrap; gap: 10px; }
.ph { width: 176px; cursor: pointer; border: 3px solid transparent; border-radius: 6px; padding: 2px; background: #fafafa; }
.ph.sel { border-color: #2196F3; }
.ph img { width: 100%; display: block; }
.ph .lb { font-size: 11px; color: #333; word-break: break-all; }
.dev { display: block; margin: 6px 0; font-size: 14px; }
/* v1.12: 狭幅でもページ全体がはみ出さないための共通対策 */
.tblwrap { overflow-x: auto; -webkit-overflow-scrolling: touch; max-width: 100%; }
.tblwrap > table { min-width: 540px; }
td, th { overflow-wrap: anywhere; }
.note, a, .lb { overflow-wrap: anywhere; }
img, canvas { max-width: 100%; }
@media (max-width: 640px) {
  body { padding: 10px; }
  .card { padding: 10px; }
  .row { flex-wrap: wrap; }
  .row > label:first-child { flex: 0 0 auto; }
  .row .note { flex: 1 1 100%; }
  select, input[type=text], input[type=number], input[type=file] { max-width: 100%; box-sizing: border-box; }
}
</style></head><body>
<div class="card">
<h2>指定画像の送信</h2>
<p class="note">__NAV__</p>
<p class="note">写真と送信先を選んで送ると、本体がその場で表示します (1枚ずつ /upload する通常プッシュと同じ仕組み)。
選んだ端末だけに送ります。到達できない端末 (遠隔の pull 専用など) には送れません。</p>
<h3>1. 写真を選ぶ</h3>
<p>
<button class="btn" id="tab_spool">スプールから選ぶ</button>
<button class="btn btn-gray" id="tab_upload">画像をアップロード</button>
</p>
<div id="spool_area">
<p>
<button class="btn" id="spool_del">選択した画像を削除</button>
<button class="btn" id="spool_clear" style="background:#f44336">スプールを初期化 (全削除)</button>
<button class="btn btn-gray" id="seen_reset">配信済みリストをリセット</button>
</p>
<p class="note">各写真のチェックボックスで削除対象を選びます。削除しても配信済みの
記録 (seen) は残るため、通常サイクルで同じ写真が再送されることはありません。
お気に入り (★) の写真は保護のため削除できません。</p>
<div class="grid" id="photos"><span class="note">読み込み中...</span></div>
</div>
<div id="upload_area" style="display:none">
<p><label class="btn btn-gray" style="cursor:pointer">画像ファイルを選ぶ<input type="file" id="upfile" accept="image/*" style="display:none"></label>
<span id="upname" class="note"></span></p>
<p><img id="uppreview" style="max-width:400px;display:none;border:1px solid #000"></p>
<label class="dev"><input type="checkbox" id="rotation"> ローテーションに混ぜる (スプールに追加する)。
チェックなしは「その場の表示だけ」です</label>
</div>
<h3>2. 送信先を選ぶ (複数可)</h3>
<div id="devices"><span class="note">読み込み中...</span></div>
<p><button class="btn btn-green" id="send">送信する</button></p>
<p id="status"></p>
</div>
<script>
const $ = id => document.getElementById(id);
const BASE_PATH = "__INGRESS__";
function token() { return localStorage.getItem("epd_token") || ""; }
async function api(path, body) {
  const opt = { method: body ? "POST" : "GET", headers: { "Content-Type": "application/json", "X-API-Token": token() } };
  if (body) opt.body = JSON.stringify(body);
  let r = await fetch(BASE_PATH + path, opt);
  if (r.status === 403 || r.status === 401) {
    const t = prompt("APIトークンを入力してください (アドオン設定の api_token)");
    if (t) { localStorage.setItem("epd_token", t); return api(path, body); }
  }
  return r;
}
let mode = "spool", selLabel = null, upData = null;
function setMode(m) {
  mode = m;
  $("spool_area").style.display = m === "spool" ? "" : "none";
  $("upload_area").style.display = m === "upload" ? "" : "none";
  $("tab_spool").className = "btn" + (m === "spool" ? "" : " btn-gray");
  $("tab_upload").className = "btn" + (m === "upload" ? "" : " btn-gray");
}
$("tab_spool").addEventListener("click", () => setMode("spool"));
$("tab_upload").addEventListener("click", () => setMode("upload"));
async function loadPhotos() {
  const r = await api("/api/send/photos"); const j = await r.json();
  const box = $("photos"); box.innerHTML = "";
  if (!j.photos || !j.photos.length) {
    box.innerHTML = "<span class='note'>スプールに写真がありません (pull配送で変換済みの写真がここに入ります)</span>";
    return;
  }
  for (const p of j.photos) {
    const d = document.createElement("div");
    d.className = "ph" + (p.label === selLabel ? " sel" : "");
    d.innerHTML = (p.preview ? `<img src="${BASE_PATH}/spool_preview/${encodeURIComponent(p.preview)}">` : "")
      + `<div class="lb">${p.favorite ? "★ " : ""}${p.label}<br>${p.panels.join(" / ")}</div>`;
    const ck = document.createElement("input");
    ck.type = "checkbox"; ck.className = "delck"; ck.value = p.label;
    if (p.favorite) { ck.disabled = true; ck.title = "お気に入りは削除できません"; }
    ck.addEventListener("click", e => e.stopPropagation());
    d.querySelector(".lb").prepend(ck);
    const fb = document.createElement("button");
    fb.type = "button"; fb.textContent = p.favorite ? "★" : "☆";
    fb.title = p.favorite ? "お気に入りを外す" : "お気に入りにする (端末の自動削除から保護されます)";
    fb.style.cssText = "background:none;border:none;cursor:pointer;font-size:15px;color:#e6a817;padding:0 2px";
    fb.addEventListener("click", async e => {
      e.stopPropagation();
      fb.disabled = true;
      try {
        for (const f of (p.files || [])) {
          const r = await api("/api/favorites", { name: f, on: !p.favorite });
          if (!r.ok) throw new Error(r.status);
        }
        loadPhotos();
      } catch (err) { $("status").textContent = "お気に入りの変更に失敗: " + err.message; fb.disabled = false; }
    });
    d.querySelector(".lb").prepend(fb);
    d.addEventListener("click", () => {
      selLabel = p.label;
      document.querySelectorAll(".ph").forEach(x => x.classList.remove("sel"));
      d.classList.add("sel");
    });
    box.appendChild(d);
  }
}
$("spool_del").addEventListener("click", async () => {
  const labels = [...document.querySelectorAll(".delck:checked")].map(x => x.value);
  if (!labels.length) { $("status").textContent = "削除する画像を選んでください"; return; }
  if (!confirm(labels.length + " 件をスプールから削除しますか")) return;
  try {
    const r = await api("/api/spool/delete", { labels }); const j = await r.json();
    if (!r.ok) throw new Error(j.error || r.status);
    $("status").textContent = (j.results || []).map(x => `${x.label}: ${x.detail}`).join("\\n");
    if (labels.includes(selLabel)) selLabel = null;
    loadPhotos();
  } catch (e) { $("status").textContent = "エラー: " + e.message; }
});
$("spool_clear").addEventListener("click", async () => {
  if (!confirm("スプールを初期化します。全ての写真 (お気に入りを除く) が削除されます。よろしいですか")) return;
  try {
    const r = await api("/api/spool/clear", {}); const j = await r.json();
    if (!r.ok) throw new Error(j.error || r.status);
    $("status").textContent = `${j.deleted || 0} 件を削除しました`
      + ((j.skipped && j.skipped.length) ? ` (お気に入りのため残したもの: ${j.skipped.join(", ")})` : "");
    selLabel = null;
    loadPhotos();
  } catch (e) { $("status").textContent = "エラー: " + e.message; }
});
$("seen_reset").addEventListener("click", async () => {
  if (!confirm("配信済みリストをリセットします。全ての写真が先頭から再配信されるようになります。連携先 (HA) のリストも一緒にリセットされます。よろしいですか")) return;
  try {
    const r = await api("/api/seen/reset", {}); const j = await r.json();
    if (!r.ok) throw new Error(j.error || r.status);
    $("status").textContent = `配信済みリストをリセットしました (seen ${j.seen} 件 / プル ${j.seen_pull} 件 / 相手分 ${j.peer_seen} 件)`
      + (j.queued ? "。連携先へもリセットを依頼しました (約1分以内に実行されます)" : "");
  } catch (e) { $("status").textContent = "エラー: " + e.message; }
});
async function loadDevices() {
  const r = await api("/api/send/devices"); const j = await r.json();
  const box = $("devices"); box.innerHTML = "";
  if (!j.devices || !j.devices.length) {
    box.innerHTML = "<span class='note'>送信先が設定されていません (アドオン設定の esp32_url / 単体版の ESP32_URL)</span>";
    return;
  }
  for (const d of j.devices) {
    const lb = document.createElement("label");
    lb.className = "dev";
    const ck = document.createElement("input");
    ck.type = "checkbox"; ck.className = "devck"; ck.value = d.entry;
    lb.appendChild(ck);
    lb.appendChild(document.createTextNode(" " + (d.label || d.url) + " (" + d.panel + ")"));
    box.appendChild(lb);
  }
}
$("upfile").addEventListener("change", e => {
  const f = e.target.files[0]; if (!f) return;
  const rd = new FileReader();
  rd.onload = () => {
    upData = rd.result.split(",")[1];
    $("upname").textContent = f.name;
    $("uppreview").src = rd.result; $("uppreview").style.display = "";
  };
  rd.readAsDataURL(f);
});
$("send").addEventListener("click", async () => {
  const devs = [...document.querySelectorAll(".devck:checked")].map(x => x.value);
  if (!devs.length) { $("status").textContent = "送信先を選んでください"; return; }
  let path, body;
  if (mode === "spool") {
    if (!selLabel) { $("status").textContent = "写真を選んでください"; return; }
    path = "/api/send/photo"; body = { label: selLabel, devices: devs };
  } else {
    if (!upData) { $("status").textContent = "画像ファイルを選んでください"; return; }
    path = "/api/send/upload";
    body = { data: upData, devices: devs, rotation: $("rotation").checked };
  }
  $("status").textContent = "送信中...";
  try {
    const r = await api(path, body); const j = await r.json();
    if (!r.ok) throw new Error(j.error || r.status);
    const lines = (j.results || []).map(x => `${x.device}: ${x.detail}`);
    if (j.spooled) lines.push(`スプールに追加しました (${j.spooled})`);
    $("status").textContent = lines.join("\\n") || "完了しました";
    if (j.spooled) loadPhotos();
  } catch (e) { $("status").textContent = "エラー: " + e.message; }
});
loadPhotos(); loadDevices();
</script></body></html>"""


ENV_PAGE = """<!DOCTYPE html><html lang="ja"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>EPD .env 編集</title><style>
body { font-family: sans-serif; padding: 20px; background: #f4f4f9; margin: 0; }
.card { background: white; padding: 15px; border-radius: 8px; box-shadow: 0 2px 5px rgba(0,0,0,0.1); margin-bottom: 20px; }
h2 { margin-top: 0; }
details.card > summary { cursor: pointer; font-size: 19px; font-weight: bold; margin-bottom: 10px; }
details.card:not([open]) > summary { margin-bottom: 0; }
details.card > summary { list-style: none; }
details.card > summary::-webkit-details-marker { display: none; }
details.card > summary::before { content: "▸ "; }
details.card[open] > summary::before { content: "▾ "; }
.btn { display: inline-block; padding: 8px 12px; border-radius: 4px; color: white; font-size: 14px; cursor: pointer; border: none; background: #2196F3; }
.btn-green { background: #4CAF50; }
.note { color: #555; font-size: 13px; }
#status { font-size: 13px; min-height: 1.2em; }
.row { display: flex; align-items: center; gap: 10px; margin: 8px 0; }
.row label { width: 240px; font-size: 13px; word-break: break-all; }
.row input { flex: 1; padding: 6px; border: 1px solid #ccc; border-radius: 4px; font-size: 14px; }
.row select { flex: 1; padding: 6px; border: 1px solid #ccc; border-radius: 4px; font-size: 14px; }
.row input[type=range] { padding: 0; }
.row input[type=number] { flex: 0 0 110px; }
/* v1.12: 狭幅でもページ全体がはみ出さないための共通対策 */
.tblwrap { overflow-x: auto; -webkit-overflow-scrolling: touch; max-width: 100%; }
.tblwrap > table { min-width: 540px; }
td, th { overflow-wrap: anywhere; }
.note, a, .lb { overflow-wrap: anywhere; }
img, canvas { max-width: 100%; }
@media (max-width: 640px) {
  body { padding: 10px; }
  .card { padding: 10px; }
  .row { flex-wrap: wrap; }
  .row > label:first-child { flex: 0 0 auto; }
  .row .note { flex: 1 1 100%; }
  select, input[type=text], input[type=number], input[type=file] { max-width: 100%; box-sizing: border-box; }
}
</style></head><body>
<div class="card">
<h2>.env 編集 (単体版サーバー設定)</h2>
<p class="note">__NAV__</p>
<div id="area"><p class="note">読み込み中...</p></div>
<p id="status"></p>
</div>
<script>
const $ = id => document.getElementById(id);
const BASE_PATH = "__INGRESS__";
function token() { return localStorage.getItem("epd_token") || ""; }
async function api(path, body) {
  const opt = { method: body ? "POST" : "GET", headers: { "Content-Type": "application/json", "X-API-Token": token() } };
  if (body) opt.body = JSON.stringify(body);
  let r = await fetch(BASE_PATH + path, opt);
  if (r.status === 403 || r.status === 401) {
    const t = prompt("APIトークンを入力してください");
    if (t) { localStorage.setItem("epd_token", t); return api(path, body); }
  }
  return r;
}
(async () => {
  const r = await api("/api/env"); const j = await r.json();
  const area = $("area");
  if (!j.available) { area.innerHTML = "<p>" + j.reason + "</p>"; return; }
  area.innerHTML = "";
  for (const e of j.entries) {
    const row = document.createElement("div");
    row.className = "row";
    const secret = /TOKEN|PASSWORD|SECRET|WEBHOOK/.test(e.key);
    const ctl = e.control || { kind: "text" };
    const lab = document.createElement("label");
    lab.textContent = e.key;
    row.appendChild(lab);
    if (ctl.kind === "select" && !secret) {
      const sel = document.createElement("select");
      sel.dataset.key = e.key;
      for (const o of ctl.options) {
        const op = document.createElement("option");
        op.value = o; op.textContent = o;
        sel.appendChild(op);
      }
      sel.value = e.value;
      row.appendChild(sel);
    } else if (ctl.kind === "range" && !secret) {
      const rg = document.createElement("input");
      rg.type = "range"; rg.min = ctl.min; rg.max = ctl.max; rg.value = e.value;
      const num = document.createElement("input");
      num.type = "number"; num.min = ctl.min; num.max = ctl.max;
      num.dataset.key = e.key; num.value = e.value;
      rg.addEventListener("input", () => num.value = rg.value);
      num.addEventListener("input", () => rg.value = num.value);
      row.appendChild(rg); row.appendChild(num);
    } else if (ctl.kind === "number" && !secret) {
      const num = document.createElement("input");
      num.type = "number"; num.min = ctl.min; num.max = ctl.max;
      num.dataset.key = e.key; num.value = e.value;
      num.style.flex = "1";
      row.appendChild(num);
    } else {
      const inp = document.createElement("input");
      inp.dataset.key = e.key;
      inp.type = secret ? "password" : "text";
      inp.value = e.value;
      row.appendChild(inp);
    }
    area.appendChild(row);
  }
  const note = document.createElement("p");
  note.className = "note";
  note.textContent = "「保存する」だけでは即時には反映されません。「保存して再起動」を押すと、"
    + "保存した直後にサーバーが再起動して新しい値で動き出します。"
    + " コンソール側で環境変数を設定している場合は、そちらが優先されることがあります。";
  area.appendChild(note);
  async function saveEnv(restart) {
    const values = {};
    document.querySelectorAll("[data-key]").forEach(i => values[i.dataset.key] = i.value);
    const rr = await api("/api/env", { values, restart });
    const jj = await rr.json();
    if (!rr.ok) { $("status").textContent = "エラー: " + (jj.error || rr.status); return; }
    if (jj.restart) {
      $("status").textContent = "保存しました。再起動中です。数秒後にこのページを再読み込みしてください。";
      setTimeout(() => location.reload(), 6000);
    } else {
      $("status").textContent = "保存しました。再起動で反映されます";
    }
  }
  const btn = document.createElement("button");
  btn.className = "btn btn-green"; btn.textContent = "保存する";
  btn.addEventListener("click", () => saveEnv(false));
  area.appendChild(btn);
  area.appendChild(document.createTextNode(" "));
  const rbtn = document.createElement("button");
  rbtn.className = "btn"; rbtn.textContent = "保存して再起動";
  rbtn.addEventListener("click", async () => {
    if (!confirm("保存してサーバーを再起動しますか")) return;
    $("status").textContent = "保存して再起動します...";
    await saveEnv(true);
  });
  area.appendChild(rbtn);
})();
</script></body></html>"""


UPDATE_PAGE = """<!DOCTYPE html><html lang="ja"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>EPD アップデート</title><style>
body { font-family: sans-serif; padding: 20px; background: #f4f4f9; margin: 0; }
.card { background: white; padding: 15px; border-radius: 8px; box-shadow: 0 2px 5px rgba(0,0,0,0.1); margin-bottom: 20px; }
h2 { margin-top: 0; }
details.card > summary { cursor: pointer; font-size: 19px; font-weight: bold; margin-bottom: 10px; }
details.card:not([open]) > summary { margin-bottom: 0; }
details.card > summary { list-style: none; }
details.card > summary::-webkit-details-marker { display: none; }
details.card > summary::before { content: "▸ "; }
details.card[open] > summary::before { content: "▾ "; }
.btn { display: inline-block; padding: 8px 12px; text-decoration: none; border-radius: 4px; color: white; font-size: 14px; cursor: pointer; border: none; background: #2196F3; }
.btn-green { background: #4CAF50; } .btn-gray { background: #888; }
.note { color: #555; font-size: 13px; }
#status { font-size: 13px; min-height: 1.2em; white-space: pre-wrap; }
/* v1.12: 狭幅でもページ全体がはみ出さないための共通対策 */
.tblwrap { overflow-x: auto; -webkit-overflow-scrolling: touch; max-width: 100%; }
.tblwrap > table { min-width: 540px; }
td, th { overflow-wrap: anywhere; }
.note, a, .lb { overflow-wrap: anywhere; }
img, canvas { max-width: 100%; }
@media (max-width: 640px) {
  body { padding: 10px; }
  .card { padding: 10px; }
  .row { flex-wrap: wrap; }
  .row > label:first-child { flex: 0 0 auto; }
  .row .note { flex: 1 1 100%; }
  select, input[type=text], input[type=number], input[type=file] { max-width: 100%; box-sizing: border-box; }
}
</style></head><body>
<div class="card">
<h2>アップデート (zipアップロードで自己更新)</h2>
<p class="note">__NAV__</p>
<div id="area"><p class="note">読み込み中...</p></div>
<p id="status"></p>
</div>
<script>
const $ = id => document.getElementById(id);
const BASE_PATH = "__INGRESS__";
function token() { return localStorage.getItem("epd_token") || ""; }
async function api(path, body) {
  const opt = { method: body ? "POST" : "GET", headers: { "Content-Type": "application/json", "X-API-Token": token() } };
  if (body) opt.body = JSON.stringify(body);
  let r = await fetch(BASE_PATH + path, opt);
  if (r.status === 403 || r.status === 401) {
    const t = prompt("APIトークンを入力してください");
    if (t) { localStorage.setItem("epd_token", t); return api(path, body); }
  }
  const _txt = await r.text();
  r.json = async () => {
    if (!_txt) throw new Error("サーバーからの応答が空でした (HTTP " + r.status + ")");
    try { return JSON.parse(_txt); }
    catch (e) { throw new Error("サーバーから不正な応答が返りました (HTTP " + r.status + "): " + _txt.slice(0, 60)); }
  };
  return r;
}
(async () => {
  const r = await api("/api/update/status"); const j = await r.json();
  const area = $("area");
  if (!j.available) { area.innerHTML = "<p>" + j.reason + "</p>"; return; }
  area.innerHTML = `
<p class="note">配布zip (epd-feed-altare.zip / epd-feed-oci.zip) をアップロードすると、
中のプログラムファイル (${(j.files || []).join(", ")}) だけを差し替えて、自動で再起動します。</p>
<p class="note"><b>.env は zip に含まれていても絶対に上書きしません</b> (設定とトークンを保護するため)。
対象外のファイルはスキップされ、../ などの危険なパスは拒否されます。
差し替え前のファイルの退避 (backup-&lt;日時&gt; フォルダ) は、環境変数 UPDATE_BACKUP=1 のときだけ行います (既定は退避しません)。</p>
<p><label class="btn btn-gray" style="cursor:pointer">zipファイルを選ぶ<input type="file" id="zipfile" accept=".zip" style="display:none"></label>
<span id="zipname" class="note"></span></p>
<p><button class="btn btn-green" id="go" disabled>アップロードして更新</button></p>`;
  let zipData = null;
  $("zipfile").addEventListener("change", e => {
    const f = e.target.files[0]; if (!f) return;
    const rd = new FileReader();
    rd.onload = () => {
      zipData = rd.result.split(",")[1];
      $("zipname").textContent = f.name;
      $("go").disabled = false;
    };
    rd.readAsDataURL(f);
  });
  $("go").addEventListener("click", async () => {
    if (!zipData) return;
    if (!confirm("アップロードした zip で更新し、再起動しますか")) return;
    $("go").disabled = true;
    $("status").textContent = "更新中...";
    try {
      const rr = await api("/api/update/upload", { data: zipData });
      const jj = await rr.json();
      if (!rr.ok) throw new Error(jj.error || rr.status);
      const lines = [];
      lines.push("更新したファイル: " + (jj.updated.length ? jj.updated.join(", ") : "(なし)"));
      if (jj.skipped.length) lines.push("スキップ: " + jj.skipped.join(" / "));
      if (jj.rejected.length) lines.push("拒否: " + jj.rejected.join(" / "));
      if (jj.backup) lines.push("バックアップ: " + jj.backup);
      if (jj.restart) {
        lines.push("再起動します。数秒後にこのページを再読み込みしてください。");
        setTimeout(() => location.reload(), 6000);
      }
      $("status").textContent = lines.join("\\n");
    } catch (e) {
      $("status").textContent = "エラー: " + e.message;
      $("go").disabled = false;
    }
  });
})();
</script></body></html>"""

MEM_PAGE = """<!DOCTYPE html><html lang="ja"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>EPD メモリ退避・復元</title><style>
body { font-family: sans-serif; padding: 20px; background: #f4f4f9; margin: 0; }
.card { background: white; padding: 15px; border-radius: 8px; box-shadow: 0 2px 5px rgba(0,0,0,0.1); margin-bottom: 20px; }
h2 { margin-top: 0; }
.btn { display: inline-block; padding: 8px 12px; text-decoration: none; border-radius: 4px; color: white; font-size: 14px; cursor: pointer; border: none; background: #2196F3; }
.btn-green { background: #4CAF50; } .btn-gray { background: #888; }
.btn:disabled { background: #aaa; }
.note { color: #555; font-size: 13px; }
#status, #expstatus, #impstatus { font-size: 13px; min-height: 1.2em; white-space: pre-wrap; }
table { border-collapse: collapse; width: 100%; font-size: 13px; }
th, td { border-bottom: 1px solid #ddd; padding: 5px; text-align: left; }
.tblwrap { overflow-x: auto; -webkit-overflow-scrolling: touch; max-width: 100%; }
td, th { overflow-wrap: anywhere; }
.note, a { overflow-wrap: anywhere; }
</style></head><body>
<div class="card">
<h2>メモリ退避・復元</h2>
<p class="note">__NAV__</p>
<p class="note">ホスティング側のディスクに書けない間、サーバーは状態や生成物を
メモリに保持して動き続けます (メモリ保持)。保持分はプロセス再起動で消えるため、
再起動の前にここで退避 (ダウンロード) し、再起動後に復元してください。
ディスクに書ける状態では保持分は空に近いため、その場合は退避不要です。</p>
<h3>現在の保持状況</h3>
<p><button class="btn" id="refresh">状況を更新</button></p>
<p id="status">読み込み中...</p>
<div class="tblwrap"><table id="tbl"></table></div>
<h3>退避 (ダウンロード)</h3>
<p class="note">保持分すべてをスナップショット JSON としてダウンロードします。
ファイルは数十MBになることがあります。</p>
<p><button class="btn btn-green" id="export">退避ファイルをダウンロード</button></p>
<p id="expstatus"></p>
<h3>復元 (アップロード)</h3>
<p class="note">退避ファイルを選んで復元します。復元した内容は通常経路で書き戻され、
ディスクに書ければディスクへ、書けなければ再びメモリ保持になります。</p>
<p><input type="file" id="impfile" accept=".json,application/json">
<button class="btn" id="import">復元する</button></p>
<p id="impstatus"></p>
<h3>設定バックアップ (書き出し)</h3>
<p class="note">調整設定・プリセット・運用設定・デバイス別設定・デバイス登録・
お気に入りを1つの JSON ファイルにまとめます。APIトークンや .env などの
秘密情報は含まれません。ホストの移行や複数サーバーの構築に使えます。</p>
<p><button class="btn btn-green" id="bkexport">設定バックアップをダウンロード</button></p>
<p id="bkexpstatus"></p>
<h3>設定バックアップ (復元)</h3>
<p class="note">書き出した設定バックアップを選んで復元します。
現在の設定はバックアップの内容で置き換わります。</p>
<p><input type="file" id="bkfile" accept=".json,application/json">
<button class="btn" id="bkimport">設定を復元する</button></p>
<p id="bkimpstatus"></p>
__SELF_UPDATE__
</div>
<script>
const $ = id => document.getElementById(id);
const BASE_PATH = "__INGRESS__";
function token() { return localStorage.getItem("epd_token") || ""; }
async function api(path, body, raw) {
  const opt = { method: body ? "POST" : "GET", headers: { "X-API-Token": token() } };
  if (body) { opt.body = raw ? body : JSON.stringify(body); opt.headers["Content-Type"] = "application/json"; }
  let r = await fetch(BASE_PATH + path, opt);
  if (r.status === 403 || r.status === 401) {
    const t = prompt("APIトークンを入力してください (アドオン設定の api_token)");
    if (t) { localStorage.setItem("epd_token", t); return api(path, body, raw); }
  }
  return r;
}
function kb(n) { return n >= 1048576 ? (n/1048576).toFixed(1) + " MB" : n >= 1024 ? (n/1024).toFixed(1) + " KB" : n + " B"; }
async function refresh() {
  $("status").textContent = "読み込み中...";
  try {
    const r = await api("/api/mem/status");
    if (!r.ok) { $("status").textContent = "取得失敗: HTTP " + r.status; return; }
    const j = await r.json();
    $("status").textContent = "テキスト " + j.text_count + " 件 (" + kb(j.text_bytes) + ") / バイナリ " +
      j.blob_count + " 件 (" + kb(j.blob_bytes) + "、上限 " + kb(j.blob_cap_bytes) + ")";
    let h = "<tr><th>種別</th><th>パス (相対)</th><th>サイズ</th></tr>";
    for (const t of j.texts) h += "<tr><td>text</td><td>" + t.rel + "</td><td>" + kb(t.size) + "</td></tr>";
    for (const b of j.blobs) h += "<tr><td>bin</td><td>" + b.rel + "</td><td>" + kb(b.size) + "</td></tr>";
    $("tbl").innerHTML = h;
  } catch (e) { $("status").textContent = "取得失敗: " + e; }
}
$("refresh").addEventListener("click", refresh);
$("export").addEventListener("click", async () => {
  $("export").disabled = true; $("expstatus").textContent = "取得中... (大きい場合は時間がかかります)";
  try {
    const r = await api("/api/mem/export");
    if (!r.ok) { $("expstatus").textContent = "失敗: HTTP " + r.status; return; }
    const blob = await r.blob();
    const a = document.createElement("a");
    const ts = new Date(); const p = n => String(n).padStart(2, "0");
    a.href = URL.createObjectURL(blob);
    a.download = "mem-snapshot-" + ts.getFullYear() + p(ts.getMonth()+1) + p(ts.getDate()) + "-" + p(ts.getHours()) + p(ts.getMinutes()) + p(ts.getSeconds()) + ".json";
    a.click(); URL.revokeObjectURL(a.href);
    $("expstatus").textContent = "ダウンロードしました (" + kb(blob.size) + ")";
  } catch (e) { $("expstatus").textContent = "失敗: " + e; }
  $("export").disabled = false;
});
$("import").addEventListener("click", async () => {
  const f = $("impfile").files[0];
  if (!f) { $("impstatus").textContent = "ファイルを選んでください"; return; }
  $("import").disabled = true; $("impstatus").textContent = "読み込み中...";
  try {
    const text = await f.text();
    const head = JSON.parse(text);
    if (head.format !== "epd-mem-snapshot-1") { $("impstatus").textContent = "形式が違います (epd-mem-snapshot-1 ではありません)"; $("import").disabled = false; return; }
    $("impstatus").textContent = "送信中... (" + kb(f.size) + ")";
    const r = await api("/api/mem/import", text, true);
    if (!r.ok) { $("impstatus").textContent = "失敗: HTTP " + r.status; $("import").disabled = false; return; }
    const j = await r.json();
    $("impstatus").textContent = "復元しました: テキスト " + j.text_count + " 件 / バイナリ " + j.blob_count + " 件";
    refresh();
  } catch (e) { $("impstatus").textContent = "失敗: " + e; }
  $("import").disabled = false;
});
$("bkexport").addEventListener("click", async () => {
  $("bkexport").disabled = true; $("bkexpstatus").textContent = "取得中...";
  try {
    const r = await api("/api/backup/export");
    if (!r.ok) { $("bkexpstatus").textContent = "失敗: HTTP " + r.status; return; }
    const blob = await r.blob();
    const a = document.createElement("a");
    const ts = new Date(); const p = n => String(n).padStart(2, "0");
    a.href = URL.createObjectURL(blob);
    a.download = "epd-config-backup-" + ts.getFullYear() + p(ts.getMonth()+1) + p(ts.getDate()) + "-" + p(ts.getHours()) + p(ts.getMinutes()) + p(ts.getSeconds()) + ".json";
    a.click(); URL.revokeObjectURL(a.href);
    $("bkexpstatus").textContent = "ダウンロードしました (" + kb(blob.size) + ")";
  } catch (e) { $("bkexpstatus").textContent = "失敗: " + e; }
  $("bkexport").disabled = false;
});
$("bkimport").addEventListener("click", async () => {
  const f = $("bkfile").files[0];
  if (!f) { $("bkimpstatus").textContent = "ファイルを選んでください"; return; }
  $("bkimport").disabled = true; $("bkimpstatus").textContent = "読み込み中...";
  try {
    const text = await f.text();
    const head = JSON.parse(text);
    if (head.format !== "epd-config-backup-1") { $("bkimpstatus").textContent = "形式が違います (epd-config-backup-1 ではありません)"; $("bkimport").disabled = false; return; }
    if (!confirm("現在の設定をバックアップの内容で置き換えます。よろしいですか？")) { $("bkimpstatus").textContent = "中止しました"; $("bkimport").disabled = false; return; }
    const r = await api("/api/backup/import", text, true);
    const j = await r.json().catch(() => ({}));
    if (!r.ok) { $("bkimpstatus").textContent = "失敗: HTTP " + r.status + (j.error ? " (" + j.error + ")" : ""); $("bkimport").disabled = false; return; }
    $("bkimpstatus").textContent = "復元しました: " + (j.applied || []).join(", ");
  } catch (e) { $("bkimpstatus").textContent = "失敗: " + e; }
  $("bkimport").disabled = false;
});
const subtn = $("selfupdate");
if (subtn) subtn.addEventListener("click", async () => {
  subtn.disabled = true; $("sustatus").textContent = "開始中...";
  try {
    const r = await api("/api/self_update", {});
    const j = await r.json().catch(() => ({}));
    $("sustatus").textContent = r.ok ? (j.detail || "開始しました") : "失敗: HTTP " + r.status;
  } catch (e) { $("sustatus").textContent = "失敗: " + e; }
  subtn.disabled = false;
});
refresh();
</script></body></html>"""


def _self_update_section():
    """メモリ画面のセルフ更新セクション (v1.55)。アドオン環境
    (SUPERVISOR_TOKEN あり) のときだけ出す。"""
    if not supervisor_token():
        return ""
    return """
<h3>アドオンのセルフ更新</h3>
<p class="note">アドオンストアの最新版を確認し、新しい版があれば
このアドオン自体を更新します。更新の間はアドオンが再起動します。
結果は通信履歴に残ります。</p>
<p><button class="btn btn-green" id="selfupdate">アドオンを最新版に更新</button></p>
<p id="sustatus"></p>"""


def _gas_settings_link() -> str:
    """GAS 設定ページへのリンク (v1.57)。GAS_FEED_URL が環境変数に
    あるときだけ返す (リンク先は GAS の設定画面 ?epd=settings)。"""
    url = os.environ.get("GAS_FEED_URL", "").strip().rstrip("/")
    if not url:
        return ""
    import html as _h
    return (' /\n<a href="' + _h.escape(url, quote=True)
            + '?epd=settings" target="_blank" rel="noopener">'
            'GAS設定 →</a>')


# サブページ共通のグループナビ (v1.44、WebUI整理)。相対リンクなので
# 単体版・HA Ingress どちらでも同じ階層のページへ飛べる。
NAV_SUB_HTML = (
    '<a href="./">← 変換調整</a> ｜ 配信: '
    '<a href="send">指定画像の送信</a>・<a href="firmware">FW登録・今すぐ送信</a>'
    ' ｜ 端末: <a href="history">通信履歴</a>・'
    '<a href="devcfg">端末設定</a>'
    ' ｜ <a href="settings-guide">設定の説明</a>・'
    '<a href="setup_check">初期設定チェック</a> '
    '<span>バージョン __VERSION__</span>')


def remote_page(ui, ingress="") -> bytes:
    """リモート (Altare) 管理ページ (v1.15)。peer_url 先の単体版に対して
    ハートビート確認・.env 編集・zip更新・今すぐ配信を中継する。"""
    import html as _html
    if not ui.peer_url and not ui.peer_inbox:
        body = """<!DOCTYPE html><html lang="ja"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>EPD リモート管理</title></head><body style="font-family:sans-serif;padding:20px">
<h2>リモート管理</h2>
<p>__NAV__</p>
<p>peer_url が未設定のため、リモート管理は使えません。
アドオンの「設定」タブで peer_url (連携先の調整WebUI URL) を設定してください
(単体版では .env の PEER_URL)。</p>
</body></html>"""
        return body.replace("__NAV__", NAV_SUB_HTML).replace("__VERSION__", "v" + bridge.VERSION).encode()
    peer = _html.escape(ui.peer_url, quote=True) or \
        "報告+キュー方式 (連携先からの報告を表示しています)"
    html = """<!DOCTYPE html><html lang="ja"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>EPD リモート管理 （連携先）</title><style>
body { font-family: sans-serif; padding: 20px; background: #f4f4f9; margin: 0; }
.card { background: white; padding: 15px; border-radius: 8px; box-shadow: 0 2px 5px rgba(0,0,0,0.1); margin-bottom: 20px; }
h2 { margin-top: 0; }
details.card > summary { cursor: pointer; font-size: 19px; font-weight: bold; margin-bottom: 10px; }
details.card:not([open]) > summary { margin-bottom: 0; }
details.card > summary { list-style: none; }
details.card > summary::-webkit-details-marker { display: none; }
details.card > summary::before { content: "▸ "; }
details.card[open] > summary::before { content: "▾ "; }
.btn { display: inline-block; padding: 8px 12px; text-decoration: none; border-radius: 4px; color: white; font-size: 14px; cursor: pointer; border: none; background: #2196F3; }
.btn-green { background: #4CAF50; } .btn-gray { background: #888; }
.btn:disabled { background: #aaa; }
.note { color: #555; font-size: 13px; }
#status, #envstatus, #upstatus { font-size: 13px; min-height: 1.2em; white-space: pre-wrap; }
table { border-collapse: collapse; width: 100%; font-size: 14px; }
th, td { border-bottom: 1px solid #ddd; padding: 6px; text-align: left; }
.badge { padding: 2px 8px; border-radius: 8px; color: white; font-size: 12px; }
.b-ok { background: #4CAF50; } .b-ng { background: #f44336; }
.tblwrap { overflow-x: auto; -webkit-overflow-scrolling: touch; max-width: 100%; }
.tblwrap > table { min-width: 540px; }
td, th { overflow-wrap: anywhere; }
.note, a, .lb { overflow-wrap: anywhere; }
img, canvas { max-width: 100%; }
@media (max-width: 640px) {
  body { padding: 10px; }
  .card { padding: 10px; }
  .row { flex-wrap: wrap; }
  .row > label:first-child { flex: 0 0 auto; }
  .row .note { flex: 1 1 100%; }
  select, input[type=text], input[type=number], input[type=file] { max-width: 100%; box-sizing: border-box; }
}
/* v1.33 (④): ハートビート表のスマホ対応。狭幅では見出し行を隠し、1端末の
   行を flex の段組みにして、セル内の値が途中で改行しないようにする */
@media (max-width: 700px) {
  .tblwrap > table.hbtable { min-width: 0; }
  table.hbtable thead { display: none; }
  table.hbtable tbody { display: block; }
  table.hbtable tr { display: flex; flex-wrap: wrap; align-items: center;
                     border-bottom: 1px solid #ddd; padding: 4px 0; }
  table.hbtable td { border-bottom: none; white-space: nowrap; }
  table.hbtable td[colspan] { white-space: normal; }
}
input[type=text] { width: 100%; box-sizing: border-box; padding: 4px; }
.envkey { font-family: monospace; font-size: 13px; white-space: nowrap; }
tr.diff td { background: #fff3cd; }
.diffbadge { padding: 1px 6px; border-radius: 8px; color: white; font-size: 11px; background: #e65100; white-space: nowrap; }
td select { width: 100%; box-sizing: border-box; padding: 4px; }
td input[type=number] { width: 100px; box-sizing: border-box; padding: 4px; }
td input[type=range] { width: 130px; vertical-align: middle; }
.grid { display: flex; flex-wrap: wrap; gap: 10px; }
.ph { width: 150px; border: 3px solid transparent; border-radius: 6px; padding: 2px; background: #fafafa; }
.ph img { width: 100%; display: block; }
.ph .lb { font-size: 11px; color: #333; word-break: break-all; }
</style></head><body>
<div class="card">
<h2>リモート管理 （連携先）</h2>
<p class="note">__NAV__</p>
<p class="note">連携先: __PEER__ のハートビート確認・.env 編集・アップデートを、
このサーバー経由で行います。更新や再起動を伴う操作は応答に時間がかかる
(最大30秒程度) ことがあり、再起動で応答が切れた場合は成功扱いになり得ます。
少し待ってから再読み込みして確認してください。</p>
<p class="note">バージョン: このサーバー __VERSION__ / 連携先: <span id="peerver">確認中...</span></p>
</div>
<div class="card">
<h2>ハートビート (連携先)</h2>
<div id="hbarea"><p class="note">読み込み中...</p></div>
<p id="status"></p>
</div>
<details class="card">
<summary>.env 編集 (連携先)</summary>
<div id="envarea"><p class="note">読み込み中...</p></div>
<p id="envstatus"></p>
</details>
<details class="card">
<summary>スプール管理 (連携先)</summary>
<div id="spoolarea"><p class="note">読み込み中...</p></div>
<p id="spoolstatus"></p>
</details>
<details class="card">
<summary>設定の同期 (このサーバー → 連携先)</summary>
<p class="note">このサーバーに保存されている画面設定を連携先にそのまま適用します (連携先側の
その種類の設定は、送った内容で置き換わります)。どの設定も保存先が毎サイクル読み直されるため、
適用は連携先の再起動なしで反映されます。調整ページの各カードにも同じボタンがあります。</p>
<div id="cfgsync"></div>
<p><button class="btn btn-green" id="cfgall">すべての設定を連携先に適用</button></p>
<p id="cfgstatus"></p>
</details>
<details class="card">
<summary>アップデート (連携先)</summary>
<div id="uparea"><p class="note">読み込み中...</p></div>
<p id="upstatus"></p>
</details>
<script>
const $ = id => document.getElementById(id);
const BASE_PATH = "__INGRESS__";
function token() { return localStorage.getItem("epd_token") || ""; }
async function api(path, body) {
  const opt = { method: body ? "POST" : "GET", headers: { "Content-Type": "application/json", "X-API-Token": token() } };
  if (body) opt.body = JSON.stringify(body);
  let r = await fetch(BASE_PATH + path, opt);
  if (r.status === 403 || r.status === 401) {
    const t = prompt("APIトークンを入力してください");
    if (t) { localStorage.setItem("epd_token", t); return api(path, body); }
  }
  const _txt = await r.text();
  r.json = async () => {
    if (!_txt) throw new Error("サーバーからの応答が空でした (HTTP " + r.status + ")");
    try { return JSON.parse(_txt); }
    catch (e) { throw new Error("サーバーから不正な応答が返りました (HTTP " + r.status + "): " + _txt.slice(0, 60)); }
  };
  return r;
}
function esc(s) { return String(s ?? "-").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c])); }
function agoStr(sec) {
  sec = Math.max(0, Math.floor(sec));
  if (sec < 90) return sec + " 秒前";
  if (sec < 5400) return Math.floor(sec / 60) + " 分前";
  if (sec < 172800) return Math.floor(sec / 3600) + " 時間 " + Math.floor(sec % 3600 / 60) + " 分前";
  return Math.floor(sec / 86400) + " 日前";
}
async function loadHb() {
  const area = $("hbarea");
  try {
    const r = await api("/api/relay/heartbeats"); const j = await r.json();
    if (!r.ok) throw new Error(j.error || r.status);
    $("peerver").textContent = j.version ? ("v" + j.version) : "不明 (旧版)";
    const now = Date.now() / 1000;
    let rows = "";
    for (const dev of (j.devices || [])) {
      const d = dev.data || {};
      const when = dev.received_at ? new Date(dev.received_at * 1000).toLocaleString("ja-JP", { timeZone: "Asia/Tokyo" }) : "-";
      const up = (typeof d.uptime_s === "number") ? Math.floor(d.uptime_s / 86400) + "日" + Math.floor(d.uptime_s % 86400 / 3600) + "時間" : "-";
      // v1.33: 表示中列を廃止し、名前を端末 WebUI (IPv6) へのリンクにする
      let nameHtml = esc(dev.name);
      if (d.ipv6 && String(d.ipv6).includes(":") && d.ipv6 !== "::")
        nameHtml = "<a href='http://[" + esc(d.ipv6) + "]/' target='_blank' rel='noopener'>" + nameHtml + "</a>";
      const btn = dev.push_entry
        ? "<button class='btn rpush' data-entry='" + esc(dev.push_entry) + "'>今すぐ配信</button>"
          + " <button class='btn rband' data-entry='" + esc(dev.push_entry) + "'>帯を送る</button>"
        : "<span class='note'>-</span>";
      rows += "<tr><td>" + nameHtml + "</td><td>" +
        (dev.stale ? "<span class='badge b-ng'>途絶</span>" : "<span class='badge b-ok'>受信中</span>") +
        "</td><td>" + esc(when) + "<br><span class='note'>" + agoStr(now - (dev.received_at || 0)) + "</span></td><td>" +
        esc(d.fw) + "</td><td>" + esc(d.rssi) + "</td><td>" + up +
        "</td><td>" + esc(d.files) + "</td><td class='note'>" + esc(dev.ip) + "</td><td>" + btn + "</td></tr>";
    }
    area.innerHTML = "<div class='tblwrap'><table class='hbtable'><thead><tr><th>名前</th><th>状態</th><th>最終受信 (JST)</th><th>FW</th><th>RSSI</th><th>稼働時間</th><th>枚数</th><th>送信元IP</th><th>配信</th></tr></thead><tbody>" +
      (rows || "<tr><td colspan='9' class='note'>まだ受信がありません</td></tr>") + "</tbody></table></div>";
    area.querySelectorAll(".rpush").forEach(b => b.addEventListener("click", async () => {
      if (!confirm("連携先から次の写真を今すぐ配信しますか")) return;
      b.disabled = true; const old = b.textContent; b.textContent = "配信中...";
      try {
        const rr = await api("/api/relay/push_now", { device: b.dataset.entry });
        const jj = await rr.json();
        if (!rr.ok) throw new Error(jj.error || rr.status);
        $("status").textContent = jj.ok ? ("配信しました: " + (jj.detail || "")) : ("配信できませんでした: " + (jj.detail || ""));
      } catch (e) { $("status").textContent = "配信できませんでした: " + e.message; }
      b.disabled = false; b.textContent = old;
    }));
    area.querySelectorAll(".rband").forEach(b => b.addEventListener("click", async () => {
      if (!confirm("連携先から現在の帯ファイルを今すぐ送りますか")) return;
      b.disabled = true; const old = b.textContent; b.textContent = "送信中...";
      try {
        const rr = await api("/api/relay/band_push", { device: b.dataset.entry });
        const jj = await rr.json();
        if (!rr.ok) throw new Error(jj.error || rr.status);
        $("status").textContent = jj.ok ? ("帯を送信しました: " + (jj.detail || "")) : ("帯を送信できませんでした: " + (jj.detail || ""));
      } catch (e) { $("status").textContent = "帯を送信できませんでした: " + e.message; }
      b.disabled = false; b.textContent = old;
    }));
  } catch (e) {
    area.innerHTML = "<p>取得できませんでした: " + esc(e.message) + "</p>";
    const pv = $("peerver");
    if (pv && pv.textContent === "確認中...") pv.textContent = "不明 (取得できませんでした)";
  }
}
function envControlHtml(e) {
  const ctl = e.control || { kind: "text" };
  const key = esc(e.key), val = esc(e.value);
  const secret = /TOKEN|PASSWORD|SECRET|WEBHOOK/.test(e.key);
  if (secret || ctl.kind === "text")
    return "<input type='" + (secret ? "password" : "text") + "' data-key='" + key + "' value='" + val + "'>";
  if (ctl.kind === "select") {
    let s = "<select data-key='" + key + "'>";
    for (const o of ctl.options)
      s += "<option value='" + esc(o) + "'" + (o === e.value ? " selected" : "") + ">" + esc(o) + "</option>";
    return s + "</select>";
  }
  if (ctl.kind === "range")
    return "<input type='range' min='" + ctl.min + "' max='" + ctl.max + "' value='" + val + "' oninput='this.nextElementSibling.value=this.value'> " +
           "<input type='number' min='" + ctl.min + "' max='" + ctl.max + "' data-key='" + key + "' value='" + val + "' oninput='this.previousElementSibling.value=this.value'>";
  if (ctl.kind === "number")
    return "<input type='number' min='" + ctl.min + "' max='" + ctl.max + "' data-key='" + key + "' value='" + val + "' style='width:100%'>";
  return "<input type='text' data-key='" + key + "' value='" + val + "'>";
}
async function loadEnv() {
  const area = $("envarea");
  try {
    const r = await api("/api/relay/env"); const j = await r.json();
    if (!r.ok) throw new Error(j.error || r.status);
    if (j.version) $("peerver").textContent = "v" + j.version;
    if (!j.available) { area.innerHTML = "<p>" + esc(j.reason || "利用できません") + "</p>"; return; }
    let t = "<div class='tblwrap'><table><tbody>";
    for (const e of (j.entries || [])) {
      const badge = e.diff ? " <span class='diffbadge'>HAと相違</span>" : "";
      const own = (e.own_value !== undefined) ? "<br><span class='note'>このサーバー: " + esc(e.own_value) + "</span>" : "";
      t += "<tr" + (e.diff ? " class='diff'" : "") + "><td class='envkey'>" + esc(e.key) + badge + own + "</td><td>" + envControlHtml(e) + "</td></tr>";
    }
    t += "</tbody></table></div><p class='note'>既存キーの値だけ編集できます (キーの追加はできません)。値はサーバーのログには出力されません。" +
      (j.compare_note ? " 色付きの行はこのサーバーの対応値と異なる項目です (" + esc(j.compare_note) + ")。" : "") + "</p>";
    area.innerHTML = t;
    const save = document.createElement("button");
    save.className = "btn btn-green"; save.textContent = "保存する";
    save.addEventListener("click", () => saveEnv(false));
    area.appendChild(save);
    area.appendChild(document.createTextNode(" "));
    const rs = document.createElement("button");
    rs.className = "btn"; rs.textContent = "保存して再起動";
    rs.addEventListener("click", async () => {
      if (!confirm("保存して連携先サーバーを再起動しますか")) return;
      await saveEnv(true);
    });
    area.appendChild(rs);
  } catch (e) {
    area.innerHTML = "<p>取得できませんでした: " + esc(e.message) + "</p>";
  }
}
async function saveEnv(restart) {
  const values = {};
  document.querySelectorAll("#envarea [data-key]").forEach(i => values[i.dataset.key] = i.value);
  $("envstatus").textContent = "保存中...";
  try {
    const r = await api("/api/relay/env", { values, restart });
    const j = await r.json();
    if (!r.ok) throw new Error(j.error || r.status);
    if (j.unknown) $("envstatus").textContent = j.detail || "応答が切れました。反映された可能性があります";
    else if (j.restart) $("envstatus").textContent = "保存しました。連携先が再起動中です。数秒待ってから確認してください";
    else $("envstatus").textContent = "保存しました。再起動で反映されます";
  } catch (e) { $("envstatus").textContent = "エラー: " + e.message; }
}
async function loadUpdate() {
  const area = $("uparea");
  area.innerHTML = `
<p class="note">配布zip (epd-feed-altare.zip 等) を選ぶと、連携先へ中継送信して
自己更新させます。.env は連携先でも上書きされません。更新後は自動で再起動します。</p>
<p><label class="btn btn-gray" style="cursor:pointer">zipファイルを選ぶ<input type="file" id="rzip" accept=".zip" style="display:none"></label>
<span id="rzipname" class="note"></span></p>
<p><button class="btn btn-green" id="rgo" disabled>連携先をアップデート</button></p>`;
  let zipData = null;
  $("rzip").addEventListener("change", e => {
    const f = e.target.files[0]; if (!f) return;
    const rd = new FileReader();
    rd.onload = () => { zipData = rd.result.split(",")[1]; $("rzipname").textContent = f.name; $("rgo").disabled = false; };
    rd.readAsDataURL(f);
  });
  $("rgo").addEventListener("click", async () => {
    if (!zipData) return;
    if (!confirm("連携先をアップデートして再起動しますか")) return;
    $("rgo").disabled = true;
    $("upstatus").textContent = "送信中... (分割送信のため、数十秒かかることがあります)";
    try {
      const r = await api("/api/relay/update", { data: zipData });
      const j = await r.json();
      if (!r.ok) throw new Error(j.error || r.status);
      const lines = [];
      if (j.detail) lines.push(j.detail);
      if (j.updated) lines.push("更新したファイル: " + (j.updated.length ? j.updated.join(", ") : "(なし)"));
      if (j.skipped && j.skipped.length) lines.push("スキップ: " + j.skipped.join(" / "));
      if (j.rejected && j.rejected.length) lines.push("拒否: " + j.rejected.join(" / "));
      if (j.backup) lines.push("バックアップ: " + j.backup);
      if (j.restart) lines.push("連携先が再起動します。数秒待ってから確認してください");
      $("upstatus").textContent = lines.join("\\n");
    } catch (e) {
      $("upstatus").textContent = "エラー: " + e.message;
      $("rgo").disabled = false;
    }
  });
}
async function loadSpool() {
  const area = $("spoolarea");
  try {
    const r = await api("/api/relay/spool"); const j = await r.json();
    if (!r.ok) throw new Error(j.error || r.status);
    const photos = j.photos || [];
    area.innerHTML = "";
    if (!photos.length) {
      area.innerHTML = "<p class='note'>スプールに写真がありません</p>";
      return;
    }
    const grid = document.createElement("div");
    grid.className = "grid";
    for (const p of photos) {
      const d = document.createElement("div");
      d.className = "ph";
      const ck = p.favorite
        ? "<input type='checkbox' disabled title='お気に入りは削除できません'>"
        : "<input type='checkbox' class='rspdel' value='" + esc(p.label) + "'>";
      d.innerHTML = (p.preview ? "<img src='" + BASE_PATH + "/api/relay/spool_preview/" + encodeURIComponent(p.preview) + "'>" : "")
        + "<div class='lb'>" + ck + " " + (p.favorite ? "★ " : "") + esc(p.label) + "<br>" + esc((p.panels || []).join(" / ")) + "</div>";
      grid.appendChild(d);
    }
    area.appendChild(grid);
    const note = document.createElement("p");
    note.className = "note";
    note.textContent = "削除しても配信済みの記録 (seen) は残るため、通常サイクルで同じ写真が再送されることはありません。お気に入り (★) の写真は削除できません。";
    area.appendChild(note);
    const del = document.createElement("button");
    del.className = "btn"; del.textContent = "選択した画像を削除";
    del.addEventListener("click", async () => {
      const labels = [...area.querySelectorAll(".rspdel:checked")].map(x => x.value);
      if (!labels.length) { $("spoolstatus").textContent = "削除する画像を選んでください"; return; }
      if (!confirm(labels.length + " 件を連携先のスプールから削除しますか")) return;
      try {
        const rr = await api("/api/relay/spool/delete", { labels });
        const jj = await rr.json();
        if (!rr.ok) throw new Error(jj.error || rr.status);
        $("spoolstatus").textContent = (jj.results || []).map(x => x.label + ": " + x.detail).join(" / ");
        loadSpool();
      } catch (e) { $("spoolstatus").textContent = "エラー: " + e.message; }
    });
    area.appendChild(del);
    area.appendChild(document.createTextNode(" "));
    const clr = document.createElement("button");
    clr.className = "btn"; clr.style.background = "#f44336"; clr.textContent = "スプールを初期化 (全削除)";
    clr.addEventListener("click", async () => {
      if (!confirm("連携先のスプールを初期化します。全ての写真 (お気に入りを除く) が削除されます。よろしいですか")) return;
      try {
        const rr = await api("/api/relay/spool/clear", {});
        const jj = await rr.json();
        if (!rr.ok) throw new Error(jj.error || rr.status);
        $("spoolstatus").textContent = (jj.deleted || 0) + " 件を削除しました" +
          ((jj.skipped && jj.skipped.length) ? " (お気に入りのため残したもの: " + jj.skipped.join(", ") + ")" : "");
        loadSpool();
      } catch (e) { $("spoolstatus").textContent = "エラー: " + e.message; }
    });
    area.appendChild(clr);
  } catch (e) {
    area.innerHTML = "<p>取得できませんでした: " + esc(e.message) + "</p>";
  }
}
const CFG_KINDS = [["settings", "調整設定"], ["presets", "プリセット"], ["ops", "運用設定"],
  ["device_albums", "デバイス別アルバム"], ["device_weather", "デバイス別 天気の地域"],
  ["band_devices", "デバイス別 帯表示"], ["messages", "メッセージボード"]];
function renderCfgSync() {
  const area = $("cfgsync");
  area.innerHTML = "";
  for (const [kind, label] of CFG_KINDS) {
    const row = document.createElement("div");
    row.className = "row";
    const lb = document.createElement("span");
    lb.style.minWidth = "180px"; lb.textContent = label;
    const b = document.createElement("button");
    b.className = "btn"; b.textContent = "連携先に適用";
    const st = document.createElement("span");
    st.className = "note"; st.id = "cfgst-" + kind;
    b.addEventListener("click", () => sendCfg(kind, b, st));
    row.appendChild(lb); row.appendChild(b); row.appendChild(st);
    area.appendChild(row);
  }
}
async function sendCfg(kind, btn, st) {
  btn.disabled = true; st.textContent = "送信中...";
  try {
    const r = await api("/api/relay/config", { kind });
    const j = await r.json();
    if (!r.ok) throw new Error(j.error || r.status);
    st.textContent = j.ok ? "適用しました" : ("適用できませんでした: " + (j.detail || ""));
  } catch (e) { st.textContent = "エラー: " + e.message; }
  btn.disabled = false;
}
$("cfgall").addEventListener("click", async () => {
  const btn = $("cfgall");
  btn.disabled = true;
  $("cfgstatus").textContent = "送信中...";
  try {
    const r = await api("/api/relay/config", { kind: "all" });
    const j = await r.json();
    if (!r.ok) throw new Error(j.error || r.status);
    for (const res of (j.results || [])) {
      const st = $("cfgst-" + res.kind);
      if (st) st.textContent = res.ok ? "適用しました" : ("適用できませんでした: " + (res.detail || ""));
    }
    $("cfgstatus").textContent = j.ok ? "すべての設定を連携先に適用しました"
      : "一部の設定が適用できませんでした (各行の表示を確認してください)";
  } catch (e) { $("cfgstatus").textContent = "エラー: " + e.message; }
  btn.disabled = false;
});
renderCfgSync();
loadHb(); loadEnv(); loadSpool(); loadUpdate();
</script></body></html>"""
    return html.replace("__PEER__", peer).replace("__INGRESS__", ingress) \
               .replace("__NAV__", NAV_SUB_HTML).replace("__VERSION__", "v" + bridge.VERSION).encode()


def devcfg_page(ui, ingress="") -> bytes:
    """端末設定の遠隔配信ページ (v1.29)。対象デバイスを選び、現在値
    (ハートビート報告) を初期表示して編集し「配信予約」する。端末は
    次のフィード取得のついでに設定を受け取り、適用結果 (版数・状態)
    が device_configs.json 経由でここへ戻る。Wi-Fi は対象外。"""
    html = """<!DOCTYPE html><html lang="ja"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>EPD 端末設定の遠隔配信</title><style>
body { font-family: sans-serif; padding: 20px; background: #f4f4f9; margin: 0; }
.card { background: white; padding: 15px; border-radius: 8px; box-shadow: 0 2px 5px rgba(0,0,0,0.1); margin-bottom: 20px; }
h2 { margin-top: 0; } h3 { margin: 14px 0 6px; }
.note { color: #555; font-size: 13px; }
label { display: block; font-size: 13px; color: #333; margin-top: 8px; }
input[type=text], input[type=number], select { width: 100%; padding: 7px; box-sizing: border-box; border: 1px solid #ccc; border-radius: 4px; font-size: 14px; }
.grid { display: grid; grid-template-columns: 1fr 1fr; gap: 0 16px; }
@media (max-width: 640px) { .grid { grid-template-columns: 1fr; } body { padding: 10px; } .card { padding: 10px; } }
button { padding: 9px 18px; border: none; border-radius: 4px; background: #2196F3; color: white; font-size: 15px; cursor: pointer; }
button:disabled { background: #aaa; }
.err { color: #c62828; } .warn { color: #ef6c00; } .ok { color: #2e7d32; }
table { border-collapse: collapse; font-size: 13px; }
td { padding: 2px 8px 2px 0; vertical-align: top; }
th { text-align: left; padding: 2px 8px 2px 0; }
.tblwrap { overflow-x: auto; }
#devtable tr.sel { background: #e3f2fd; }
#devtable tbody tr { cursor: pointer; }
</style></head><body>
<div class="card">
<h2>端末設定の遠隔配信</h2>
<p class="note">__NAV__</p>
<p class="note">pull型端末へ、サーバーから設定を配って変更します。
端末はフィードを取りに行くついでに新しい設定を受け取り、適用結果を報告します。
<b>Wi-Fi設定は対象外です。</b> 詳しくは<a href="settings-guide#g-devcfg" target="_blank" rel="noopener">設定ガイド</a>へ。</p>
<h3>端末一覧 (現在の設定状況)</h3>
<div class="tblwrap"><table id="devtable"></table></div>
<p class="note">行を選ぶと下のフォームの対象が切り替わります。チェックを付けた
端末には、「配信予約する」で同じ内容をまとめて予約できます (チェックが
無ければ選択中の1台だけ)。フォームの初期値は選択中の端末の現在値・
予約内容です。現在値はハートビート報告によるもので、報告の無い項目は
「(未報告)」になります。</p>
<label>対象デバイス
<select id="dev"></select></label>
<div id="cur" class="note" style="margin-top:8px;"></div>
<div id="resv" class="note" style="margin-top:4px;"></div>
<h3>フィード取得</h3>
<div class="grid">
<div><label>主フィードURL (plurl)<input type="text" id="f_plurl" placeholder="http://...:8766"></label></div>
<div><label>予備フィードURL (plurl2、空欄でクリア)<input type="text" id="f_plurl2" placeholder="http://...:8766"></label></div>
<div><label>第3フィードURL (plurl3、空欄でクリア)<input type="text" id="f_plurl3" placeholder="http://...:8766"></label></div>
<div><label>取得間隔 (分)<input type="number" id="f_pull_min" min="1" max="1440"></label></div>
<div><label>表示間隔 (分、スライドショー)<input type="number" id="f_rot_min" min="1" max="1440"></label></div>
</div>
<h3>ハートビート</h3>
<div class="grid">
<div><label>送信先URL<input type="text" id="f_hburl"></label></div>
<div><label>送信先URL 2 (空欄でクリア)<input type="text" id="f_hburl2"></label></div>
<div><label>送信先URL 3 (空欄でクリア)<input type="text" id="f_hburl3"></label></div>
<div><label>間隔 (分)<input type="number" id="f_hb_min" min="1" max="1440"></label></div>
</div>
<h3>ファーム自動更新</h3>
<div class="grid">
<div><label>自動更新<select id="f_ota_en"><option value="">変更しない</option><option value="1">ON</option><option value="0">OFF</option></select></label></div>
<div><label>レジストリURL<input type="text" id="f_ota_url"></label></div>
<div><label>レジストリURL 予備<input type="text" id="f_ota_url2"></label></div>
<div><label>レジストリURL 第3<input type="text" id="f_ota_url3"></label></div>
<div><label>確認間隔 (時間)<input type="number" id="f_ota_hours" min="1" max="168"></label></div>
</div>
<h3>夜間停止</h3>
<div class="grid">
<div><label>夜間停止<select id="f_night_en"><option value="">変更しない</option><option value="1">ON</option><option value="0">OFF</option></select></label></div>
<div><label>開始<input type="time" id="f_night_start"></label></div>
<div><label>終了<input type="time" id="f_night_end"></label></div>
</div>
<h3>写真プルの時間帯</h3>
<p class="note">ONにすると、指定した時間帯の外の定期プルは天気の帯と
お気に入りの同期だけになり、写真のダウンロードは時間帯内へ寄ります
(端末のメモリ断片化によるダウンロード失敗を減らすため)。手動の
「今すぐ取得」は時間帯に関係なく写真も取得します。</p>
<div class="grid">
<div><label>時間帯で分ける<select id="f_photo_en"><option value="">変更しない</option><option value="1">ON</option><option value="0">OFF</option></select></label></div>
<div><label>開始<input type="time" id="f_photo_start"></label></div>
<div><label>終了<input type="time" id="f_photo_end"></label></div>
<div><label>写真の取得間隔 (分)<input type="number" id="f_photo_min" min="1" max="1440"></label></div>
<div><label>1日あたりの新規上限 (件、0=無制限)<input type="number" id="f_day_max" min="0" max="50"></label></div>
<div><label>遠隔設定の確認間隔 (分)<input type="number" id="f_cfg_min" min="5" max="1440"></label></div>
</div>
<h3>ネットワーク</h3>
<div class="grid">
<div><label>宅外公開 (OFFで宅内からのみ端末Web UIへ接続可)<select id="f_wan_public"><option value="">変更しない</option><option value="1">ON (公開する)</option><option value="0">OFF (宅内のみ)</option></select></label></div>
</div>
<h3>帯の取得待ち</h3>
<p class="note">天気帯の再取得に失敗したとき、帯が取れるまで表示更新を
見送ります。その間に一時停止する機能と、上限に達したときの動作を選べます。</p>
<div class="grid">
<div><label>帯待ち中にフィード取得を停止<select id="f_band_wait_pause_feed"><option value="">変更しない</option><option value="1">ON (停止する)</option><option value="0">OFF (止めない)</option></select></label></div>
<div><label>帯待ち中にハートビートを停止<select id="f_band_wait_pause_hb"><option value="">変更しない</option><option value="1">ON (停止する)</option><option value="0">OFF (止めない)</option></select></label></div>
<div><label>帯待ち中に自動更新チェックを停止<select id="f_band_wait_pause_ota"><option value="">変更しない</option><option value="1">ON (停止する)</option><option value="0">OFF (止めない)</option></select></label></div>
<div><label>帯待ちの上限 (分)<input type="number" id="f_band_wait_cap_min" min="30" max="1440"></label></div>
<div><label>上限に達したとき<select id="f_band_wait_fallback"><option value="">変更しない</option><option value="0">そのままの予報で出す</option><option value="1">合成せずに出す (写真のみ)</option></select></label></div>
</div>
<h3>ステータスLED</h3>
<div class="grid">
<div><label>明るさ<select id="f_led_bright"><option value="">変更しない</option><option value="0">消灯</option><option value="1">極低</option><option value="2">低</option><option value="3">中</option><option value="4">高</option></select></label></div>
<div><label>夜間は消灯<select id="f_led_night_off"><option value="">変更しない</option><option value="1">ON (夜間消灯)</option><option value="0">OFF</option></select></label></div>
<div><label>状態別の色と点滅 (例 n:2:0,f:5:1,e:1:1,u:6:1)<input type="text" id="f_led_colors" placeholder="状態:色:モード (色 0=消灯 1=赤 2=緑 3=青 4=黄 5=シアン 6=マゼンタ 7=白 / モード 0=点灯 1=点滅 2=消灯)"></label></div>
<div><label>WebUIアクセスで点滅<select id="f_led_access"><option value="">変更しない</option><option value="1">ON</option><option value="0">OFF</option></select></label></div>
<div><label>アクセス点滅の色<select id="f_led_access_color"><option value="">変更しない</option><option value="0">消灯</option><option value="1">赤</option><option value="2">緑</option><option value="3">青</option><option value="4">黄</option><option value="5">シアン</option><option value="6">マゼンタ</option><option value="7">白</option></select></label></div>
</div>
<p class="note">空欄の項目は「変更しない」として配信されません (予備・第3の
フィードURLとハートビート送信先2・3は、空欄で「クリア」として含めるか確認します)。
LEDの状態は n=通常 / f=取得中 / e=エラー / u=更新中 です。</p>
<p><button id="reserve">配信予約する</button> <span id="msg"></span></p>
</div>
<script>
const BASE = "__INGRESS__";
function token() { return localStorage.getItem("epd_token") || ""; }
async function api(path, opts) {
  opts = opts || {};
  opts.headers = Object.assign({"X-API-Token": token()}, opts.headers || {});
  const r = await fetch(BASE + path, opts);
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.error || ("HTTP " + r.status));
  return j;
}
let devices = [];
function minsToTime(m) {
  if (m === undefined || m === null || m === "") return "";
  return String(Math.floor(m / 60)).padStart(2, "0") + ":" + String(m % 60).padStart(2, "0");
}
function timeToMins(v) {
  if (!v) return null;
  const p = v.split(":");
  return parseInt(p[0], 10) * 60 + parseInt(p[1], 10);
}
function fmtV(x) { return (x === undefined || x === null || x === "") ? "(未報告)" : escDev(x); }
function escDev(s) { return String(s).replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c])); }
function fmtBool(x) { return (x === undefined || x === null) ? "(未報告)" : (x ? "ON" : "OFF"); }
function fmtTs(ts) {
  if (!ts) return "(未報告)";
  return new Date(ts * 1000).toLocaleString("ja-JP", { timeZone: "Asia/Tokyo" });
}
function fmtMin(x) {
  if (x === undefined || x === null || x === "") return "(未報告)";
  return minsToTime(x) + " (" + escDev(x) + "分)";
}
function fillForm() {
  const sel = document.getElementById("dev");
  const d = devices.find(x => x.device_id === sel.value);
  const cur = (d && d.current) || {};
  const res = (d && d.reserved) || {};
  const cfg = res.config || {};
  const pick = (k, id) => {
    const el = document.getElementById(id);
    if (cfg[k] !== undefined) el.value = cfg[k];
    else if (cur[k] !== undefined) el.value = cur[k];
    else el.value = "";
  };
  pick("plurl", "f_plurl"); pick("plurl2", "f_plurl2"); pick("plurl3", "f_plurl3");
  pick("pull_min", "f_pull_min"); pick("rot_min", "f_rot_min");
  pick("photo_min", "f_photo_min"); pick("day_max", "f_day_max");
  pick("cfg_min", "f_cfg_min");
  pick("hburl", "f_hburl"); pick("hburl2", "f_hburl2"); pick("hburl3", "f_hburl3"); pick("hb_min", "f_hb_min");
  pick("ota_url", "f_ota_url"); pick("ota_url2", "f_ota_url2"); pick("ota_url3", "f_ota_url3"); pick("ota_hours", "f_ota_hours");
  pick("band_wait_cap_min", "f_band_wait_cap_min");
  document.getElementById("f_ota_en").value =
    cfg.ota_en !== undefined ? (cfg.ota_en ? "1" : "0") : "";
  document.getElementById("f_night_en").value =
    cfg.night_en !== undefined ? (cfg.night_en ? "1" : "0") : "";
  document.getElementById("f_photo_en").value =
    cfg.photo_en !== undefined ? (cfg.photo_en ? "1" : "0") : "";
  document.getElementById("f_wan_public").value =
    cfg.wan_public !== undefined ? (cfg.wan_public ? "1" : "0") : "";
  document.getElementById("f_band_wait_pause_feed").value =
    cfg.band_wait_pause_feed !== undefined ? (cfg.band_wait_pause_feed ? "1" : "0") : "";
  document.getElementById("f_band_wait_pause_hb").value =
    cfg.band_wait_pause_hb !== undefined ? (cfg.band_wait_pause_hb ? "1" : "0") : "";
  document.getElementById("f_band_wait_pause_ota").value =
    cfg.band_wait_pause_ota !== undefined ? (cfg.band_wait_pause_ota ? "1" : "0") : "";
  document.getElementById("f_band_wait_fallback").value =
    cfg.band_wait_fallback !== undefined ? String(cfg.band_wait_fallback) : "";
  document.getElementById("f_night_start").value =
    minsToTime(cfg.night_start !== undefined ? cfg.night_start : cur.night_start);
  document.getElementById("f_night_end").value =
    minsToTime(cfg.night_end !== undefined ? cfg.night_end : cur.night_end);
  document.getElementById("f_photo_start").value =
    minsToTime(cfg.photo_start !== undefined ? cfg.photo_start : cur.photo_start);
  document.getElementById("f_photo_end").value =
    minsToTime(cfg.photo_end !== undefined ? cfg.photo_end : cur.photo_end);
  document.getElementById("f_led_bright").value =
    cfg.led_bright !== undefined ? String(cfg.led_bright) : "";
  document.getElementById("f_led_night_off").value =
    cfg.led_night_off !== undefined ? (cfg.led_night_off ? "1" : "0") : "";
  document.getElementById("f_led_colors").value = cfg.led_colors || "";
  document.getElementById("f_led_access").value =
    cfg.led_access !== undefined ? (cfg.led_access ? "1" : "0") : "";
  document.getElementById("f_led_access_color").value =
    cfg.led_access_color !== undefined ? String(cfg.led_access_color) : "";
  for (const id of ["f_plurl2", "f_plurl3", "f_hburl2", "f_hburl3"]) {
    const el = document.getElementById(id);
    el.dataset.orig = el.value;
  }
  const rows = [];
  rows.push(["FW", escDev(cur.fw || "-")]);
  rows.push(["適用済み設定の版数", cur.cfg_version !== undefined ? escDev(cur.cfg_version) : "(未報告)"]);
  rows.push(["現在の主フィード", fmtV(cur.plurl)]);
  rows.push(["現在の予備フィード", fmtV(cur.plurl2)]);
  rows.push(["現在の第3フィード", fmtV(cur.plurl3)]);
  rows.push(["取得間隔", cur.pull_min !== undefined ? escDev(cur.pull_min) + " 分" : "(未報告)"]);
  rows.push(["表示間隔", cur.rot_min !== undefined ? escDev(cur.rot_min) + " 分" : "(未報告)"]);
  rows.push(["ハートビート送信先", fmtV(cur.hburl)]);
  rows.push(["ハートビート送信先 2", fmtV(cur.hburl2)]);
  rows.push(["ハートビート送信先 3", fmtV(cur.hburl3)]);
  rows.push(["ハートビート間隔", cur.hb_min !== undefined ? escDev(cur.hb_min) + " 分" : "(未報告)"]);
  rows.push(["ファーム自動更新", fmtBool(cur.ota_en)]);
  rows.push(["レジストリURL", fmtV(cur.ota_url)]);
  rows.push(["レジストリURL 予備", fmtV(cur.ota_url2)]);
  rows.push(["レジストリURL 第3", fmtV(cur.ota_url3)]);
  rows.push(["更新の確認間隔", cur.ota_hours !== undefined ? escDev(cur.ota_hours) + " 時間" : "(未報告)"]);
  rows.push(["夜間停止", fmtBool(cur.night_en)]);
  rows.push(["宅外公開", fmtBool(cur.wan_public)]);
  rows.push(["帯待ち フィード取得を停止", fmtBool(cur.band_wait_pause_feed)]);
  rows.push(["帯待ち ハートビートを停止", fmtBool(cur.band_wait_pause_hb)]);
  rows.push(["帯待ち 自動更新チェックを停止", fmtBool(cur.band_wait_pause_ota)]);
  rows.push(["帯待ちの上限", cur.band_wait_cap_min !== undefined ? escDev(cur.band_wait_cap_min) + " 分" : "(未報告)"]);
  rows.push(["帯待ち 上限到達時", cur.band_wait_fallback === undefined ? "(未報告)" : (cur.band_wait_fallback ? "合成せずに出す" : "そのままの予報で出す")]);
  rows.push(["夜間停止 開始", fmtMin(cur.night_start)]);
  rows.push(["夜間停止 終了", fmtMin(cur.night_end)]);
  rows.push(["写真プル 時間帯で分ける", fmtBool(cur.photo_en)]);
  rows.push(["写真プル 開始", fmtMin(cur.photo_start)]);
  rows.push(["写真プル 終了", fmtMin(cur.photo_end)]);
  rows.push(["写真プル 取得間隔", cur.photo_min !== undefined ? escDev(cur.photo_min) + " 分" : "(未報告)"]);
  rows.push(["写真プル 1日あたりの新規上限", cur.day_max !== undefined ? (cur.day_max === 0 ? "無制限" : escDev(cur.day_max) + " 件") : "(未報告)"]);
  rows.push(["遠隔設定の確認間隔", cur.cfg_min !== undefined ? escDev(cur.cfg_min) + " 分" : "(未報告)"]);
  rows.push(["LED 明るさ", fmtV(cur.led_bright)]);
  rows.push(["LED 夜間は消灯", fmtBool(cur.led_night_off)]);
  rows.push(["LED 状態別の色と点滅", fmtV(cur.led_colors)]);
  rows.push(["LED WebUIアクセスで点滅", fmtBool(cur.led_access)]);
  rows.push(["LED アクセス点滅の色", fmtV(cur.led_access_color)]);
  rows.push(["最終ハートビート", fmtTs(d && d.last_heartbeat)]);
  rows.push(["最終フィード接触", fmtTs(d && d.last_feed)]);
  document.getElementById("cur").innerHTML =
    "<table>" + rows.map(r => "<tr><td>" + r[0] + "</td><td>" + r[1] + "</td></tr>").join("") + "</table>";
  markSelectedRow();
  let rv = "";
  if (res.version) {
    rv = "予約済み: v" + res.version;
    if (res.applied_version) {
      rv += " / 端末の報告: v" + res.applied_version + " " +
            (res.applied_status || "") +
            (res.applied_detail ? " (" + res.applied_detail + ")" : "");
    } else {
      rv += " / 端末はまだ受け取っていません";
    }
  }
  document.getElementById("resv").textContent = rv;
}
function reservedText(d) {
  const res = (d && d.reserved) || {};
  if (!res.version) return "—";
  if (res.applied_version && res.applied_version >= res.version)
    return "v" + res.version + " 適用済み";
  if (res.applied_version)
    return "v" + res.version + " 予約 (端末は v" + res.applied_version + " を報告)";
  return "v" + res.version + " 予約 (未受信)";
}
function renderTable() {
  const t = document.getElementById("devtable");
  const esc = s => String(s === undefined || s === null ? "" : s).replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
  let h = "<thead><tr><th>一括</th><th>端末名</th><th>デバイスID</th><th>FW</th>" +
          "<th>適用済み設定版数</th><th>予約状況</th><th>主フィード</th><th>最終ハートビート</th></tr></thead><tbody>";
  for (const d of devices) {
    const cur = d.current || {};
    h += "<tr data-did='" + esc(d.device_id) + "'>" +
      "<td><input type='checkbox' class='bulkchk' value='" + esc(d.device_id) + "'></td>" +
      "<td>" + esc(d.label) + "</td><td>" + esc(d.device_id) + "</td>" +
      "<td>" + esc(cur.fw || "-") + "</td>" +
      "<td>" + (cur.cfg_version !== undefined ? cur.cfg_version : "(未報告)") + "</td>" +
      "<td>" + esc(reservedText(d)) + "</td>" +
      "<td>" + esc(cur.plurl || "(未報告)") + "</td>" +
      "<td>" + esc(fmtTs(d.last_heartbeat)) + "</td></tr>";
  }
  t.innerHTML = h + "</tbody>";
  for (const tr of t.querySelectorAll("tbody tr")) {
    tr.addEventListener("click", ev => {
      if (ev.target && ev.target.classList.contains("bulkchk")) return;
      const sel = document.getElementById("dev");
      sel.value = tr.dataset.did;
      fillForm();
    });
  }
  markSelectedRow();
}
function markSelectedRow() {
  const sel = document.getElementById("dev");
  const t = document.getElementById("devtable");
  if (!sel || !t) return;
  for (const tr of t.querySelectorAll("tbody tr"))
    tr.classList.toggle("sel", tr.dataset.did === sel.value);
}
async function load() {
  const j = await api("/api/devcfg");
  devices = j.devices || [];
  const sel = document.getElementById("dev");
  sel.innerHTML = "";
  if (!devices.length) {
    sel.innerHTML = "<option value=''>対象デバイスがありません</option>";
    document.getElementById("reserve").disabled = true;
    renderTable();
    return;
  }
  for (const d of devices) {
    const o = document.createElement("option");
    o.value = d.device_id;
    o.textContent = d.label + " (" + d.device_id + ")";
    sel.appendChild(o);
  }
  renderTable();
  fillForm();
}
document.getElementById("dev").addEventListener("change", fillForm);
document.getElementById("reserve").addEventListener("click", async () => {
  const msg = document.getElementById("msg");
  const device_id = document.getElementById("dev").value;
  if (!device_id) return;
  const v = id => document.getElementById(id).value.trim();
  const cfg = {};
  const strKeys = [["f_plurl", "plurl"], ["f_hburl", "hburl"], ["f_ota_url", "ota_url"], ["f_ota_url2", "ota_url2"], ["f_ota_url3", "ota_url3"], ["f_led_colors", "led_colors"]];
  for (const [id, k] of strKeys) { if (v(id)) cfg[k] = v(id); }
  for (const [id, k] of [["f_plurl2", "plurl2"], ["f_plurl3", "plurl3"], ["f_hburl2", "hburl2"], ["f_hburl3", "hburl3"]]) {
    const el = document.getElementById(id);
    if (v(id)) cfg[k] = v(id);
    else if (el.dataset.orig) {
      if (confirm(k + " を空 (クリア) で配信しますか")) cfg[k] = "";
    }
  }
  for (const [id, k] of [["f_pull_min", "pull_min"], ["f_rot_min", "rot_min"], ["f_hb_min", "hb_min"], ["f_ota_hours", "ota_hours"], ["f_band_wait_cap_min", "band_wait_cap_min"], ["f_photo_min", "photo_min"], ["f_day_max", "day_max"], ["f_cfg_min", "cfg_min"]]) {
    if (v(id)) cfg[k] = parseInt(v(id), 10);
  }
  for (const [id, k] of [["f_ota_en", "ota_en"], ["f_night_en", "night_en"], ["f_photo_en", "photo_en"], ["f_led_night_off", "led_night_off"], ["f_led_access", "led_access"], ["f_wan_public", "wan_public"], ["f_band_wait_pause_feed", "band_wait_pause_feed"], ["f_band_wait_pause_hb", "band_wait_pause_hb"], ["f_band_wait_pause_ota", "band_wait_pause_ota"]]) {
    if (v(id) !== "") cfg[k] = v(id) === "1";
  }
  if (v("f_led_bright") !== "") cfg.led_bright = parseInt(v("f_led_bright"), 10);
  if (v("f_led_access_color") !== "") cfg.led_access_color = parseInt(v("f_led_access_color"), 10);
  if (v("f_band_wait_fallback") !== "") cfg.band_wait_fallback = parseInt(v("f_band_wait_fallback"), 10);
  const ns = timeToMins(v("f_night_start")), ne = timeToMins(v("f_night_end"));
  const d = devices.find(x => x.device_id === device_id);
  const res = (d && d.reserved) || {};
  const curNs = res.config && res.config.night_start !== undefined ? res.config.night_start : (d && d.current ? d.current.night_start : undefined);
  const curNe = res.config && res.config.night_end !== undefined ? res.config.night_end : (d && d.current ? d.current.night_end : undefined);
  if (ns !== null && ns !== curNs) cfg.night_start = ns;
  if (ne !== null && ne !== curNe) cfg.night_end = ne;
  const ps = timeToMins(v("f_photo_start")), pe = timeToMins(v("f_photo_end"));
  const curPs = res.config && res.config.photo_start !== undefined ? res.config.photo_start : (d && d.current ? d.current.photo_start : undefined);
  const curPe = res.config && res.config.photo_end !== undefined ? res.config.photo_end : (d && d.current ? d.current.photo_end : undefined);
  if (ps !== null && ps !== curPs) cfg.photo_start = ps;
  if (pe !== null && pe !== curPe) cfg.photo_end = pe;
  if (!Object.keys(cfg).length) {
    msg.innerHTML = "<span class='err'>変更する項目がありません</span>";
    return;
  }
  // 一括適用 (v1.32、⑥): 一覧でチェックした端末すべてに同じ内容を
  // 予約する。チェックが無ければ選択中の1台だけ。検証はサーバー側
  // (端末ごとの現在値と照合) をそのまま使い、結果は端末ごとに表示
  const checked = Array.from(document.querySelectorAll(".bulkchk:checked")).map(c => c.value);
  const targets = checked.length ? checked : [device_id];
  const btn = document.getElementById("reserve");
  btn.disabled = true;
  msg.textContent = "予約中... (フィードURLの事前チェックをしています)";
  const lines = [];
  for (const tid of targets) {
    const td = devices.find(x => x.device_id === tid);
    const tname = (td ? td.label : tid) + " (" + tid + ")";
    try {
      const j = await api("/api/devcfg/reserve", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({device_id: tid, config: cfg})});
      let s = tname + ": <span class='ok'>v" + j.version + " で予約しました</span>";
      for (const w of (j.warnings || [])) s += " <span class='warn'>" + w + "</span>";
      lines.push(s);
    } catch (e) {
      lines.push(tname + ": <span class='err'>失敗: " + e.message + "</span>");
    }
  }
  lines.push("<span class='note'>端末が次にフィードへ取りに行くときに適用されます。</span>");
  msg.innerHTML = lines.join("<br>");
  await load();
  document.getElementById("dev").value = device_id;
  fillForm();
  btn.disabled = false;
});
load().catch(e => {
  document.getElementById("msg").innerHTML =
    "<span class='err'>読み込みに失敗しました: " + e.message + "</span>";
});
</script>
</div>
</body></html>"""
    return html.replace("__INGRESS__", ingress) \
               .replace("__NAV__", NAV_SUB_HTML).replace("__VERSION__", "v" + bridge.VERSION).encode()


_WXSTYLE_PREVIEW_CACHE = None

# v1.72.4: メモリ復元 (/api/mem/import) 専用ゲート。本文の読み込みと
# JSON 解析から1件に制限し、大きな復元が重なってもメモリ圧迫が
# 積み上がらないようにする (bridge 側の書き込みロックとは別)。
_MEM_IMPORT_GATE = threading.Semaphore(1)


def _wxstyle_previews_html() -> str:
    """天気スタイル 5 種の見本画像 (v1.59)。サンプルの予報データで
    実際の帯レンダラ (bridge.render_weather_strip) を通して描き、
    data URI で返す。プロセス内で 1 回だけ生成して使い回す。"""
    global _WXSTYLE_PREVIEW_CACHE
    if _WXSTYLE_PREVIEW_CACHE is not None:
        return _WXSTYLE_PREVIEW_CACHE
    import base64 as _b64
    import datetime as _dt
    import io as _io

    def day(off, code, kam, kpm, text, tmax, tmin, pop):
        d = {"date": (_dt.date.today()
                      + _dt.timedelta(days=off)).isoformat(),
             "code": code, "kind_am": kam, "kind_pm": kpm,
             "text": text, "tmax": tmax, "tmin": tmin, "pop": pop,
             "tam": tmax, "tpm": tmax - 1, "tamin": tmin + 2,
             "tpmin": tmin, "hours": []}
        for h in range(24):
            frac = max(0.0, 1.0 - abs(13 - h) / 9.0)
            d["hours"].append({
                "h": h, "kind": kam if h < 12 else kpm,
                "night": h < 6 or h >= 18,
                "temp": int(round(tmin + (tmax - tmin) * frac))})
        return d

    _all = [
        day(0, 0, "sun", "sun", "晴れ", 17, 6, 0),
        day(1, 61, "cloud", "rain", "曇りのち雨", 14, 5, 80),
        day(2, 0, "sun", "sun", "晴れ", 18, 7, 0),
        day(3, 95, "thunder", "rain", "雷雨のち雨", 15, 8, 60),
        day(4, 45, "fog", "cloud", "霧のち曇り", 12, 4, 20),
        day(5, 71, "snow", "snow", "雪", 2, -3, 70),
        day(6, 3, "cloud", "sun_cloud", "曇り時々晴れ", 13, 5, 30),
    ]
    # 本番の予報データと同じ形: days は 2 日分、7 日分は week に分ける
    wx = {"days": _all[:2],
          "week": [{"date": d["date"], "code": d["code"],
                    "kind": bridge.weather_icon_kind(d["code"]),
                    "tmax": d["tmax"], "tmin": d["tmin"]}
                   for d in _all]}
    styles = [
        ("arrow", "今日明日",
         "GAS 側の帯と同じ形式です。今日と明日の 2 日分を、合成アイコン・曜日付きの日付・℃付きの最高/最低気温・降水確率で並べます"),
        ("ampm", "午前・午後",
         "今からの 12 時間 × 2 枠を、AM/PM のアイコンと気温で並べます"),
        ("hourly", "1時間ごと",
         "現在時刻から数時間分を、時刻とアイコンと気温で並べます (夜の晴れは月)"),
        ("weekly", "1週間",
         "7 日分を曜日・アイコン・最高/最低気温のセルで並べます"),
    ]
    parts = []
    for key, name, desc in styles:
        try:
            adj = dict(DEFAULT_PARAMS)
            adj["weather_style"] = key
            adj["weather_styles"] = [key]
            img = bridge.render_weather_strip("gdep073e01", adj, wx,
                                              height=72, width=480)
            buf = _io.BytesIO()
            img.save(buf, format="PNG")
            uri = ("data:image/png;base64,"
                   + _b64.b64encode(buf.getvalue()).decode("ascii"))
            parts.append(
                f'<div style="margin:10px 0"><b>{name}</b>'
                f'<span class="note"> — {desc}</span><br>'
                f'<img src="{uri}" width="480" height="72" alt="{name}" '
                'style="max-width:100%;height:auto;border:1px solid #999;'
                'background:#fff"></div>')
        except Exception:
            parts.append(f'<div style="margin:10px 0"><b>{name}</b>'
                         f'<span class="note"> — {desc}'
                         ' (見本画像を生成できませんでした)</span></div>')
    _WXSTYLE_PREVIEW_CACHE = "".join(parts)
    return _WXSTYLE_PREVIEW_CACHE


def settings_guide_page(ui, ingress="") -> bytes:
    """設定項目の説明ページ (v1.32、⑨)。実装後の実挙動に合わせた
    静的な解説。項目ごとに「効き方・範囲 (全体/端末別)・注意点」を
    簡潔に書く。"""
    html = """<!DOCTYPE html><html lang="ja"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>EPD 設定項目の説明</title><style>
body { font-family: sans-serif; padding: 20px; background: #f4f4f9; margin: 0; }
.card { background: white; padding: 15px; border-radius: 8px; box-shadow: 0 2px 5px rgba(0,0,0,0.1); margin-bottom: 20px; }
h2 { margin-top: 0; } h3 { margin: 14px 0 6px; }
.note { color: #555; font-size: 13px; }
table { border-collapse: collapse; font-size: 13px; }
td, th { padding: 3px 10px 3px 0; vertical-align: top; text-align: left; }
@media (max-width: 640px) { body { padding: 10px; } .card { padding: 10px; } td, th { padding: 3px 6px 3px 0; } }
</style></head><body>
<div class="card">
<h2>設定項目の説明</h2>
<p class="note">__NAV__</p>
<p class="note">設定は大きく「全体設定」(すべての端末に効く) と「デバイス別設定」
(端末ごとに全体設定を上書きする) に分かれます。デバイス別で設定した項目は
その端末にだけ効き、設定していない項目は全体設定に従います。</p>

<h3 id="g-adjust">変換調整 (全体)</h3>
<table>
<tr><th>項目</th><th>効き方・注意点</th></tr>
<tr id="g-auto"><td>自動調整</td><td>ON の間、写真ごとに最適なディザ方式と調整値が自動で選ばれ、手動指定より優先されます。実際に効いている値はプレビューの下に「自動調整の採用値」として表示されます。</td></tr>
<tr><td>自動の対象項目</td><td>ON の項目は自動の値が使われ、その項目の手動スライダーは画面から隠れます (隠れている間も値は保持され、保存対象のままです)。OFF に戻すと手動指定の値が使われ、スライダーが再表示されます。</td></tr>
<tr><td>明るさの加減 / 自動調整の強さ</td><td>自動調整への補正です。自動調整 OFF の間は画面から隠れます。「明るさの加減」は「明るさ」が対象項目 ON のときだけ効くため、OFF のときは隠れます。</td></tr>
<tr><td>ディザ方式・強さ・明るさ・コントラスト・彩度・ガンマ</td><td>手動指定の変換値です。自動調整で対象 ON の項目は自動値で上書きされます。デバイス別の「明るさ」は、この明るさをその端末用に置き換えます (自動調整で明るさが対象 ON のときは自動値が優先され、端末別の明るさは効きません)。</td></tr>
<tr id="g-fit"><td>はめ込み</td><td>写真の余白の扱い (ぼかし背景 / 白背景フィット / 切り抜き)。端末ごとにデバイス別 表示設定でも変えられます。</td></tr>
<tr><td>既定に保存 / お気に入り</td><td>「既定に保存」すると自動取得の変換にも反映され、送信済みの写真も変換し直されます。お気に入りは画面への呼び出し専用で、既定は書き換わりません。</td></tr>
<tr><td>再変換ボタン</td><td>プレビューのボタンです。表示中の写真そのものを現在の設定で変換し直します (ランダム選択中でも写真は変わりません)。</td></tr>
</table>

<h3 id="g-band">撮影日・天気帯の設定 (全体)</h3>
<table>
<tr><th>項目</th><th>効き方・注意点</th></tr>
<tr id="g-date"><td>撮影日を表示 / サイズ / 色</td><td>撮影日は変換時に画像へ焼き込まれます。サイズはデバイス別でも変えられます。</td></tr>
<tr id="g-place"><td>撮影場所を表示</td><td>EXIF の GPS から逆引きした地名を撮影日の下に重ねます (GPS の無い写真では何も出ません)。</td></tr>
<tr id="g-weather"><td>天気予報を表示 / 帯の位置・背景</td><td>予報は画面端の帯に表示され、帯そのものは端末側で写真に合成されます。位置と背景はデバイス別でも変えられます。予報の地域は住所でも指定できます: 住所を入力して「検索」を押すと候補 (地名と緯度経度) が出るので選び、「取得を確認」を押すと保存前に実際に予報が取得できるか (地名・座標・今日と明日の予報の要約) を確かめられます。確認できたら通常どおり保存してください。住所検索で見つからない場合は緯度経度を直接入力できます。デバイス別の地域 (デバイス別 天気の地域) も同じ手順です。</td></tr>
<tr id="g-wxstyle"><td>天気の表示 (スタイル)</td><td>帯の見た目です。複数選ぶと帯の更新ごとに順番に切り替わります。デバイス別では1つだけ指定できます。__WXSTYLE_PREVIEWS__</td></tr>
<tr id="g-band-size"><td>帯のサイズ / 予報の有効期限</td><td>サイズを変えると写真が一度だけ全件作り直し・送り直しになります。有効期限は帯ファイルの再送間隔にも連動し、端末はその値で鮮度を判定します。サイズはデバイス別でも変えられます。</td></tr>
<tr id="g-overlay"><td>帯を写真に重ねる</td><td>OFF (既定) では帯の土台を予約し、写真は帯を除いた領域の中央に配置されます (上下の余白は均等)。ON では写真を全面に表示し、帯が写真の端に重なります。切り替えると写真が一度だけ全件作り直し・送り直しになります。</td></tr>
<tr id="g-msg"><td>メッセージボード</td><td>ON の間、表示期間中のメッセージが天気の代わりに帯へ表示されます。対象端末はメッセージごとに選べます。</td></tr>
</table>

<h3 id="g-ops">運用設定 (全体)</h3>
<table>
<tr><th>項目</th><th>効き方・注意点</th></tr>
<tr id="g-ops-cycle"><td>配信間隔 / 1サイクルの上限 / 最新・ランダムの件数</td><td>自動取得の周期と、1回に処理する写真の内訳です。変更は次のサイクルから再起動なしで反映されます。</td></tr>
<tr id="g-ops-mode"><td>写真の選び方 (mode)</td><td>新しい写真を優先するか、混ぜて選ぶかです。</td></tr>
<tr id="g-ops-delivery"><td>配信方式 (delivery_mode)</td><td>Push (サーバーから送信) / Pull (端末が取得) / 両方の切り替えです。</td></tr>
<tr id="g-ops-orient"><td>向き / 写真の向き (aspect) / はめ込み (fit)</td><td>変換の基本値です。運用設定で指定すると、プレビュー画面の選択より優先されます。向き・写真の向き・はめ込みはデバイス別でも変えられます。</td></tr>
<tr id="g-ops-rotate"><td>縦の回転方向 (portrait_rotate)</td><td>縦設置のときの回転方向です。デバイス別でも変えられます。</td></tr>
<tr id="g-ops-alert"><td>アラート系</td><td>配信失敗が続いたときの通知先と回数です。サーバー側の監視のための設定で、端末別にはできません。</td></tr>
</table>
<p class="note">運用設定の各項目は「未設定に戻す」と基本値 (アドオン設定 / .env の値) に戻ります。</p>

<h3 id="g-device">デバイス別設定 (端末ごと)</h3>
<table>
<tr><th>項目</th><th>効き方・注意点</th></tr>
<tr id="g-reg"><td>デバイス登録</td><td>Push 送信先と Pull 端末の登録です。Push の登録にデバイスID を入れると、同じ物理端末のプル側と1台にまとまります (ハートビートの IP 照合で自動的にまとまる場合もあります)。デバイス別設定の一覧は、この一本化された端末ごとに表示されます。</td></tr>
<tr><td>デバイス別アルバム</td><td>端末専用のアルバム (URL またはフォルダパス、複数行で複数指定) です。表示設定のアルバムURL が設定されている端末では、そちらが優先されます。</td></tr>
<tr><td>デバイス別 天気の地域</td><td>端末の設置場所 (住所) です。その地域の予報が帯に表示されます。空欄で全体設定の地域に戻ります。</td></tr>
<tr><td>デバイス別 帯表示</td><td>端末ごとに帯の表示 ON/OFF を選べます。OFF の端末には帯ファイルが送られなくなります。</td></tr>
<tr><td>デバイス別 表示設定</td><td>設置の向き・縦の回転方向・写真の向き・はめ込み・帯の位置/背景/スタイル/サイズ・撮影日スタンプの表示とサイズ・明るさ・アルバムURL を端末ごとに上書きします。「全体に従う」にした項目は全体設定の値が使われます。プル型の端末では、上書きのある端末向けに別の変換ファイル (変種) が作られます。プレビューは全体設定の見え方のままです。</td></tr>
</table>

<h3 id="g-devcfg">端末設定の遠隔配信 (端末側の設定をサーバーから変更)</h3>
<table>
<tr><th>項目</th><th>効き方・注意点</th></tr>
<tr><td>対象</td><td>プル型端末の、フィードURL・取得/表示間隔・ハートビート・ファーム自動更新・夜間停止・ステータスLED・宅外公開・帯の取得待ちです。<b>Wi-Fi 設定は対象外</b>です。</td></tr>
<tr><td>帯の取得待ち</td><td>天気帯の再取得に失敗したとき、端末は帯が取れるまで表示更新を見送ります (再取得は5分おき)。その間に一時停止する機能 (フィード取得 / ハートビート / ファーム自動更新チェック) を項目ごとに選べます。見送りの上限 (30〜1440分) に達したら、「そのままの予報で出す」(保持している帯を合成。帯が一度も無い場合は帯なし) か「合成せずに出す」(写真のみ) のどちらかで1回表示して通常周期に戻ります。端末側の既定値は、フィード取得を停止する / ハートビートは止めない / 自動更新チェックを停止する / 上限180分 / そのままの予報で出す、です。</td></tr>
<tr><td>流れ</td><td>「配信予約」すると、端末が次にフィードを取りに行くときに設定を受け取ります。フィードURLの変更は端末側で接続テストに成功したときだけ切り替わり、切り替え後に取得が続かなければ前の URL へ自動で戻ります。主・予備の両方を同時に変える予約はできません。</td></tr>
<tr><td>一括適用</td><td>端末一覧でチェックした端末すべてに、同じフォーム内容で予約できます。検証は端末ごとの現在値と照らして行われ、結果は端末ごとに表示されます。</td></tr>
<tr><td>現在の設定状況</td><td>端末一覧と現在値表は、端末のハートビート報告に基づきます。項目によっては報告されない場合があり、報告の無い項目は「(未報告)」と表示されます。</td></tr>
</table>

<h3>端末側のサーバー設定</h3>
<p class="note">端末の WebUI の「サーバー設定」からも、その端末のデバイス別 表示設定
(向き・帯・スタンプ・明るさ・アルバムURL など) を変更できます。変更は
ハートビートでサーバーへ送られ、サーバーのデバイス別 表示設定に反映されます。
サーバー側で変更した場合は、ハートビートの応答と遠隔設定の配信で端末へ戻り、
端末の表示と食い違わないようにします。両側で変更が競合した場合は、
版数 (rev) が大きい方、つまり後に変更した方が正になります。画面の
「出所」は最後にどちらで変更されたかを示します。アルバムURL は
http / https で始まるものだけが受理されます。</p>

<h3>全体と端末別の優先関係</h3>
<p class="note">デバイス別設定 &gt; 全体設定、の順に優先されます。アルバムは
「表示設定のアルバムURL &gt; デバイス別アルバム &gt; 全体のアルバム」の順です。
帯については「デバイス別 帯表示 (ON/OFF)」「デバイス別 天気の地域」
「表示設定の帯の見た目」がそれぞれ独立に全体設定を上書きします。
運用設定の向きはプレビュー画面の向き選択より優先されますが、
デバイス別 表示設定の向きはさらにそれより優先されます。</p>
</div>
</body></html>"""
    return html.replace("__NAV__", NAV_SUB_HTML).replace("__VERSION__", "v" + bridge.VERSION) \
               .replace("__WXSTYLE_PREVIEWS__", _wxstyle_previews_html()).encode()


def setup_check_page(ui, ingress="") -> bytes:
    """初期設定チェックページ (v1.45、サーバー側で描画する)。

    ui.setup_check() の診断結果を OK / 注意 / NG / ― で一覧表示する。
    """
    import html as _html
    badges = {
        "ok": '<span class="badge b-ok">OK</span>',
        "warn": '<span class="badge b-warn">注意</span>',
        "ng": '<span class="badge b-ng">NG</span>',
        "info": '<span class="badge b-info">―</span>',
    }
    parts = ["""<!DOCTYPE html><html lang="ja"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>EPD 初期設定チェック</title><style>
body{font-family:sans-serif;padding:20px;max-width:1000px;margin:auto}
table{border-collapse:collapse;width:100%;margin:6px 0 22px}
th,td{border:1px solid #ccc;padding:6px 8px;font-size:14px;text-align:left;vertical-align:top}
.badge{border-radius:8px;padding:1px 8px;font-size:12px;color:#fff;white-space:nowrap}
.b-ok{background:#43a047}.b-warn{background:#e6a817}.b-ng{background:#e53935}.b-info{background:#999}
.note{color:#666;font-size:13px}
.tblwrap{overflow-x:auto}
</style></head><body>
<h2>初期設定チェック</h2>
<p class="note">__NAV__</p>
<p class="note">主要な設定が揃っているかをこのサーバーの状態だけで
診断します。「注意」は任意・未実行の項目、「―」は対象外の項目です。</p>
"""]
    try:
        rows = ui.setup_check()
    except Exception as e:
        rows = [{"label": "診断", "status": "ng",
                 "detail": f"診断に失敗しました: {str(e)[:100]}"}]
    parts.append("<div class='tblwrap'><table><tr><th>項目</th>"
                 "<th>状態</th><th>詳細</th></tr>")
    for row in rows:
        parts.append(
            f"<tr><td>{_html.escape(str(row.get('label', '')))}</td>"
            f"<td>{badges.get(row.get('status'), '')}</td>"
            f"<td>{_html.escape(str(row.get('detail', '')))}</td></tr>")
    parts.append("</table></div></body></html>")
    html = "".join(parts)
    return html.replace("__NAV__", NAV_SUB_HTML) \
        .replace("__VERSION__", "v" + bridge.VERSION).encode()


def history_page(ui, ingress="") -> bytes:
    """端末との通信履歴ページ (v1.44、v1.46 で他ページと体裁を統一し
    端末ごとに折りたたみ式にした、v1.48 でハートビート画面を統合)。

    comms.json の記録を端末ごとに時系列 (新しい順) で表示する。
    郵便受けモードでは連携先 (HA) の記録も出典つきで混ぜる。
    見出し行に端末名・件数・最新イベントを出し、開閉できる。
    v1.48: 旧 /heartbeats 画面の内容を移設した。各端末セクションの
    先頭に最新のハートビート要約 (状態・最終受信・FW・RSSI・稼働
    時間・表示中・保存枚数・送信元IP) と操作ボタン (今すぐ配信 /
    帯を送る / ログ / 記録を消す) を置き、下段には連携先のハート
    ビート一覧を出す。端末ログ閲覧 (色分け表示つき) もここから行う。
    /heartbeats の URL はこのページへのリダイレクトになった。"""
    import html as _html
    from datetime import datetime, timedelta, timezone
    jst = timezone(timedelta(hours=9))
    now = time.time()
    kind_labels = {
        "heartbeat": "ハートビート", "push": "Push送信",
        "pull": "プル取得", "pull_ack": "プル表示ack",
        "band": "帯送信", "peer_op": "連携操作", "peer": "連携状態",
        "seen_reset": "配信済みリセット",
        "gas_put": "GASへアップロード", "gas_del": "GASから削除",
        "gas": "GASミラー",
    }
    view = ui.comms_view()
    devices = view.get("devices") or {}

    # --- 最新ハートビート (旧 /heartbeats 画面から移設) ---
    try:
        hbs = ui.heartbeat_list() or {}
    except Exception:
        hbs = {}
    hb_by_disp = {}
    if hbs:
        try:
            groups = ui._device_groups(
                extra_keys=list(devices) + list(hbs))
        except Exception:
            groups = []
        for g in groups:
            did = next((a for a in g["aliases"]
                        if str(a).startswith("epd-")), "")
            label = g["label"]
            disp = (f"{label} ({did})"
                    if did and did != label else label)
            cands = [(n, hbs[n]) for n in g["aliases"] if n in hbs]
            if cands:
                name, rec = max(
                    cands, key=lambda t: float(
                        (t[1] or {}).get("received_at") or 0))
                hb_by_disp[disp] = (name, rec)

    def ago(sec):
        sec = max(0, int(sec))
        if sec < 90:
            return f"{sec} 秒前"
        if sec < 5400:
            return f"{sec // 60} 分前"
        if sec < 172800:
            return f"{sec // 3600} 時間 {sec % 3600 // 60} 分前"
        return f"{sec // 86400} 日前"

    def hb_summary_html(name, e):
        d = e.get("data") or {}
        at = float(e.get("received_at") or 0)
        stale = (now - at) > AdjustUI.HB_STALE_SEC if at else True
        when = (datetime.fromtimestamp(at, jst)
                .strftime("%Y-%m-%d %H:%M:%S") if at else "-")
        up = d.get("uptime_s")
        up_s = (f"{int(up) // 86400}日{int(up) % 86400 // 3600}時間"
                if isinstance(up, (int, float)) else "-")
        badge = ('<span class="badge b-ng">途絶</span>' if stale
                 else '<span class="badge b-ok">受信中</span>')
        fw_s = _html.escape(str(d.get('fw', '-')))
        if d.get("ota_active"):
            try:
                pct = int(d.get("ota_progress") or 0)
            except Exception:
                pct = 0
            fw_s += f" <span class='badge b-upd'>更新中 {pct}%</span>"
        btns = ""
        try:
            entry = ui.push_entry_for(d)
        except Exception:
            entry = None
        if entry:
            btns += (f"<button class='pushbtn' "
                     f"data-entry='{_html.escape(entry, quote=True)}'>"
                     f"今すぐ配信</button> "
                     f"<button class='bandbtn' "
                     f"data-entry='{_html.escape(entry, quote=True)}'>"
                     f"帯を送る</button> ")
        devid = str(d.get("device_id") or "")
        if _valid_devlog_device_id(devid):
            btns += (f"<button class='logbtn' "
                     f"data-devid='{_html.escape(devid, quote=True)}'>"
                     f"ログ</button> ")
        # v1.68: 未登録の端末には「端末として登録」を出す (Pull として
        # デバイス登録へ追加する。パネルは既定の GDEP073E01 で登録し、
        # メイン画面のデバイス登録で変更できる)
        if devid:
            try:
                registered = any(
                    (devid and r.get("device_id") == devid)
                    or r.get("name") == name
                    for r in ui.devices_reg_load())
            except Exception:
                registered = False
            if not registered:
                btns += (f"<button class='regbtn' "
                         f"data-name='{_html.escape(str(name), quote=True)}' "
                         f"data-devid='{_html.escape(devid, quote=True)}'>"
                         f"端末として登録</button> ")
        btns += (f"<button class='hbdelbtn' "
                 f"data-name='{_html.escape(str(name), quote=True)}'>"
                 f"記録を消す</button>")
        ip6 = str(d.get('ipv6', '') or '')
        if ":" in ip6 and ip6 != "::":
            btns += (f" <a href='http://[{_html.escape(ip6, quote=True)}]/' "
                     f"target='_blank' rel='noopener'>端末 WebUI を開く</a>")
        rows = [
            ("状態", badge),
            ("最終受信", f"{when} <span class='note'>({ago(now - at)})</span>"
             if at else "-"),
            ("FW", fw_s),
            ("RSSI", _html.escape(str(d.get('rssi', '-')))),
            ("稼働時間", up_s),
            ("表示中", _html.escape(str(d.get('current', '-')))),
            ("保存枚数", _html.escape(str(d.get('files', '-')))),
            ("送信元IP", _html.escape(str(e.get('ip', '-')))),
        ]
        trs = "".join(f"<tr><th>{k}</th><td>{v}</td></tr>"
                      for k, v in rows)
        return (f"<table class='hbsum'>{trs}</table>"
                f"<p class='hbbtns'>{btns}</p>")

    def peer_row(name, e, push_html):
        d = e.get("data") or {}
        at = float(e.get("received_at") or 0)
        stale = (now - at) > AdjustUI.HB_STALE_SEC if at else True
        when = (datetime.fromtimestamp(at, jst)
                .strftime("%Y-%m-%d %H:%M:%S") if at else "-")
        up = d.get("uptime_s")
        up_s = (f"{int(up) // 86400}日{int(up) % 86400 // 3600}時間"
                if isinstance(up, (int, float)) else "-")
        badge = ('<span class="badge b-ng">途絶</span>' if stale
                 else '<span class="badge b-ok">受信中</span>')
        ip6 = str(d.get('ipv6', '') or '')
        name_html = _html.escape(str(name))
        if ":" in ip6 and ip6 != "::":
            name_html = (f"<a href='http://[{_html.escape(ip6, quote=True)}]/' "
                         f"target='_blank' rel='noopener'>{name_html}</a>")
        fw_s = _html.escape(str(d.get('fw', '-')))
        if d.get("ota_active"):
            try:
                pct = int(d.get("ota_progress") or 0)
            except Exception:
                pct = 0
            fw_s += f"<br><span class='badge b-upd'>更新中 {pct}%</span>"
        return (
            f"<tr><td>{name_html}</td><td>{badge}</td>"
            f"<td>{when}<br><span class='note'>{ago(now - at)}</span></td>"
            f"<td>{fw_s}</td>"
            f"<td>{_html.escape(str(d.get('rssi', '-')))}</td>"
            f"<td>{up_s}</td>"
            f"<td>{_html.escape(str(d.get('files', '-')))}</td>"
            f"<td class='note'>{_html.escape(str(e.get('ip', '-')))}</td>"
            f"<td>{push_html}</td></tr>")

    # 連携先のハートビート (旧 /heartbeats の下段セクションから移設)
    remote_card = ""
    if getattr(ui, "peer_url", None) or getattr(ui, "peer_inbox", False):
        try:
            robj = ui.relay_heartbeats(timeout=8)
            rrows = []
            for item in robj.get("devices") or []:
                d = item.get("data") or {}
                e = {"received_at": item.get("received_at"),
                     "ip": item.get("ip", ""), "data": d}
                entry = item.get("push_entry")
                if entry:
                    push_html = (f"<button class='rpushbtn' "
                                 f"data-entry='{_html.escape(str(entry), quote=True)}'>"
                                 f"今すぐ配信</button>")
                    push_html += (f" <button class='rbandbtn' "
                                  f"data-entry='{_html.escape(str(entry), quote=True)}'>"
                                  f"帯を送る</button>")
                else:
                    push_html = ("<span class='note' title='連携先側で対応付け"
                                 "できません (プル専用など)'>-</span>")
                rrows.append(peer_row(item.get("name", ""), e, push_html))
            rbody = "".join(rrows) or "<tr><td colspan='9' class='note'>まだ受信がありません</td></tr>"
            remote_card = f"""
<div class="card">
<h2>ハートビート受信状況 （連携先）</h2>
<p class="note">連携先サーバーが受信したハートビートです。「今すぐ配信」は
連携先経由で配信されます。</p>
<div class="tblwrap"><table class="hbtable"><thead><tr><th>名前</th><th>状態</th><th>最終受信 (JST)</th><th>FW</th><th>RSSI</th>
<th>稼働時間</th><th>枚数</th><th>送信元IP</th><th>配信</th></tr></thead>
<tbody>{rbody}</tbody></table></div>
</div>"""
        except Exception as ex:
            remote_card = f"""
<div class="card">
<h2>ハートビート受信状況 （連携先）</h2>
<p class="note">連携先から取得できませんでした: {_html.escape(str(ex)[:120])}</p>
</div>"""

    def latest_ts(disp):
        evs = devices.get(disp) or []
        t = max((float(e.get("ts", 0) or 0) for e in evs), default=0)
        hb = hb_by_disp.get(disp)
        if hb:
            t = max(t, float((hb[1] or {}).get("received_at") or 0))
        return t

    order = list(devices)
    for disp in hb_by_disp:
        if disp not in devices:
            order.append(disp)
    order.sort(key=lambda d: -latest_ts(d))

    parts = ["""<!DOCTYPE html><html lang="ja"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>EPD 通信履歴</title><style>
body { font-family: sans-serif; padding: 20px; background: #f4f4f9; margin: 0; }
.card { background: white; padding: 15px; border-radius: 8px; box-shadow: 0 2px 5px rgba(0,0,0,0.1); margin-bottom: 20px; }
h2 { margin-top: 0; }
details.card > summary { cursor: pointer; font-size: 17px; font-weight: bold; margin-bottom: 10px; list-style: none; }
details.card:not([open]) > summary { margin-bottom: 0; }
details.card > summary::-webkit-details-marker { display: none; }
details.card > summary::before { content: "▸ "; }
details.card[open] > summary::before { content: "▾ "; }
details.card > summary .note { font-weight: normal; }
table { border-collapse: collapse; width: 100%; font-size: 14px; }
th, td { border-bottom: 1px solid #ddd; padding: 6px; text-align: left; vertical-align: top; }
.badge { padding: 2px 8px; border-radius: 8px; color: white; font-size: 12px; white-space: nowrap; }
.b-ok { background: #4CAF50; } .b-ng { background: #f44336; } .b-upd { background: #ff9800; }
.note { color: #555; font-size: 13px; }
.tblwrap { overflow-x: auto; -webkit-overflow-scrolling: touch; max-width: 100%; }
.tblwrap > table { min-width: 560px; }
td.tm { white-space: nowrap; }
td.kd { white-space: nowrap; }
table.hbsum { width: auto; font-size: 14px; margin-bottom: 4px; }
table.hbsum th { border-bottom: none; padding: 2px 12px 2px 0; color: #555; font-weight: normal; white-space: nowrap; }
table.hbsum td { border-bottom: none; padding: 2px 0; }
.hbbtns { margin: 6px 0 10px; }
.pushbtn, .rpushbtn { padding: 4px 10px; border: none; border-radius: 4px; background: #2196F3; color: white; font-size: 13px; cursor: pointer; }
.pushbtn:disabled, .rpushbtn:disabled { background: #aaa; }
.bandbtn, .rbandbtn { padding: 4px 10px; border: none; border-radius: 4px; background: #4CAF50; color: white; font-size: 13px; cursor: pointer; }
.bandbtn:disabled, .rbandbtn:disabled { background: #aaa; }
.hbdelbtn { padding: 4px 10px; border: none; border-radius: 4px; background: #f44336; color: white; font-size: 13px; cursor: pointer; }
.hbdelbtn:disabled { background: #aaa; }
.forgetbtn { padding: 4px 10px; border: none; border-radius: 4px; background: #6d4c41; color: white; font-size: 13px; cursor: pointer; }
.forgetbtn:disabled { background: #aaa; }
.regbtn { padding: 4px 10px; border: none; border-radius: 4px; background: #009688; color: white; font-size: 13px; cursor: pointer; }
.regbtn:disabled { background: #aaa; }
.logbtn { padding: 4px 10px; border: none; border-radius: 4px; background: #607d8b; color: white; font-size: 13px; cursor: pointer; }
.logbtn:disabled { background: #aaa; }
.logview { font-family: monospace; font-size: 12px; line-height: 1.5; background: #fafafa; border: 1px solid #ddd; border-radius: 4px; padding: 8px; max-height: 50vh; overflow: auto; white-space: pre-wrap; word-break: break-all; }
.lg-err { color: #c62828; } .lg-warn { color: #b26a00; } .lg-ok { color: #2e7d32; }
@media (max-width: 700px) {
  .tblwrap > table.hbtable { min-width: 0; }
  table.hbtable thead { display: none; }
  table.hbtable tbody { display: block; }
  table.hbtable tr { display: flex; flex-wrap: wrap; align-items: center;
                     border-bottom: 1px solid #ddd; padding: 4px 0; }
  table.hbtable td { border-bottom: none; white-space: nowrap; }
  table.hbtable td[colspan] { white-space: normal; }
}
@media (max-width: 640px) { body { padding: 10px; } .card { padding: 10px; } }
</style></head><body>
<div class="card">
<h2>端末との通信履歴</h2>
<p class="note">__NAV__</p>
<p class="note">ハートビート受信・Push送信・プル取得/表示ack・連携操作・GASミラーの記録です
(端末ごとに最新200件まで保持)。各端末の先頭には最新のハートビート要約と
操作ボタンを表示します。出典が「HA」の行は連携先サーバーの記録です。
端末ごとに開閉できます。</p>
<p class="note">ハートビートは、本体の遠隔運用設定で送信先URLにこのサーバーの
/heartbeat/&lt;名前&gt; を設定すると届きます。75分以上途絶えると「途絶」表示に
なります。「今すぐ配信」は次の写真をその場で変換して端末へ送り、「帯を送る」は
現在の帯ファイルだけを送ります。ボタンが出ない端末は、ハートビートのIPと
登録済み送信先URLが対応付けできない (プル専用など) ものです。「記録を消す」は
このサーバーのハートビート受信記録からその項目を消します (端末の登録や設定は
消えません。連携先の記録は連携先の画面で消してください)。「この端末の記録を
削除」は、その端末の把握記録 (ハートビート受信記録・通信履歴・デバイス別設定)
をまとめて消します。端末の登録自体は消えません (登録を消す場合はメイン画面の
デバイス登録で削除してください)。「端末として登録」は、まだ登録されていない
端末をデバイス登録へ追加します (Pull として、パネルは GDEP073E01 で登録
します。名前とパネルはメイン画面のデバイス登録で変更できます)。</p>
</div>
"""]
    if not order:
        parts.append('<div class="card"><p>まだ記録がありません。</p></div>')
    for idx, dev in enumerate(order):
        evs = sorted(devices.get(dev) or [],
                     key=lambda e: -float(e.get("ts", 0) or 0))[:100]
        hb = hb_by_disp.get(dev)
        if evs:
            latest = evs[0]
            lts = float(latest.get("ts", 0) or 0)
            lkind = kind_labels.get(str(latest.get("kind", "")),
                                    str(latest.get("kind", "")))
        elif hb:
            lts = float((hb[1] or {}).get("received_at") or 0)
            lkind = "ハートビート"
        else:
            lts, lkind = 0, ""
        lwhen = (datetime.fromtimestamp(lts, jst)
                 .strftime("%m-%d %H:%M") if lts else "-")
        open_attr = " open" if idx == 0 else ""
        parts.append(
            f'<details class="card"{open_attr}><summary>'
            f'{_html.escape(str(dev))} '
            f'<span class="note">{len(devices.get(dev) or [])} 件 ・ 最新 '
            f'{lwhen} {_html.escape(lkind)}</span></summary>')
        if hb:
            parts.append(hb_summary_html(hb[0], hb[1]))
        if str(dev) not in ("サーバー間連携", "サーバー管理", "GAS"):
            parts.append(
                f"<p class='hbbtns'><button class='forgetbtn' "
                f"data-key='{_html.escape(str(dev), quote=True)}'>"
                f"この端末の記録を削除</button> "
                f"<span class='note'>把握記録 (ハートビート・通信履歴・"
                f"デバイス別設定) を消します。端末の登録は消えません"
                f"</span></p>")
        if evs:
            parts.append('<div class="tblwrap"><table><thead><tr><th>時刻</th>'
                         "<th>種別</th><th>結果</th><th>詳細</th>"
                         "<th>出典</th></tr></thead><tbody>")
            for e in evs:
                ts = float(e.get("ts", 0) or 0)
                when = (datetime.fromtimestamp(ts, jst)
                        .strftime("%Y-%m-%d %H:%M:%S") if ts else "-")
                kind = kind_labels.get(str(e.get("kind", "")),
                                       str(e.get("kind", "")))
                badge = ('<span class="badge b-ok">成功</span>' if e.get("ok")
                         else '<span class="badge b-ng">失敗</span>')
                src = "HA" if e.get("src") == "HA" else "このサーバー"
                parts.append(
                    f"<tr><td class='tm'>{when}</td>"
                    f"<td class='kd'>{_html.escape(kind)}</td>"
                    f"<td>{badge}</td>"
                    f"<td>{_html.escape(str(e.get('detail', '')))}</td>"
                    f"<td class='note'>{src}</td></tr>")
            parts.append("</tbody></table></div>")
        else:
            parts.append('<p class="note">通信履歴の記録はまだありません。</p>')
        parts.append("</details>")
    parts.append("""
<div class="card" id="logcard" style="display:none">
<h2 id="logtitle">端末ログ</h2>
<p class="note">行の色: <span class="lg-ok">緑=正常</span> /
<span class="lg-warn">黄=警告</span> / <span class="lg-err">赤=エラー・失敗</span>
(行内のキーワードで判定)。端末から送られた保持分を表示します。</p>
<div class="logview" id="logview"></div>
<p><button class="logbtn" id="logclose">閉じる</button></p>
</div>""")
    parts.append(remote_card)
    parts.append("""<script>
const $ = id => document.getElementById(id);
function token() { return localStorage.getItem("epd_token") || ""; }
function logLineClass(line) {
  if (/(ERROR|Error|error|失敗|例外|異常|FAIL|failed|切断|落ち)/.test(line)) return "lg-err";
  if (/(WARN|Warn|警告|見送り|不足|スキップ|途絶|再試行|遅延)/.test(line)) return "lg-warn";
  if (/(OK|成功|完了|受信|送信|復帰|接続|開始)/.test(line)) return "lg-ok";
  return "";
}
document.querySelectorAll(".logbtn[data-devid]").forEach(b => b.addEventListener("click", async () => {
  const id = b.dataset.devid;
  b.disabled = true;
  try {
    let r = await fetch("__INGRESS__/api/devlog/" + encodeURIComponent(id),
      { headers: { "X-API-Token": token() } });
    if (r.status === 401 || r.status === 403) {
      const t = prompt("APIトークンを入力してください");
      if (t) { localStorage.setItem("epd_token", t); }
      b.disabled = false; return;
    }
    if (r.status === 404) { alert("この端末のログはまだ保持されていません"); b.disabled = false; return; }
    const text = await r.text();
    $("logtitle").textContent = "端末ログ (" + id + ")";
    const view = $("logview"); view.innerHTML = "";
    for (const line of text.split("\\n")) {
      const d = document.createElement("div");
      d.className = logLineClass(line); d.textContent = line;
      view.appendChild(d);
    }
    $("logcard").style.display = "";
    $("logcard").scrollIntoView();
  } catch (e) { alert("ログを取得できませんでした: " + e.message); }
  b.disabled = false;
}));
$("logclose").addEventListener("click", () => { $("logcard").style.display = "none"; });
async function pushTo(btn, path) {
  if (!confirm("次の写真を今すぐ配信しますか")) return;
  btn.disabled = true; const old = btn.textContent; btn.textContent = "配信中...";
  try {
    let r = await fetch("__INGRESS__" + path, { method: "POST",
      headers: { "Content-Type": "application/json", "X-API-Token": token() },
      body: JSON.stringify({ device: btn.dataset.entry }) });
    if (r.status === 401 || r.status === 403) {
      const t = prompt("APIトークンを入力してください");
      if (t) { localStorage.setItem("epd_token", t); }
      btn.disabled = false; btn.textContent = old; return;
    }
    const j = await r.json();
    if (j.ok) { alert("配信しました: " + (j.detail || "")); location.reload(); }
    else { alert("配信できませんでした: " + (j.detail || j.error || r.status)); btn.disabled = false; btn.textContent = old; }
  } catch (e) { alert("配信できませんでした: " + e.message); btn.disabled = false; btn.textContent = old; }
}
document.querySelectorAll(".pushbtn").forEach(b => b.addEventListener("click", () => pushTo(b, "/api/push-now")));
document.querySelectorAll(".rpushbtn").forEach(b => b.addEventListener("click", () => pushTo(b, "/api/relay/push_now")));
async function bandTo(btn, path) {
  if (!confirm("現在の帯ファイルを今すぐ送りますか")) return;
  btn.disabled = true; const old = btn.textContent; btn.textContent = "送信中...";
  try {
    let r = await fetch("__INGRESS__" + path, { method: "POST",
      headers: { "Content-Type": "application/json", "X-API-Token": token() },
      body: JSON.stringify({ device: btn.dataset.entry }) });
    if (r.status === 401 || r.status === 403) {
      const t = prompt("APIトークンを入力してください");
      if (t) { localStorage.setItem("epd_token", t); }
      btn.disabled = false; btn.textContent = old; return;
    }
    const j = await r.json();
    if (j.ok) { alert("帯を送信しました: " + (j.detail || "")); }
    else { alert("帯を送信できませんでした: " + (j.detail || j.error || r.status)); }
    btn.disabled = false; btn.textContent = old;
  } catch (e) { alert("帯を送信できませんでした: " + e.message); btn.disabled = false; btn.textContent = old; }
}
document.querySelectorAll(".bandbtn").forEach(b => b.addEventListener("click", () => bandTo(b, "/api/band-push")));
document.querySelectorAll(".rbandbtn").forEach(b => b.addEventListener("click", () => bandTo(b, "/api/relay/band_push")));
document.querySelectorAll(".hbdelbtn").forEach(b => b.addEventListener("click", async () => {
  if (!confirm("ハートビート記録「" + b.dataset.name + "」を消しますか (端末の登録や設定は消えません)")) return;
  b.disabled = true;
  try {
    let r = await fetch("__INGRESS__" + "/api/heartbeats/delete", { method: "POST",
      headers: { "Content-Type": "application/json", "X-API-Token": token() },
      body: JSON.stringify({ name: b.dataset.name }) });
    if (r.status === 401 || r.status === 403) {
      const t = prompt("APIトークンを入力してください");
      if (t) { localStorage.setItem("epd_token", t); location.reload(); }
      else b.disabled = false;
      return;
    }
    const j = await r.json();
    if (j.ok) { location.reload(); }
    else { alert("消せませんでした: " + (j.error || r.status)); b.disabled = false; }
  } catch (e) { alert("消せませんでした: " + e.message); b.disabled = false; }
}));
document.querySelectorAll(".regbtn").forEach(b => b.addEventListener("click", async () => {
  if (!confirm("「" + b.dataset.name + "」を端末として登録しますか。\n種別: Pull / デバイスID: " + b.dataset.devid + " / パネル: GDEP073E01\n(名前とパネルはメイン画面のデバイス登録で変更できます)")) return;
  b.disabled = true;
  try {
    let r = await fetch("__INGRESS__" + "/api/devices-reg", { method: "POST",
      headers: { "Content-Type": "application/json", "X-API-Token": token() },
      body: JSON.stringify({ action: "upsert", device: { name: b.dataset.name, kind: "pull", device_id: b.dataset.devid, panel: "gdep073e01" } }) });
    if (r.status === 401 || r.status === 403) {
      const t = prompt("APIトークンを入力してください");
      if (t) { localStorage.setItem("epd_token", t); location.reload(); }
      else b.disabled = false;
      return;
    }
    const j = await r.json();
    if (j.devices) { location.reload(); }
    else { alert("登録できませんでした: " + (j.error || r.status)); b.disabled = false; }
  } catch (e) { alert("登録できませんでした: " + e.message); b.disabled = false; }
}));
document.querySelectorAll(".forgetbtn").forEach(b => b.addEventListener("click", async () => {
  if (!confirm("「" + b.dataset.key + "」の把握記録を削除しますか。\nハートビート受信記録・通信履歴・デバイス別設定 (表示設定・天気の地域・帯表示・デバイス別アルバム・メッセージの対象指定) が消えます。\n端末の登録自体は消えません。")) return;
  b.disabled = true;
  try {
    let r = await fetch("__INGRESS__" + "/api/devices/forget", { method: "POST",
      headers: { "Content-Type": "application/json", "X-API-Token": token() },
      body: JSON.stringify({ key: b.dataset.key }) });
    if (r.status === 401 || r.status === 403) {
      const t = prompt("APIトークンを入力してください");
      if (t) { localStorage.setItem("epd_token", t); location.reload(); }
      else b.disabled = false;
      return;
    }
    const j = await r.json();
    if (j.ok) { location.reload(); }
    else { alert("削除できませんでした: " + (j.error || r.status)); b.disabled = false; }
  } catch (e) { alert("削除できませんでした: " + e.message); b.disabled = false; }
}));
</script></body></html>""")
    html = "".join(parts)
    return html.replace("__INGRESS__", ingress) \
        .replace("__NAV__", NAV_SUB_HTML) \
        .replace("__VERSION__", "v" + bridge.VERSION).encode()


def _multipart_file(content_type: str, body: bytes):
    """multipart/form-data から最初のファイルパートの bytes を取り出す。
    取り出せなければ None。リモート更新API (multipart) 用の最小パーサ。"""
    import re as _re
    m = _re.search(r"boundary=([^;]+)", content_type or "")
    if not m:
        return None
    boundary = m.group(1).strip().strip('"').encode()
    if not boundary:
        return None
    for part in body.split(b"--" + boundary):
        if b"\r\n\r\n" not in part:
            continue
        head, data = part.split(b"\r\n\r\n", 1)
        if b"filename=" not in head:
            continue
        if data.endswith(b"\r\n"):
            data = data[:-2]
        return data
    return None


def _multipart_fields(content_type: str, body: bytes):
    """multipart/form-data を ({名前: 文字列}, {名前: (ファイル名, bytes)}) に
    分ける。ファームウェア登録 (multipart) 用。"""
    import re as _re
    m = _re.search(r"boundary=([^;]+)", content_type or "")
    if not m:
        return {}, {}
    boundary = m.group(1).strip().strip('"').encode()
    if not boundary:
        return {}, {}
    fields, files = {}, {}
    for part in body.split(b"--" + boundary):
        if b"\r\n\r\n" not in part:
            continue
        head, data = part.split(b"\r\n\r\n", 1)
        if data.endswith(b"\r\n"):
            data = data[:-2]
        nm = _re.search(rb'name="([^"]+)"', head)
        if not nm:
            continue
        name = nm.group(1).decode("utf-8", "replace")
        fm = _re.search(rb'filename="([^"]*)"', head)
        if fm:
            files[name] = (fm.group(1).decode("utf-8", "replace"), data)
        else:
            fields[name] = data.decode("utf-8", "replace")
    return fields, files


# v1.36.2 (B4): ハートビート payload の許可キーと型。FW v2.31 が
# 送るキー (hidden_files/v1361-progress-fw.md の残存フィールド
# 対応表 31件) だけを許可する。未知キーと型不正の値はそのキー
# だけ黙って落とす (前方互換のためリクエスト自体は拒否しない)。
# サーバー内部で付けるキー (received_at / ip 等) は payload の
# 外側に付くため対象外。
_HB_NUM_KEYS = frozenset({
    "uptime_s", "files", "rssi", "cfg_version", "srv_rev",
    "pull_min", "rot_min", "hb_min", "ota_hours", "night_start",
    "night_end", "led_bright", "led_access_color", "ota_progress",
    "band_wait_cap_min", "band_wait_fallback",  # v1.40.8: FW v2.51 の帯待ち現在値
    "photo_start", "photo_end",  # v1.70: FW v2.88 の写真プル時間帯の現在値
    "photo_min", "day_max",  # v1.74: FW v2.92 の写真プル分離の現在値
    "cfg_min",  # v1.75: FW v2.93 の確認間隔の現在値
})
_HB_BOOL_KEYS = frozenset({
    "ota_en", "wan_public", "night_en", "led_night_off",
    "led_access", "ota_active",
    "band_wait_pause_feed", "band_wait_pause_hb", "band_wait_pause_ota",  # v1.40.8
    "log_persist",  # v1.40.8: FW v2.68 のログ保持の現在値
    "photo_en",  # v1.70: FW v2.88 の写真プル時間帯分離の現在値
})
_HB_STR_KEYS = frozenset({
    "ipv4", "current", "device_id", "plurl", "plurl2", "hburl",
    "hburl2", "ota_url", "led_colors", "fw",
    "plurl3", "hburl3", "ota_url2", "ota_url3",  # v1.69: FW v2.86 の3本柱化
})


def _clean_heartbeat_payload(payload):
    """ハートビート payload を記録用に整える (v1.35 S3、v1.36.2 B4)。
    未認証だった経路の名残で、巨大・不正な値がそのまま保存・表示
    されるのを防ぐ。v1.36.2 からは許可リスト方式: FW v2.31 が
    送るキーだけを、型チェックを通ったものだけ残す。数値キーに
    真偽値が来た場合も落とす (bool は int のサブクラス)。
    srv は dict のときだけ残し、中身は従来どおり再帰的に
    切り詰める (文字列 512 文字、リスト先頭 50 件、dict 50 キー・
    深さ 3 まで)。dict でなければ {} を返す。"""
    if not isinstance(payload, dict):
        return {}

    def clean(v, depth):
        if isinstance(v, str):
            return v[:512]
        if isinstance(v, list):
            return [clean(x, depth + 1) for x in v[:50]]
        if isinstance(v, dict) and depth < 3:
            return {str(k)[:64]: clean(x, depth + 1)
                    for k, x in list(v.items())[:50]}
        if isinstance(v, dict):
            return {}
        return v

    out = {}
    for k, v in payload.items():
        if k in _HB_NUM_KEYS:
            if isinstance(v, bool) or not isinstance(v, (int, float)):
                continue
            out[k] = v
        elif k in _HB_BOOL_KEYS:
            if not isinstance(v, bool):
                continue
            out[k] = v
        elif k in _HB_STR_KEYS:
            if not isinstance(v, str):
                continue
            out[k] = v[:512]
        elif k == "srv":
            if not isinstance(v, dict):
                continue
            out[k] = clean(v, 0)
    return out


def _peer_fw_pull(ui, board):
    """主系からファームウェア (マニフェスト+bin) を取得して自側の
    レジストリへ登録する (v1.54、fw_pull 操作の実行本体)。
    bin は /api/remote/fw/bin から連携先トークンで取得し、サイズと
    sha256 を照合してから fw_save_bytes で登録する (登録時に署名も
    検証される)。"""
    if board not in FW_BOARDS:
        raise ValueError("unknown board")
    code, obj = ui._remote_call("GET", "/api/remote/firmware",
                                timeout=30)
    if code != 200:
        raise ValueError(f"主系のファーム登録状況を取得できませんでした "
                         f"(HTTP {code})")
    meta = (obj.get("boards") or {}).get(board)
    if not isinstance(meta, dict) or not meta.get("version"):
        raise ValueError(f"主系に {board} のファームが未登録です")
    tok = ui.peer_token or ui.token
    headers = dict(ui.peer_extra_headers)
    if tok:
        headers["X-API-Token"] = tok
    r = requests.get(ui.peer_url + "/api/remote/fw/bin?board=" + board,
                     headers=headers, timeout=180)
    if r.status_code != 200:
        raise ValueError(f"主系から bin を取得できませんでした "
                         f"(HTTP {r.status_code})")
    raw = r.content
    try:
        size = int(meta.get("size") or 0)
    except Exception:
        size = 0
    if size and len(raw) != size:
        raise ValueError(f"bin のサイズが一致しません "
                         f"({len(raw)} != {size})")
    sha = hashlib.sha256(raw).hexdigest()
    if meta.get("sha256") and sha != str(meta["sha256"]):
        raise ValueError("bin の sha256 が一致しません")
    saved = ui.fw_save_bytes(board, str(meta["version"]), raw,
                             meta.get("sig"))
    return {"ok": True,
            "detail": f"{board} v{saved['version']} を主系から取得して"
                      f"登録しました"}


# ---------- HA アドオンのセルフ更新 (v1.55) ----------
SUPERVISOR_BASE = "http://supervisor"


def supervisor_token():
    """HA Supervisor API のトークン。アドオンとして動いている
    ときだけ Supervisor が環境変数で渡す (config.yaml の
    hassio_api: true が前提)。単体版など通常環境では空。"""
    return (os.environ.get("SUPERVISOR_TOKEN")
            or os.environ.get("HASSIO_TOKEN") or "")


def _supervisor_call(method, path, body=None, timeout=30):
    """Supervisor API を呼ぶ。(status_code, JSON dict) を返す。
    接続エラーは例外のまま上げる (呼び出し側で扱う)。"""
    headers = {"Authorization": "Bearer " + supervisor_token()}
    if method == "POST":
        r = requests.post(SUPERVISOR_BASE + path, headers=headers,
                          json=body, timeout=timeout)
    else:
        r = requests.get(SUPERVISOR_BASE + path, headers=headers,
                         timeout=timeout)
    try:
        obj = r.json()
    except Exception:
        obj = {}
    return r.status_code, obj if isinstance(obj, dict) else {}


def _supervisor_data(obj):
    """Supervisor 応答は {"result": "ok", "data": {...}} 形式。
    data が無ければ応答そのものを返す。"""
    data = obj.get("data") if isinstance(obj, dict) else None
    return data if isinstance(data, dict) else obj


def self_update_run(ui, poll_sec=3.0, deadline_sec=60.0):
    """HA アドオンとして動いている自分自身を最新版へ更新する (v1.55)。

    Supervisor API でストアを再読み込みし、/addons/self/info の
    version / version_latest を比べて、新しい版があれば
    /addons/self/update (background: true) で更新を開始する。
    更新で自コンテナが差し替わるため、更新呼び出し後の接続エラー
    は正常系として扱う。結果は self_update.json に残し (コンテナ
    差し替えをまたいで次回報告の last_self_update に載る)、通信
    履歴にも記録する。戻り値は結果 dict {"from", "to", "at",
    "result", "detail"} (result は ok / noop / skip / error)。"""
    res = {"from": "", "to": "", "at": time.time(),
           "result": "error", "detail": ""}

    def _record(ok, detail):
        if ui is not None and hasattr(ui, "comms_record"):
            try:
                ui.comms_record("server", "self_update", ok, detail)
            except Exception:
                pass

    def _finish():
        if ui is not None and hasattr(ui, "self_update_remember"):
            try:
                ui.self_update_remember(res)
            except Exception:
                pass
        return res

    if not supervisor_token():
        res["result"] = "skip"
        res["detail"] = "アドオン環境ではないためセルフ更新は対象外です"
        _record(True, "セルフ更新: アドオン環境ではないため見送り")
        return _finish()
    try:
        _supervisor_call("POST", "/store/reload", timeout=60)
        cur = latest = ""
        deadline = time.time() + deadline_sec
        while True:
            _code, obj = _supervisor_call("GET", "/addons/self/info",
                                          timeout=30)
            data = _supervisor_data(obj)
            cur = str(data.get("version") or "")
            latest = str(data.get("version_latest") or "")
            if (cur and latest) or time.time() >= deadline:
                break
            time.sleep(poll_sec)
        res["from"] = cur
        if not cur or not latest:
            res["detail"] = "Supervisor から現在の版数を取得できませんでした"
            _record(False, "セルフ更新: 版数を取得できませんでした")
            return _finish()
        if fw_ver_key(latest) <= fw_ver_key(cur):
            res["result"] = "noop"
            res["to"] = cur
            res["detail"] = f"最新版です ({cur})"
            _record(True, f"セルフ更新: 最新版 ({cur})")
            return _finish()
        res["to"] = latest
        try:
            _supervisor_call("POST", "/addons/self/update",
                             body={"background": True}, timeout=120)
        except Exception:
            # 更新で自コンテナが差し替わると応答が切れることがある。
            # 更新の開始自体は進んでいるため成功として扱う
            pass
        res["result"] = "ok"
        res["detail"] = f"{cur} → {latest} へ更新を開始しました"
        _record(True, f"セルフ更新: {cur} → {latest}")
        return _finish()
    except Exception as e:
        res["result"] = "error"
        res["detail"] = f"{type(e).__name__}: {str(e)[:150]}"
        _record(False, f"セルフ更新: 失敗 ({res['detail']})")
        return _finish()


def _peer_execute_op(ui, op):
    """報告+キュー方式で受け取った操作を、自分の中で実行する (v1.41)。"""
    kind = str(op.get("kind", ""))
    params = op.get("params") or {}
    try:
        if kind == "ping":
            return {"ok": True, "detail": "pong"}
        if kind == "fw_pull":
            # v1.54: 主系のファーム登録を自側へ取り込む
            out = _peer_fw_pull(ui, str(params.get("board", "")))
        elif kind == "fw_push":
            # v1.54: 自側のファーム登録を主系へ中継登録する
            out = ui.fw_relay_board(str(params.get("board", "")))
        elif kind == "self_update":
            # v1.55: HA アドオンのセルフ更新 (Supervisor API)。
            # 結果は self_update.json に残り、次回報告にも載る
            r = self_update_run(ui)
            out = {"ok": r["result"] != "error",
                   "detail": r["detail"]}
        elif kind == "push_now":
            out = ui.push_now(str(params.get("device", "")))
        elif kind == "band_push":
            out = ui.band_push(str(params.get("device", "")))
        elif kind == "spool_delete":
            out = ui.spool_delete(list(params.get("labels", [])))
        elif kind == "spool_clear":
            out = ui.spool_clear()
        elif kind == "seen_reset":
            r = ui.seen_reset()
            out = {"ok": True,
                   "detail": f"配信済みをリセットしました "
                             f"(seen {r['seen']} / pull {r['seen_pull']} / "
                             f"peer {r['peer_seen']} 件)"}
        else:
            return {"ok": False, "detail": f"unknown kind: {kind}"}
    except ValueError as e:
        return {"ok": False, "detail": str(e)[:200]}
    except Exception as e:
        return {"ok": False,
                "detail": f"{type(e).__name__}: {str(e)[:150]}"}
    if isinstance(out, dict):
        return {"ok": bool(out.get("ok", True)),
                "detail": str(out.get("detail", ""))[:300]}
    return {"ok": True, "detail": ""}


def _peer_mirror_spool(ui, obj, limit=5):
    """主系の生成物 (.bin) を待機系のスプールへミラーする (v1.43)。
    不足分だけを取得する (1回の報告では最大 limit 件)。"""
    from urllib.parse import quote as _q
    files = obj.get("spool_files") or []
    if not files or not ui.peer_url:
        return
    tok = ui.peer_token or ui.token
    headers = dict(ui.peer_extra_headers)
    if tok:
        headers["X-API-Token"] = tok
    got = 0
    for ent in files:
        if got >= limit:
            break
        name = str(ent.get("name", ""))
        try:
            size = int(ent.get("size", 0) or 0)
        except Exception:
            continue
        if not name.endswith(".bin") or name != Path(name).name:
            continue
        dest = ui.spool_dir / name
        try:
            if dest.is_file() and dest.stat().st_size == size:
                continue
        except Exception:
            pass
        try:
            r = requests.get(
                ui.peer_url + "/api/remote/spool/file?name=" + _q(name),
                headers=headers, timeout=60)
            if r.status_code != 200 or len(r.content) != size:
                continue
            ui.spool_dir.mkdir(parents=True, exist_ok=True)
            tmp = dest.with_suffix(".part")
            tmp.write_bytes(r.content)
            tmp.replace(dest)
            got += 1
        except Exception:
            continue


def _peer_mirror_album(ui, obj):
    """主系のアルバム一覧キャッシュを待機系へミラーする (v1.43)。
    主系の取得時刻が自分のものより新しいときだけ取り込む。"""
    meta = obj.get("album_cache") or {}
    try:
        peer_ts = float(meta.get("fetched_at", 0) or 0)
    except Exception:
        peer_ts = 0
    if peer_ts <= 0 or not ui.peer_url:
        return
    if peer_ts <= ui.album_cache_fetched_at():
        return
    tok = ui.peer_token or ui.token
    headers = dict(ui.peer_extra_headers)
    if tok:
        headers["X-API-Token"] = tok
    try:
        r = requests.get(ui.peer_url + "/api/remote/album_cache",
                         headers=headers, timeout=60)
        if r.status_code != 200:
            return
        data = json.loads(r.text)
        if float(data.get("fetched_at", 0) or 0) < peer_ts:
            return
        bridge.atomic_write_text(
            ui.settings_path.parent / bridge.ALBUM_CACHE_NAME, r.text)
    except Exception:
        pass


def _peer_role_step(configured, role, ok, fails):
    """報告側の役割遷移の判定 (v1.46、純粋関数)。

    configured は bridge.peer_role_config() の値 (auto/primary/
    standby)。primary 指定のサーバーは常に主系 (active)。それ以外は
    従来どおり: 報告成功で待機系 (standby)、約3回連続失敗で主系に
    昇格 (active)。"""
    if configured == "primary":
        return "active"
    if ok:
        return "standby"
    return "active" if fails >= 3 else role


def _peer_report_once(ui, state):
    """報告1回分 (v1.41、v1.42で障害検知と役割遷移を追加)。

    state は {"fails", "role", "results", "executed"} を保持する dict。
    報告が約3回 (約3分) 連続で失敗したら主系に昇格し (役割ファイル
    active + 通知)、復旧したら待機系に戻る (standby + 通知)。
    v1.46: 主系の指定 (PEER_ROLE=primary) がある場合は常に主系。
    成功したら True を返す。"""
    try:
        report = {"version": bridge.VERSION,
                  "heartbeats": ui.remote_heartbeats(),
                  "spool": ui.spool_photos(),
                  "results": list(state["results"].values()),
                  # v1.43: 設定の自動同期 (ハッシュと、主系から
                  # 要求された種類の実データ)
                  "config": ui.config_hashes(),
                  "config_data": state.get("config_data") or {},
                  # v1.54: ファーム登録の自動同期 (自側の登録状況)
                  "firmware": (ui.fw_sync_status()
                               if hasattr(ui, "fw_sync_status")
                               else {}),
                  # v1.55: セルフ更新の直近結果 (主系が通信履歴へ
                  # 記録する。未実施なら None)
                  "last_self_update": (ui.self_update_status()
                                       if hasattr(ui,
                                                  "self_update_status")
                                       else None),
                  # v1.44: 通信履歴 (主系の履歴画面で出典つき表示)
                  "comms": (ui.comms_snapshot()
                            if hasattr(ui, "comms_snapshot") else {})}
        state["config_data"] = {}
        code, obj = ui._remote_call("POST", "/api/peer/report",
                                    body=report, timeout=30)
        ok = (code == 200)
    except Exception:
        ok, obj = False, {}
    if ok:
        state["fails"] = 0
        new_role = _peer_role_step(bridge.peer_role_config(),
                                   state["role"], True, 0)
        if new_role != state["role"]:
            state["role"] = new_role
            ui._write_peer_role(new_role)
            if new_role == "standby":
                bridge.discord_notify(
                    ui.discord_webhook,
                    "✅ 主系サーバーが復旧しました。こちらは待機系に戻り、"
                    "配信は主系サーバーが行います。")
                if hasattr(ui, "comms_record"):
                    ui.comms_record("peer", "peer", True,
                                    "主系サーバーが復旧し、待機系に戻りました")
            else:
                bridge.discord_notify(
                    ui.discord_webhook,
                    "✅ このサーバーが主系として配信します"
                    "（主系の指定による）。")
                if hasattr(ui, "comms_record"):
                    ui.comms_record("peer", "peer", True,
                                    "主系の指定により主系になりました")
        # v1.43: 設定の自動同期。主系だけが変えた種類は取得して
        # 適用し、自分だけが変えた種類は次回報告で実データを送る
        for kind in obj.get("config_push") or []:
            if kind in CONFIG_SYNC_KINDS:
                try:
                    state["config_data"][kind] = \
                        ui.config_content(kind)
                except Exception:
                    pass
        for kind in obj.get("config_pull") or []:
            if kind in CONFIG_SYNC_KINDS:
                try:
                    code2, obj2 = ui._remote_call(
                        "GET", f"/api/remote/config?kind={kind}",
                        timeout=30)
                    if code2 == 200 and obj2.get("data") is not None:
                        ui.config_apply(kind, obj2["data"])
                except Exception:
                    pass
        # v1.43: 待機系の間は生成物とアルバムキャッシュをミラー
        if state["role"] == "standby":
            _peer_mirror_spool(ui, obj)
            _peer_mirror_album(ui, obj)
        ops = obj.get("ops") or []
        live = {str(op.get("id")) for op in ops}
        for oid in list(state["results"]):
            if oid not in live:
                del state["results"][oid]
        for op in ops:
            oid = str(op.get("id"))
            if oid in state["executed"]:
                continue
            state["executed"].append(oid)
            del state["executed"][:-200]
            res = _peer_execute_op(ui, op)
            state["results"][oid] = {"id": oid, **res}
            if hasattr(ui, "comms_record"):
                ui.comms_record(
                    str((op.get("params") or {}).get("device") or "peer"),
                    "peer_op", bool(res.get("ok")),
                    f"{op.get('kind', '')}: {res.get('detail', '')}")
    else:
        state["fails"] += 1
        new_role = _peer_role_step(bridge.peer_role_config(),
                                   state["role"], False,
                                   state["fails"])
        if new_role != state["role"]:
            state["role"] = new_role
            ui._write_peer_role(new_role)
            bridge.discord_notify(
                ui.discord_webhook,
                "⚠️ 主系サーバーへの報告が約3分途絶えました。"
                "こちらが主系に昇格し、画像の配信を継続します。")
            if hasattr(ui, "comms_record"):
                ui.comms_record("peer", "peer", False,
                                "主系サーバーへの報告が途絶え、"
                                "主系に昇格しました")
    return ok


def start_peer_reporter(ui, interval_sec=60):
    """報告+キュー方式の報告側 (v1.41)。peer_url 先へ定期的に自分の
    状態 (ハートビート・スプール) と実行結果を報告し、応答で返って
    きたキューを自分の中で実行する。接続はすべてこちらから相手へ
    向かう向きだけで完結する (宅内で閉じる連携)。v1.42: 報告の
    成否で主系/待機系の役割も管理する (フェイルオーバー)。"""
    # v1.46: 主系の指定 (PEER_ROLE=primary) があれば最初から主系
    init_role = ("active" if bridge.peer_role_config() == "primary"
                 else "standby")
    state = {"fails": 0, "role": init_role, "results": {}, "executed": [],
             "config_data": {}}
    ui._write_peer_role(init_role)

    def loop():
        while True:
            _peer_report_once(ui, state)
            time.sleep(interval_sec)
    t = threading.Thread(target=loop, daemon=True, name="peer-reporter")
    t.start()
    return t


def _peer_watchdog_once(ui, state):
    """郵便受け側の見守り1回分 (v1.42)。連携先からの報告が5分以上
    途絶えたら Discord へ通知し、復旧したら復旧も通知する。
    起動直後の約6分は判定を保留する (相手の再起動と区別するため)。"""
    rep = ui.peer_reported()
    received = rep.get("received_at")
    if not received:
        return state
    age = time.time() - float(received)
    grace = (time.time() - state["started"]) < 360
    # v1.46: このサーバーが待機系に指定されている場合 (PEER_ROLE=
    # standby)、連携先 (主系) の生存で自分の役割ファイルも切り替える。
    # 主系が生きている間は待機系 (配信休止)、途絶えたら主系として
    # 配信する。指定が無ければ従来どおり常時 主系 (役割ファイルには
    # 触らない)。
    self_standby = bridge.peer_role_config() == "standby"

    def _set_self_role(role):
        if state.get("self_role") != role:
            state["self_role"] = role
            ui._write_peer_role(role)

    if age > 300:
        state["down"] = True
        if not grace and not state["down_notified"]:
            state["down_notified"] = True
            if self_standby:
                _set_self_role("active")
                bridge.discord_notify(
                    ui.discord_webhook,
                    "⚠️ 連携先 (主系) からの報告が5分以上途絶えています。"
                    "こちらが主系として配信を継続します。")
            else:
                bridge.discord_notify(
                    ui.discord_webhook,
                    "⚠️ 連携先からの報告が5分以上途絶えています。"
                    "連携先がダウンしている可能性があります"
                    " (こちらは配信を継続しています)。")
            if hasattr(ui, "comms_record"):
                ui.comms_record("peer", "peer", False,
                                "連携先からの報告が5分以上途絶えています")
    elif state["down"]:
        state["down"] = False
        state["down_notified"] = False
        if not grace:
            if self_standby:
                _set_self_role("standby")
                bridge.discord_notify(
                    ui.discord_webhook,
                    "✅ 連携先 (主系) からの報告が復旧しました。"
                    "こちらは待機系に戻ります。")
            else:
                bridge.discord_notify(
                    ui.discord_webhook,
                    "✅ 連携先からの報告が復旧しました。")
            if hasattr(ui, "comms_record"):
                ui.comms_record("peer", "peer", True,
                                "連携先からの報告が復旧しました")
    elif self_standby and not grace:
        _set_self_role("standby")
    return state


def start_peer_watchdog(ui, interval_sec=60):
    """郵便受け側 (主系) の見守りスレッド (v1.42)。"""
    state = {"started": time.time(), "down": False,
             "down_notified": False}

    def loop():
        while True:
            try:
                _peer_watchdog_once(ui, state)
            except Exception:
                pass
            time.sleep(interval_sec)
    t = threading.Thread(target=loop, daemon=True, name="peer-watchdog")
    t.start()
    return t


def start_adjust_ui(port, album_urls, settings_path, token="", base_cfg=None, devices=(),
                    presets_path=None, env_file=None, peer_url="", peer_token="",
                    ha_url="", ssl_context=None, peer_auth_header="",
                    peer_inbox=False, peer_report=False,
                    discord_webhook=""):
    """調整WebUIを別スレッドで起動する。失敗しても呼び出し元は落とさない。
    ssl_context を渡すと HTTPS で待ち受ける (v1.36、S4)。"""
    ui = AdjustUI(album_urls, settings_path, base_cfg, devices=devices, token=token,
                  presets_path=presets_path, env_file=env_file,
                  peer_url=peer_url, peer_token=peer_token,
                  peer_auth_header=peer_auth_header,
                  peer_inbox=peer_inbox,
                  discord_webhook=discord_webhook)
    if peer_report and peer_url:
        start_peer_reporter(ui)
    if peer_inbox:
        # v1.46: 通知先が無くても見守りは動かす (待機系指定時の
        # 役割ファイル切り替えを担うため。通知は URL が無ければ
        # discord_notify 側で無害に失敗する)
        start_peer_watchdog(ui)
    ui.ha_url = (ha_url or "").rstrip("/")
    page = PAGE.replace("__BASE_CFG__", json.dumps(base_cfg or {})) \
               .replace("__DITHER_OPTIONS__", dither_options_html()) \
               .replace("__NAV__", NAV_SUB_HTML).replace("__VERSION__", "v" + bridge.VERSION) \
               .replace("__PEER_SYNC__", "true" if ui.peer_url else "false") \
               .replace("__ENV_LINK__",
                        ' /\n<a href="env">.env 編集 →</a>'
                        if ui.env_file is not None else "") \
               .replace("__UPDATE_LINK__",
                        ' /\n<a href="update">アップデート →</a>'
                        ' /\n<a href="mem">メモリ退避・復元 →</a>'
                        if ui.env_file is not None else "") \
               .replace("__REMOTE_LINK__",
                        ' /\n<a href="remote">リモート （連携先） →</a>'
                        if ui.peer_url else "") \
               .replace("__GAS_LINK__", _gas_settings_link())

    # v1.35 (S1): X-Ingress-Path を信用してよい送信元。HA Ingress は
    # Supervisor (172.30.32.2) からのみ届く。それ以外は環境変数
    # TRUSTED_PROXIES で明示したプロキシだけ。
    # v1.36 (S6): TRUSTED_PROXIES は ipaddress で IP/CIDR として
    # 解釈する。不正な要素があれば起動時にエラーで止まる (黙って
    # 読み飛ばすと「設定したつもりで効いていない」状態になるため)。
    import ipaddress as _ipaddr
    trusted_nets = [_ipaddr.ip_network("172.30.32.2/32")]
    for _ip in os.environ.get("TRUSTED_PROXIES", "").split(","):
        _ip = _ip.strip()
        if not _ip:
            continue
        try:
            trusted_nets.append(_ipaddr.ip_network(_ip, strict=False))
        except ValueError:
            raise ValueError(
                f"TRUSTED_PROXIES の要素が不正です: {_ip!r} "
                "(IP アドレスまたは CIDR で指定してください)")

    def _trusted_proxy(src):
        """送信元 IP が信頼済みプロキシのネットワークに含まれるか。"""
        try:
            addr = _ipaddr.ip_address(src or "")
        except ValueError:
            return False
        return any(addr.version == net.version and addr in net
                   for net in trusted_nets)

    # v1.36.1 (G3): X-Ingress-Path の値の形式検証。信頼済みプロキシ
    # からのリクエストでも、値が HA Ingress の正規の形式
    # (/api/hassio_ingress/<token>[/]) でなければ認証根拠にしない。
    # 形式が違う場合は Ingress 認証を不成立とし、通常のトークン
    # 認証に落とす (即 401 にはしない)。
    import re as _re
    _INGRESS_PATH_RE = _re.compile(
        r"^/api/hassio_ingress/[A-Za-z0-9_-]{1,64}/?$")

    def _ingress_path_ok(value):
        v = value or ""
        return len(v) <= 128 and bool(_INGRESS_PATH_RE.match(v))
    # v1.35 (S4): 同時処理数の上限
    _req_sem = threading.Semaphore(16)

    class Handler(BaseHTTPRequestHandler):
        timeout = 30  # v1.35 (S4): 接続の読み取りタイムアウト (秒)

        def log_message(self, fmt, *args):
            pass

        def handle(self):
            # v1.35 (S4): 同時処理が上限を超えたら 503 を返して閉じる
            if not _req_sem.acquire(blocking=False):
                try:
                    body = b"too many requests"
                    self.request.sendall(
                        b"HTTP/1.1 503 Service Unavailable\r\n"
                        b"Content-Type: text/plain\r\n"
                        b"Content-Length: "
                        + str(len(body)).encode()
                        + b"\r\nConnection: close\r\n\r\n" + body)
                except Exception:
                    pass
                return
            try:
                super().handle()
            finally:
                _req_sem.release()

        def _read_body(self, limit):
            """POST 本文を読む (v1.35、S4)。Content-Length が上限を
            超えていれば本文を読まずに 413 を返して None を返す。
            不正な Content-Length は 400。"""
            try:
                n = int(self.headers.get("Content-Length", 0))
            except (TypeError, ValueError):
                self._json(400, {"error": "bad Content-Length"})
                return None
            if n < 0:
                self._json(400, {"error": "bad Content-Length"})
                return None
            if n > limit:
                self._json(413, {"error": "request body too large"})
                return None
            return self.rfile.read(n) if n else b""

        def _write(self, body):
            # v1.40.9: クライアント切断 (プレビュー表示中の遷移など) は
            # 例外にせず黙って終える。従来は BrokenPipeError の
            # トレースバックがログに流れていた。
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def _json(self, code, obj, no_store=False, headers=None):
            body = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            for hk, hv in (headers or {}).items():
                self.send_header(hk, hv)
            if no_store:
                # v1.36.4: CDN/プロキシにキャッシュさせない応答用
                self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self._write(body)

        def _src_ip(self):
            # v1.65: 記録用の送信元 IP。単一ポート中継 (同一ホストの
            # ループバック) や信頼済みプロキシ経由のときは
            # X-Forwarded-For の先頭 (元の送信元) を採用する。
            # 認証判定には使わない (そちらは実ピアで判定する)。
            src = self.client_address[0] if self.client_address else ""
            try:
                is_loop = _ipaddr.ip_address(src).is_loopback
            except ValueError:
                is_loop = False
            if is_loop or _trusted_proxy(src):
                xff = self.headers.get("X-Forwarded-For") or ""
                first = xff.split(",", 1)[0].strip()
                if first:
                    return first
            return src

        def _authed(self):
            # v1.35 (S1): X-Ingress-Path は送信元が信頼できるプロキシ
            # (HA Supervisor / TRUSTED_PROXIES) のときだけ信用する。
            # それ以外の送信元が付けた同名ヘッダーは偽装とみなして
            # 無視し、通常のトークン判定に落とす (従来はヘッダーが
            # あるだけで無条件に認証済み扱いで、迂回路になっていた)。
            _ing = self.headers.get("X-Ingress-Path")
            if _ing:
                src = self.client_address[0] if self.client_address else ""
                # v1.36.1 (G3): 送信元が信頼済みプロキシで、かつ
                # ヘッダー値が正規の形式のときだけ認証根拠にする。
                if _trusted_proxy(src) and _ingress_path_ok(_ing):
                    return True
            # v1.36 (S5): fail-closed。トークン未設定 (空) は常に
            # 拒否する (起動時の拒否に加え、関数単体でも開かない)。
            # 比較はどちらも定数時間 (hmac.compare_digest) で行う。
            # v1.36.1 (G2): 最小長 16 文字未満の設定トークンも
            # fail-closed で全拒否する。
            if len(token or "") < 16:
                return False
            import hmac as _hmac
            given = self.headers.get("X-API-Token") or ""
            if _hmac.compare_digest(given.encode("utf-8"),
                                     token.encode("utf-8")):
                return True
            # Basic認証: パスワードが APIトークンと一致すれば可 (ユーザー名は不問)
            import base64 as _b64
            auth = self.headers.get("Authorization", "")
            if auth.startswith("Basic "):
                try:
                    decoded = _b64.b64decode(auth[6:]).decode("utf-8", "replace")
                    if _hmac.compare_digest(
                            decoded.split(":", 1)[-1].encode("utf-8"),
                            token.encode("utf-8")):
                        return True
                except Exception:
                    pass
            return False

        def _authed_device(self, device_id=None, bootstrap=False):
            # v1.38 (#6 段階A): 端末向けエンドポイント用。マスター
            # (_authed と同じ受理) に加えて、当該端末の導出トークン
            # (HMAC-SHA256(マスター, device_id)) も受理する。
            # DEVICE_AUTH_DERIVED_ONLY=1 (段階D) のときはマスター
            # 受理を止め、導出のみにする (信頼プロキシ経由の
            # Ingress は _authed と同じく別扱いで残す)。
            # 管理系 /api/* は従来どおり _authed (マスターのみ)。
            # v1.76.0: bootstrap=True (ハートビート受け口のみ) の
            # ときは段階Dでもマスターを受理する。新規端末は導出
            # トークンをまだ持たず、ハートビート応答の "auth" で
            # 受け取るのが唯一の入手経路のため、ここを塞ぐと
            # セットアップ自体ができない (2026-12-15 unit1 で実測)。
            # 他の端末向け受け口は従来どおり導出のみ。
            _ing = self.headers.get("X-Ingress-Path")
            if _ing:
                src = self.client_address[0] if self.client_address else ""
                if _trusted_proxy(src) and _ingress_path_ok(_ing):
                    return True
            if len(token or "") < 16:
                return False
            import hmac as _hmac
            given = self.headers.get("X-API-Token") or ""
            if device_id:
                dt = bridge.device_token(token, str(device_id))
                if dt and _hmac.compare_digest(
                        given.encode("utf-8"), dt.encode("utf-8")):
                    return True
            if bridge.derived_only() and not bootstrap:
                return False
            return self._authed()

        def _send_auth_required(self):
            body = b"authentication required"
            self.send_response(401)
            self.send_header("WWW-Authenticate", 'Basic realm="EPD Bridge"')
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self._write(body)

        def _ingress(self):
            return self.headers.get("X-Ingress-Path", "")

        def _html(self, body: bytes):
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self._write(body)

        def _remote_gate(self):
            """リモート管理API (/api/remote/*) は単体版でのみ有効。"""
            if ui.env_file is None:
                self._json(403, {"error": "このAPIは単体版でのみ有効です"})
                return False
            return True

        def do_GET(self):
            from urllib.parse import urlsplit as _urlsplit
            _req_path = _urlsplit(self.path).path
            # ページ自体も認証ゲートにする (ブラウザのBasic認証ダイアログを確実に出すため)
            if self.path in ("/", "/firmware", "/send", "/heartbeats", "/history", "/env", "/update", "/remote", "/devcfg", "/settings-guide", "/mem", "/setup_check") and not self._authed():
                return self._send_auth_required()
            if self.path == "/send":
                self._html(SEND_PAGE.replace("__INGRESS__", self._ingress()).replace("__NAV__", NAV_SUB_HTML).replace("__VERSION__", "v" + bridge.VERSION).encode())
            elif self.path == "/mem":
                self._html(MEM_PAGE.replace("__INGRESS__", self._ingress()).replace("__NAV__", NAV_SUB_HTML).replace("__VERSION__", "v" + bridge.VERSION).replace("__SELF_UPDATE__", _self_update_section()).encode())
            elif self.path == "/env":
                self._html(ENV_PAGE.replace("__INGRESS__", self._ingress()).replace("__NAV__", NAV_SUB_HTML).replace("__VERSION__", "v" + bridge.VERSION).encode())
            elif self.path == "/update":
                self._html(UPDATE_PAGE.replace("__INGRESS__", self._ingress()).replace("__NAV__", NAV_SUB_HTML).replace("__VERSION__", "v" + bridge.VERSION).encode())
            elif self.path == "/remote":
                self._html(remote_page(ui, self._ingress()))
            elif self.path == "/heartbeats":
                # v1.48: ハートビート画面は /history へ統合した。
                # 旧 URL はブックマーク互換のためリダイレクトする
                self.send_response(302)
                self.send_header("Location", "history")
                self.send_header("Content-Length", "0")
                self.end_headers()
            elif self.path == "/history":
                self._html(history_page(ui, self._ingress()))
            elif self.path == "/devcfg":
                self._html(devcfg_page(ui, self._ingress()))
            elif self.path == "/settings-guide":
                self._html(settings_guide_page(ui, self._ingress()))
            elif self.path == "/setup_check":
                self._html(setup_check_page(ui, self._ingress()))
            elif self.path.startswith("/spool_preview/"):
                if not self._authed():
                    return self._send_auth_required()
                name = self.path[len("/spool_preview/"):]
                from urllib.parse import unquote as _uq
                name = _uq(name)
                # v1.38.1: フォールバック経由で取得 (メモリ保持分も
                # 対象)。プレビューが無い場合は .bin から再生成する
                # 自己修復つき。得られなければ 404。
                body = ui.spool_preview_bytes(name)
                if not body:
                    return self._json(404, {"error": "not found"})
                self.send_response(200)
                self.send_header("Content-Type", "image/png")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self._write(body)
            elif self.path == "/api/send/devices":
                if not self._authed():
                    return self._send_auth_required()
                self._json(200, {"devices": ui.send_devices()})
            elif self.path == "/api/send/photos":
                if not self._authed():
                    return self._send_auth_required()
                self._json(200, {"photos": ui.spool_photos()})
            elif self.path == "/api/env":
                if not self._authed():
                    return self._send_auth_required()
                self._json(200, ui.env_status())
            elif self.path == "/api/favorites":
                if not self._authed():
                    return self._send_auth_required()
                self._json(200, {"favorites": sorted(ui.favorites_load())})
            elif self.path == "/api/history":
                if not self._authed():
                    return self._send_auth_required()
                self._json(200, ui.comms_view())
            elif self.path == "/api/peer/seen":
                if not self._authed():
                    return self._send_auth_required()
                self._json(200, {"keys": sorted(ui.peer_seen_keys())})
            elif self.path == "/api/remote/heartbeats":
                if not self._authed():
                    return self._send_auth_required()
                if not self._remote_gate():
                    return
                self._json(200, ui.remote_heartbeats())
            elif self.path == "/api/remote/env":
                if not self._authed():
                    return self._send_auth_required()
                if not self._remote_gate():
                    return
                self._json(200, ui.env_status())
            elif self.path == "/api/remote/firmware":
                if not self._authed():
                    return self._send_auth_required()
                if not self._remote_gate():
                    return
                self._json(200, {"boards": ui.fw_list(),
                                 "version": bridge.VERSION})
            elif self.path == "/api/relay/firmware":
                if not self._authed():
                    return self._send_auth_required()
                self._json(200, ui.relay_firmware_status())
            elif self.path == "/api/relay/heartbeats":
                if not self._authed():
                    return self._send_auth_required()
                try:
                    self._json(200, ui.relay_heartbeats())
                except Exception as e:
                    self._json(502, {"error": str(e)})
            elif self.path == "/api/relay/queue":
                # v1.41: 報告+キュー方式のキュー状況 (inbox モード)
                if not self._authed():
                    return self._send_auth_required()
                self._json(200, ui.peer_queue_status())
            elif self.path == "/api/relay/env":
                if not self._authed():
                    return self._send_auth_required()
                try:
                    self._json(200, ui.relay_env_get())
                except Exception as e:
                    self._json(502, {"error": str(e)})
            elif self.path == "/api/ops":
                if not self._authed():
                    return self._send_auth_required()
                self._json(200, ui.ops_status())
            elif self.path == "/api/devcfg":
                if not self._authed():
                    return self._send_auth_required()
                self._json(200, ui.devcfg_status())
            elif _req_path.startswith("/api/devlog/"):
                # v1.38.3: 端末ログの取得。管理系のためマスターのみ
                # (端末の導出トークンでは開けない)。
                if not self._authed():
                    return self._send_auth_required()
                from urllib.parse import unquote as _uq3
                device_id = _uq3(_req_path[len("/api/devlog/"):])
                if not _valid_devlog_device_id(device_id):
                    return self._json(400, {"error": "bad device id"})
                body = ui.devlog_fetch(device_id)
                if body is None:
                    return self._json(404, {"error": "not found"})
                self.send_response(200)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self._write(body)
            elif _req_path == "/api/mem/status":
                # v1.40: メモリ保持 (ディスク書き込み失敗時の
                # フォールバック) の状況確認。内容は含まない。
                if not self._authed():
                    return self._send_auth_required()
                self._json(200, bridge.mem_status())
            elif _req_path == "/api/mem/export":
                # v1.40: メモリ保持分のスナップショット取得。
                # 再起動前の退避用 (管理系のためマスターのみ)。
                if not self._authed():
                    return self._send_auth_required()
                self._json(200, bridge.mem_export())
            elif _req_path == "/api/backup/export":
                # v1.45: 設定バックアップの書き出し (管理系のため
                # マスターのみ)。秘密情報は含まない (backup_export)。
                if not self._authed():
                    return self._send_auth_required()
                body = json.dumps(ui.backup_export(),
                                  ensure_ascii=False, indent=1).encode()
                self.send_response(200)
                self.send_header("Content-Type",
                                 "application/json; charset=utf-8")
                self.send_header(
                    "Content-Disposition",
                    'attachment; filename="epd-config-backup.json"')
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self._write(body)
            elif self.path == "/api/device-albums":
                if not self._authed():
                    return self._send_auth_required()
                self._json(200, ui.device_albums_status())
            elif self.path == "/api/device-weather":
                if not self._authed():
                    return self._send_auth_required()
                self._json(200, ui.device_weather_status())
            elif self.path == "/api/device-settings":
                if not self._authed():
                    return self._send_auth_required()
                self._json(200, ui.device_settings_status())
            elif self.path == "/api/device-band":
                if not self._authed():
                    return self._send_auth_required()
                self._json(200, ui.band_devices_status())
            elif self.path == "/api/devices-reg":
                if not self._authed():
                    return self._send_auth_required()
                self._json(200, ui.devices_reg_status())
            elif self.path == "/api/links":
                if not self._authed():
                    return self._send_auth_required()
                self._json(200, ui.links_status())
            elif self.path == "/api/messages":
                if not self._authed():
                    return self._send_auth_required()
                self._json(200, ui.messages_status())
            elif self.path == "/api/remote/spool":
                if not self._authed():
                    return self._send_auth_required()
                if not self._remote_gate():
                    return
                self._json(200, {"photos": ui.spool_photos()})
            elif _req_path == "/api/remote/config":
                # v1.43: 設定の自動同期で連携先が現在値を取得する
                if not self._authed():
                    return self._send_auth_required()
                if not self._remote_gate():
                    return
                from urllib.parse import parse_qs as _pq
                kind = (_pq(_urlsplit(self.path).query).get("kind")
                        or [""])[0]
                try:
                    self._json(200, {"kind": kind,
                                     "data": ui.config_content(kind)})
                except ValueError as e:
                    self._json(400, {"error": str(e)})
            elif _req_path == "/api/remote/fw/bin":
                # v1.54: ファーム同期用に登録済み bin をそのまま返す
                # (連携先トークンで認証。マニフェストは
                # /api/remote/firmware で取得できる)
                if not self._authed():
                    return self._send_auth_required()
                if not self._remote_gate():
                    return
                from urllib.parse import parse_qs as _pq2
                board = (_pq2(_urlsplit(self.path).query).get("board")
                         or [""])[0]
                data = ui.fw_bin(board)
                if data is None:
                    return self._json(404, {"error": "not registered"})
                self.send_response(200)
                self.send_header("Content-Type",
                                 "application/octet-stream")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self._write(data)
            elif _req_path == "/api/remote/spool/file":
                # v1.43: 生成物ミラー用に .bin をそのまま返す
                if not self._authed():
                    return self._send_auth_required()
                if not self._remote_gate():
                    return
                from urllib.parse import parse_qs as _pq
                name = (_pq(_urlsplit(self.path).query).get("name")
                        or [""])[0]
                try:
                    data = ui.spool_file_bytes(name)
                except ValueError as e:
                    return self._json(400, {"error": str(e)})
                if data is None:
                    return self._json(404, {"error": "not found"})
                self.send_response(200)
                self.send_header("Content-Type",
                                 "application/octet-stream")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self._write(data)
            elif _req_path == "/api/remote/album_cache":
                # v1.43: アルバム一覧キャッシュのミラー用
                if not self._authed():
                    return self._send_auth_required()
                if not self._remote_gate():
                    return
                text = ui.album_cache_text()
                if text is None:
                    return self._json(404, {"error": "no cache"})
                raw = text.encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self._write(raw)
            elif self.path == "/api/relay/spool":
                if not self._authed():
                    return self._send_auth_required()
                try:
                    self._json(200, ui.relay_spool_get())
                except Exception as e:
                    self._json(502, {"error": str(e)})
            elif self.path.startswith("/api/relay/spool_preview/"):
                if not self._authed():
                    return self._send_auth_required()
                from urllib.parse import unquote as _uq2
                name = _uq2(self.path[len("/api/relay/spool_preview/"):])
                try:
                    body = ui.relay_spool_preview(name)
                except Exception as e:
                    return self._json(502, {"error": str(e)})
                self.send_response(200)
                self.send_header("Content-Type", "image/png")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self._write(body)
            elif self.path == "/api/update/status":
                if not self._authed():
                    return self._send_auth_required()
                self._json(200, ui.update_status())
            elif self.path == "/firmware":
                body = FW_PAGE.replace("__INGRESS__", self._ingress()).replace("__NAV__", NAV_SUB_HTML).replace("__VERSION__", "v" + bridge.VERSION).encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self._write(body)
            elif _req_path.startswith("/fw/") and (_req_path.endswith(".json") or _req_path.endswith(".bin")):
                # v1.36.4: 照合はクエリを除いたパスで行う ("?v=版数" 付き
                # URL を受け付ける)。応答には Cache-Control: no-store を
                # 付け、Cloudflare 等の CDN が古い FW を配らないようにする。
                # v1.38 (#6 段階A): 認証は端末向け (マスターまたは
                # X-Device-Id で特定した端末の導出トークン)。
                # v1.38 (#3): 不変名 <board>-<version>-<sha8>.bin は
                # 内容で一意なため長期キャッシュ可で返す。従来名と
                # .json は従来どおり no-store。
                if not self._authed_device(
                        self.headers.get("X-Device-Id") or ""):
                    return self._send_auth_required()
                fname = _req_path[len("/fw/"):]
                if _req_path.endswith(".json"):
                    board = fname.rsplit(".", 1)[0]
                    meta = ui.fw_meta(board)
                    if meta is None:
                        return self._json(404, {"error": "not registered"})
                    self._json(200, meta, no_store=True)
                elif (data := ui.fw_bin_named(fname)) is not None:
                    self.send_response(200)
                    self.send_header("Content-Type", "application/octet-stream")
                    self.send_header("Cache-Control",
                                     "public, max-age=31536000, immutable")
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self._write(data)
                else:
                    board = fname.rsplit(".", 1)[0]
                    data = ui.fw_bin(board)
                    if data is None:
                        return self._json(404, {"error": "not registered"})
                    self.send_response(200)
                    self.send_header("Content-Type", "application/octet-stream")
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self._write(data)
            elif self.path == "/api/fw/list":
                if not self._authed():
                    return self._send_auth_required()
                self._json(200, {"boards": ui.fw_list()})
            elif self.path == "/api/fw/devices":
                if not self._authed():
                    return self._send_auth_required()
                self._json(200, {"devices": ui.devices_status()})
            elif self.path == "/":
                body = page.replace("__INGRESS__", self._ingress()).encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self._write(body)
            elif self.path == "/api/presets":
                if not self._authed():
                    return self._send_auth_required()
                self._json(200, {"presets": ui.presets_load()})
            elif self.path == "/api/settings":
                if not self._authed():
                    return self._send_auth_required()
                self._json(200, {"settings": load_settings(ui.settings_path)})
            else:
                self._json(404, {"error": "not found"})

        def do_POST(self):
            # ハートビート受け口。v1.35 (S3): FW v2.29 から本体が
            # X-API-Token を付けて送るようになったため、他の API と
            # 同じ認証を要求する (旧ファーム向けの無認証は廃止)。
            # 本文は 64KiB 上限、記録する値は _clean_heartbeat_payload
            # で切り詰めてから保存する。
            # 名前はパーセント符号化 (FW v2.18) でも生の UTF-8
            # (旧ファーム) でも受け付け、復号してから照合する。日本語の
            # 拠点名も許可する (パス区切りと制御文字だけを弾く)。
            if self.path.startswith("/heartbeat/"):
                raw_name = self.path[len("/heartbeat/"):].split("?", 1)[0]
                name = bridge.decode_path_name(raw_name)
                if not bridge.valid_heartbeat_name(name):
                    return self._json(400, {"error": "bad device name"})
                raw = self._read_body(64 * 1024)
                if raw is None:
                    return
                try:
                    payload = json.loads(raw or b"{}")
                except Exception as e:
                    return self._json(400, {"error": str(e)})
                if not isinstance(payload, dict):
                    payload = {}
                # v1.38 (#6 段階A): 認証は端末向け。本文の device_id
                # で端末を特定し、マスターまたは当該端末の導出
                # トークンを受理する (そのため認証より先に本文を
                # 読む)。X-Device-Id ヘッダがある場合は本文の
                # device_id との一致も検証し、不一致は拒否する
                # (他端末のトークンを騙って受け取る経路を塞ぐ)。
                # ヘッダが無い旧ファームは本文 device_id で判定する。
                body_dev = str(payload.get("device_id") or "")
                hdr_dev = self.headers.get("X-Device-Id") or ""
                if hdr_dev and body_dev and hdr_dev != body_dev:
                    return self._send_auth_required()
                if not self._authed_device(body_dev or hdr_dev,
                                           bootstrap=True):
                    return self._send_auth_required()
                # v1.76.0: マスターで来たハートビートはブート
                # ストラップとして履歴に残す (導出で来た通常分と
                # 区別できるように)。
                _dt = bridge.device_token(token, body_dev) if body_dev else ""
                _given = self.headers.get("X-API-Token") or ""
                if _given and _given != _dt:
                    ui.comms_record(name, "heartbeat", True,
                                    "ブートストラップ (マスター認証)")
                payload = _clean_heartbeat_payload(payload)
                ui.heartbeat_record(name, payload, self._src_ip())
                # v1.32 (⑧): 端末が申告した srv (サーバー設定の写し)
                # を取り込み、応答に現在の srv を含める。旧ファームは
                # 応答 body を読まないため、ステータス 200 と JSON の
                # 形は従来どおり維持する。取り込みの失敗でハート
                # ビート受信自体を失敗扱いにはしない。
                out = {"ok": True}
                try:
                    srv = bridge.apply_heartbeat_srv(
                        ui.settings_path.parent, payload)
                    if srv is not None:
                        out["srv"] = srv
                except Exception as e:
                    print(f"[heartbeat] srv adopt failed: {e}",
                          flush=True)
                # v1.38 (#6 段階A): 端末別トークンを応答で配布する。
                # 既存の srv 写しと同じ応答に相乗りさせる (旧ファーム
                # は srv 以外を読まないため無害)。端末は受け取った
                # 導出トークンを NVS に保持し、次回から使う (段階B)。
                if body_dev:
                    dt = bridge.device_token(token, body_dev)
                    if dt:
                        out["auth"] = {"v": 1, "token": dt}
                return self._json(200, out)
            if self.path == "/api/devlog/upload":
                # v1.38.3: 端末ログの差分アップロード (FW v2.71)。
                # 本文はログの生バイト (JSON ではない) のため、共通の
                # JSON 読み込み・マスター認証より前に処理する。認証は
                # 端末向け (マスターまたは X-Device-Id の端末の導出
                # トークン)。位置合わせは X-Log-Gen / X-Log-Offset
                # ヘッダで、規則は ui.devlog_upload 側にある。
                device_id = self.headers.get("X-Device-Id") or ""
                id_ok = _valid_devlog_device_id(device_id)
                # 認証を先に判定する (資格情報が無ければ 401)。
                # device_id が不正な形では導出の照合ができないため、
                # その場合はマスター照合だけで判定し、通れば入力
                # 不正として 400 を返す。
                if id_ok:
                    if not self._authed_device(device_id):
                        return self._send_auth_required()
                elif not self._authed():
                    return self._send_auth_required()
                if not id_ok:
                    return self._json(400, {"error": "bad device id"})
                try:
                    gen = int(self.headers.get("X-Log-Gen") or "")
                    offset = int(self.headers.get("X-Log-Offset") or "")
                    if gen < 0 or offset < 0:
                        raise ValueError("negative gen/offset")
                except ValueError:
                    return self._json(400, {"error": "bad gen/offset"})
                raw = self._read_body(1024 * 1024)
                if raw is None:
                    return
                code, out = ui.devlog_upload(device_id, gen, offset, raw)
                return self._json(code, out)
            if not self._authed():
                return self._send_auth_required()
            if self.path == "/api/mem/import":
                # v1.40: メモリ保持スナップショットの書き戻し。
                # 書き込みは通常経路を使うため、ディスクに書ければ
                # ディスクへ、書けなければ再びメモリ保持になる。
                # v1.72.4: 本文の読み込みと解析から1件に制限する
                # 専用ゲート。埋まっていれば本文を読まずに 503。
                if not _MEM_IMPORT_GATE.acquire(blocking=False):
                    return self._json(503, {"error": "restore_busy"},
                                      headers={"Retry-After": "10"})
                try:
                    # 本文上限は実測最大 (42.4MB) + 余裕の 48MiB
                    raw = self._read_body(48 * 1024 * 1024)
                    if raw is None:
                        return
                    try:
                        payload = json.loads(raw or b"{}")
                    except Exception:
                        return self._json(400, {"error": "bad json"})
                    if not isinstance(payload, dict) or \
                            payload.get("format") != "epd-mem-snapshot-1":
                        return self._json(400,
                                          {"error": "bad snapshot format"})
                    try:
                        result = bridge.mem_import(payload)
                    except ValueError as e:
                        # v1.72.6: 構造検証 (型・件数) で弾く。
                        # この時点では書き込みは一切行われていない。
                        return self._json(
                            400, {"error": "invalid payload",
                                  "detail": str(e)})
                    return self._json(200, result)
                finally:
                    _MEM_IMPORT_GATE.release()
            if self.path == "/api/backup/import":
                # v1.45: 設定バックアップの復元。形式と内容は
                # ui.backup_import が検証し、不正なら 400。
                raw = self._read_body(16 * 1024 * 1024)
                if raw is None:
                    return
                try:
                    payload = json.loads(raw or b"{}")
                except Exception:
                    return self._json(400, {"error": "bad json"})
                try:
                    out = ui.backup_import(payload)
                except ValueError as e:
                    return self._json(400, {"error": str(e)})
                return self._json(200, out)
            # zip更新のリモートAPIは multipart も受け付ける (中継は multipart で送る)
            if self.path == "/api/remote/update" and (
                    self.headers.get("Content-Type", "")
                    .startswith("multipart/form-data")):
                if not self._remote_gate():
                    return
                try:
                    raw_body = self._read_body(16 * 1024 * 1024)
                    if raw_body is None:
                        return
                    data = _multipart_file(self.headers.get("Content-Type", ""),
                                           raw_body)
                    if data is None:
                        return self._json(400, {"error": "multipart からファイルを"
                                                       "取り出せませんでした"})
                    out = ui.update_apply(base64.b64encode(data).decode())
                    restart = bool(out["updated"])
                    self._json(200, {"ok": True, **out, "restart": restart})
                    if restart:
                        _schedule_restart(scrub_env_file=ui.env_file)
                except Exception as e:
                    self._json(500, {"error": str(e)})
                return
            # ファームウェア登録は multipart (生バイナリ) も受け付ける。
            # base64 JSON より小さく、プロキシ経由でも通りやすい。
            if self.path == "/api/fw/upload" and (
                    self.headers.get("Content-Type", "")
                    .startswith("multipart/form-data")):
                try:
                    raw_body = self._read_body(16 * 1024 * 1024)
                    if raw_body is None:
                        return
                    fields, files = _multipart_fields(
                        self.headers.get("Content-Type", ""), raw_body)
                    if "file" not in files:
                        return self._json(400, {"error": "ファイルが含まれていません"})
                    meta = ui.fw_save(fields.get("board", ""),
                                      fields.get("version", ""),
                                      base64.b64encode(files["file"][1]).decode(),
                                      fields.get("sig", ""))
                    out = {"ok": True, "meta": meta}
                    relay = ui.fw_auto_relay(fields.get("board", ""))
                    if relay is not None:
                        out["fw_relay"] = relay
                    self._json(200, out)
                except Exception as e:
                    self._json(500, {"error": str(e)})
                return
            # v1.35 (S4): 本文の上限。通常は 1MiB、大きなデータを
            # 送る経路 (zip更新・ファーム登録・写真アップロード) は 16MiB
            _BIG_BODY_PATHS = ("/api/remote/update", "/api/update/upload",
                               "/api/relay/update", "/api/fw/upload",
                               "/api/send/upload", "/api/upload")
            raw = self._read_body(16 * 1024 * 1024
                                  if self.path in _BIG_BODY_PATHS
                                  else 1024 * 1024)
            if raw is None:
                return
            try:
                req = json.loads(raw or b"{}")
            except Exception as e:
                return self._json(400, {"error": str(e)})
            try:
                if self.path == "/api/send/photo":
                    results = ui.send_photo(req.get("label", ""), req.get("devices", []))
                    self._json(200, {"ok": True, "results": results})
                elif self.path == "/api/send/upload":
                    out = ui.send_upload(req.get("data", ""), req.get("devices", []),
                                         bool(req.get("rotation")))
                    self._json(200, {"ok": True, **out})
                elif self.path == "/api/env":
                    out = ui.env_save(req.get("values", {}))
                    restart = bool(req.get("restart")) and ui.env_file is not None
                    self._json(200, {"ok": True, **out, "restart": restart})
                    if restart:
                        # 応答を送り終えてから新しい .env で起動し直す
                        _schedule_restart(scrub_env_file=ui.env_file)
                elif self.path == "/api/favorites":
                    out = ui.favorite_set(req.get("name", ""),
                                          bool(req.get("on")))
                    self._json(200, {"ok": True, **out})
                elif self.path == "/api/seen/reset":
                    # v1.44: 配信済みリストのリセット。郵便受け側では
                    # 連携先へもキューで伝える (両系そろってリセット)
                    out = ui.seen_reset()
                    if ui._inbox_mode():
                        op = ui.peer_enqueue("seen_reset", {})
                        out = {**out, "queued": True, "id": op["id"]}
                    self._json(200, {"ok": True, **out})
                elif self.path == "/api/self_update":
                    # v1.55: HA アドオンのセルフ更新 (手動)。実行は
                    # バックグラウンドで、結果は通信履歴と
                    # self_update.json に残る
                    out = ui.self_update_start()
                    self._json(200, {"ok": True, **out})
                elif self.path == "/api/peer/seen":
                    added, total = ui.peer_seen_merge(req.get("keys"))
                    self._json(200, {"ok": True, "added": added, "total": total})
                elif self.path == "/api/peer/report":
                    # v1.41: 報告+キュー方式の報告受け口。連携先が
                    # 自分の状態と実行結果を送り、応答で未完了の
                    # キューを受け取る。
                    self._json(200, ui.peer_store_report(req))
                elif self.path == "/api/push-now":
                    try:
                        out = ui.push_now(req.get("device", ""))
                    except ValueError as e:
                        self._json(400, {"ok": False, "error": str(e)})
                        return
                    self._json(200, out)
                elif self.path == "/api/band-push":
                    try:
                        out = ui.band_push(req.get("device", ""))
                    except ValueError as e:
                        self._json(400, {"ok": False, "error": str(e)})
                        return
                    self._json(200, out)
                elif self.path == "/api/heartbeats/delete":
                    try:
                        out = ui.heartbeat_delete(req.get("name", ""))
                    except ValueError as e:
                        self._json(400, {"ok": False, "error": str(e)})
                        return
                    self._json(200, {"ok": True, **out})
                elif self.path == "/api/devcfg/reserve":
                    try:
                        out = ui.devcfg_reserve(req.get("device_id", ""),
                                                req.get("config", {}))
                    except ValueError as e:
                        self._json(400, {"ok": False, "error": str(e)})
                        return
                    self._json(200, {"ok": True, **out})
                elif self.path == "/api/remote/env":
                    if not self._remote_gate():
                        return
                    out = ui.env_save(req.get("values", {}))
                    restart = bool(req.get("restart")) and ui.env_file is not None
                    self._json(200, {"ok": True, **out, "restart": restart})
                    if restart:
                        _schedule_restart(scrub_env_file=ui.env_file)
                elif self.path == "/api/remote/update":
                    if not self._remote_gate():
                        return
                    out = ui.update_apply(req.get("data", ""))
                    restart = bool(out["updated"])
                    self._json(200, {"ok": True, **out, "restart": restart})
                    if restart:
                        _schedule_restart(scrub_env_file=ui.env_file)
                elif self.path == "/api/remote/update/chunk":
                    # v1.26: zip更新の分割受信 (中継の大きなzip対策)。
                    # エラーは必ず JSON で返す (外側の except でも JSON)。
                    if not self._remote_gate():
                        return
                    try:
                        out = ui.update_upload_chunk(req)
                    except ValueError as e:
                        self._json(400, {"ok": False, "error": str(e)})
                        return
                    restart = bool(out.get("complete") and out.get("updated"))
                    if restart:
                        out = {**out, "restart": True}
                    self._json(200, out)
                    if restart:
                        _schedule_restart(scrub_env_file=ui.env_file)
                elif self.path == "/api/remote/push_now":
                    if not self._remote_gate():
                        return
                    try:
                        out = ui.push_now(req.get("device", ""))
                    except ValueError as e:
                        self._json(400, {"ok": False, "error": str(e)})
                        return
                    self._json(200, out)
                elif self.path == "/api/remote/band_push":
                    if not self._remote_gate():
                        return
                    try:
                        out = ui.band_push(req.get("device", ""))
                    except ValueError as e:
                        self._json(400, {"ok": False, "error": str(e)})
                        return
                    self._json(200, out)
                elif self.path == "/api/remote/fw/upload/chunk":
                    if not self._remote_gate():
                        return
                    try:
                        out = ui.fw_upload_chunk(req)
                    except ValueError as e:
                        self._json(400, {"ok": False, "error": str(e)})
                        return
                    self._json(200, out)
                elif self.path == "/api/remote/config":
                    if not self._remote_gate():
                        return
                    try:
                        applied = ui.config_apply(req.get("kind", ""),
                                                  req.get("data"))
                    except ValueError as e:
                        self._json(400, {"ok": False, "error": str(e)})
                        return
                    self._json(200, {"ok": True, "kind": req.get("kind", ""),
                                     "version": bridge.VERSION,
                                     "applied": applied})
                elif self.path == "/api/relay/env":
                    out = ui.relay_env_post(req.get("values", {}),
                                             bool(req.get("restart")))
                    self._json(200, out)
                elif self.path == "/api/ops":
                    out = ui.ops_save(req.get("values", {}))
                    self._json(200, {"ok": True, **out})
                elif self.path == "/api/device-albums":
                    out = ui.device_albums_save(req.get("values", {}))
                    self._json(200, {"ok": True, **out})
                elif self.path == "/api/device-weather":
                    out = ui.device_weather_save(req.get("values", {}))
                    self._json(200, {"ok": True, **out})
                elif self.path == "/api/weather/geocode":
                    try:
                        out = ui.weather_geocode(req.get("address"))
                    except ValueError as e:
                        self._json(400, {"ok": False, "error": str(e)})
                        return
                    self._json(200, {"ok": True, **out})
                elif self.path == "/api/weather/test":
                    try:
                        out = ui.weather_test(req)
                    except ValueError as e:
                        self._json(400, {"ok": False, "error": str(e)})
                        return
                    self._json(200, out)
                elif self.path == "/api/device-settings":
                    try:
                        out = ui.device_settings_save(req.get("values", {}))
                    except ValueError as e:
                        self._json(400, {"ok": False, "error": str(e)})
                        return
                    self._json(200, {"ok": True, **out})
                elif self.path == "/api/device-band":
                    out = ui.band_devices_save(req.get("values", {}))
                    self._json(200, {"ok": True, **out})
                elif self.path == "/api/devices-reg":
                    try:
                        out = ui.devices_reg_save(req)
                    except ValueError as e:
                        self._json(400, {"ok": False, "error": str(e)})
                        return
                    self._json(200, {"ok": True, **out})
                elif self.path == "/api/devices/forget":
                    try:
                        out = ui.device_forget(req.get("key"))
                    except ValueError as e:
                        self._json(400, {"ok": False, "error": str(e)})
                        return
                    self._json(200, {"ok": True, **out})
                elif self.path == "/api/spool/delete":
                    out = ui.spool_delete(req.get("labels", []))
                    self._json(200, {"ok": True, **out})
                elif self.path == "/api/spool/clear":
                    out = ui.spool_clear()
                    self._json(200, {"ok": True, **out})
                elif self.path == "/api/remote/spool/delete":
                    if not self._remote_gate():
                        return
                    out = ui.spool_delete(req.get("labels", []))
                    self._json(200, {"ok": True, **out})
                elif self.path == "/api/remote/spool/clear":
                    if not self._remote_gate():
                        return
                    out = ui.spool_clear()
                    self._json(200, {"ok": True, **out})
                elif self.path == "/api/relay/spool/delete":
                    out = ui.relay_spool_delete(req.get("labels", []))
                    self._json(200, out)
                elif self.path == "/api/relay/spool/clear":
                    out = ui.relay_spool_clear()
                    self._json(200, out)
                elif self.path == "/api/relay/update":
                    out = ui.relay_update(req.get("data", ""))
                    self._json(200, out)
                elif self.path == "/api/relay/push_now":
                    out = ui.relay_push_now(req.get("device", ""))
                    self._json(200, out)
                elif self.path == "/api/relay/band_push":
                    out = ui.relay_band_push(req.get("device", ""))
                    self._json(200, out)
                elif self.path == "/api/relay/config":
                    kind = str(req.get("kind", ""))
                    if kind == "all":
                        self._json(200, ui.relay_config_apply_all())
                    elif kind in CONFIG_SYNC_KINDS:
                        self._json(200, ui.relay_config_apply(kind))
                    else:
                        self._json(400, {"ok": False,
                                         "error": f"unknown kind: {kind}"})
                elif self.path == "/api/update/upload":
                    out = ui.update_apply(req.get("data", ""))
                    restart = bool(out["updated"])
                    self._json(200, {"ok": True, **out, "restart": restart})
                    if restart:
                        # 応答を送り終えてから新しいコードで起動し直す
                        _schedule_restart(scrub_env_file=ui.env_file)
                elif self.path == "/api/fw/upload/chunk":
                    try:
                        out = ui.fw_upload_chunk(req)
                    except ValueError as e:
                        self._json(400, {"ok": False, "error": str(e)})
                        return
                    if out.get("complete"):
                        relay = ui.fw_auto_relay(req.get("board", ""))
                        if relay is not None:
                            out["fw_relay"] = relay
                    self._json(200, out)
                elif self.path == "/api/fw/upload":
                    meta = ui.fw_save(req.get("board", ""), req.get("version", ""), req.get("data", ""), req.get("sig"))
                    out = {"ok": True, "meta": meta}
                    relay = ui.fw_auto_relay(req.get("board", ""))
                    if relay is not None:
                        out["fw_relay"] = relay
                    self._json(200, out)
                elif self.path == "/api/fw/relay":
                    try:
                        out = ui.fw_relay_board(req.get("board", ""))
                    except ValueError as e:
                        self._json(400, {"ok": False, "error": str(e)})
                        return
                    self._json(200, out)
                elif self.path == "/api/fw/delete":
                    ui.fw_delete(req.get("board", ""))
                    self._json(200, {"ok": True})
                elif self.path == "/api/fw/send":
                    self._json(200, ui.device_send(req.get("url", "")))
                elif self.path == "/api/presets":
                    if req.get("action") == "save":
                        presets = ui.presets_save(req.get("name", ""), req.get("params", {}))
                    elif req.get("action") == "delete":
                        presets = ui.presets_delete(req.get("name", ""))
                    else:
                        return self._json(400, {"error": "unknown action"})
                    self._json(200, {"ok": True, "presets": presets})
                elif self.path == "/api/settings":
                    p = sanitize(req.get("params", {}), ui.base_cfg)
                    save_settings(ui.settings_path, p)
                    self._json(200, {"ok": True, "settings": load_settings(ui.settings_path)})
                elif self.path == "/api/upload":
                    ui.set_upload(req["data"])
                    self._json(200, {"ok": True})
                elif self.path == "/api/preview":
                    png, colors, ms, auto, place, message = ui.preview(req.get("params", {}), req.get("source", "latest"))
                    self._json(200, {"png": base64.b64encode(png).decode(),
                                     "colors": colors, "ms": ms, "auto": auto,
                                     "place": place, "message": message})
                elif self.path == "/api/messages":
                    try:
                        out = ui.messages_save(req)
                    except ValueError as e:
                        self._json(400, {"ok": False, "error": str(e)})
                        return
                    self._json(200, {"ok": True, **out})
                elif self.path == "/api/strip/preview":
                    text = req.get("text") if "text" in req else None
                    png, kind, disp = ui.strip_preview(
                        req.get("params", {}), text,
                        bool(req.get("merge_weather")))
                    self._json(200, {"png": base64.b64encode(png).decode(),
                                     "kind": kind, "text": disp})
                elif self.path == "/api/preview/send":
                    try:
                        results = ui.preview_send(req.get("params", {}),
                                                  req.get("devices", []))
                    except ValueError as e:
                        self._json(400, {"ok": False, "error": str(e)})
                        return
                    self._json(200, {"ok": True, "results": results})
                else:
                    self._json(404, {"error": "not found"})
            except Exception as e:
                self._json(500, {"error": str(e)})

    class _UIServer(ThreadingHTTPServer):
        daemon_threads = True

        def handle_error(self, request, client_address):
            # v1.40.9: 切断済みソケット由来の例外はトレースバックを出さない
            exc = sys.exc_info()[1]
            if isinstance(exc, (BrokenPipeError, ConnectionResetError)):
                return
            super().handle_error(request, client_address)

    server = _UIServer(("0.0.0.0", port), Handler)
    if ssl_context is not None:
        server.socket = ssl_context.wrap_socket(server.socket,
                                                server_side=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f"[adjust-ui] listening on :{port} "
          f"({'https' if ssl_context is not None else 'http'}, "
          f"settings: {settings_path})", flush=True)
    return server
