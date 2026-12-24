#!/usr/bin/env python3
"""
Home Assistant アドオン用エントリポイント。
/data/options.json (アドオン設定画面の値) を読み、bridge.py の CLI 引数に変換して実行する。
送信済みリストは /data/seen.json に保持され、アドオン再起動でも引き継がれる。

v1.30.1: 天気帯バリエーションの調整 (カーブ矢印の小型化と2日分
  表示、午前・午後は今からの12時間×2枠+AM/PM+日付+最低気温、
  1時間ごとは夜の晴れを月マークに) と、表示バリエーションの
  複数選択ローテーション (weather_styles。帯の生成サイクルごとに
  順送りし、選出は生成時刻から決定的に導く) に対応 (描画と予報
  取得の拡張は bridge.py 側)。

v1.30.0: 天気帯の表示バリエーション (weather_style)、帯のサイズ
  (band_height)、予報の有効期限 (weather_valid_hours) に対応。
  フィードのマニフェストに valid_hours を追加し、帯ファイルの
  生成時刻の前進間隔は有効期限 - 1時間に連動する (描画と予報
  取得の拡張は bridge.py 側)。

v1.29.0: 遠隔設定配信 (device_configs.json)。フィードサーバーが
  /devcfg/<device_id>.json の配信と /devcfg_ack の記録を担い、pull型
  端末 (FW v2.20+) がフィード取得のついでに設定を受け取る。予約と
  検証は調整WebUIの「端末設定の遠隔配信」画面で行う。あわせて
  ハートビート途絶アラート (オプション hb_alert_hours、既定26時間)
  を追加: heartbeats.json の最終受信がしきい値を超えた端末を1回
  だけ HA 通知し、復帰でリセットする。

v1.22.0: 帯のサーバー側合成 (スプライス) を廃止し、帯は常に ESP32
  側で写真の上に合成する方式に一本化。フィードの bin 応答は帯を
  差し替えずスプールの基礎データをそのまま返す (FW 版数による
  出し分けも廃止)。帯ファイル (/feed/weather/) は、端末ごとの帯表示
  設定 (band_devices.json、OFF の端末だけを記録) が ON の端末にだけ
  返し、OFF の端末にはマニフェスト自体を返さない (端末側の鮮度
  切れで最大6時間以内に自動で表示されなくなる)。FW v2.11 未満の
  端末には帯は届かない (帯の表示にはファームウェア更新が必要)。

v1.21.0: メッセージボードに対応。調整値 msg_board が ON の間、
  messages.json の期間中メッセージが天気の帯の代わりに表示される
  (フィードの bin 応答と /feed/weather/ の帯ファイルの両方で端末
  ごとに判定し、天気より優先。メッセージの merge_weather が ON
  なら天気も一緒に表示)。帯ファイルの生成時刻は鮮度 (生成+6時間)
  を切らさないよう5時間刻みで更新する。調整WebUIはプレビュー直下に
  帯だけのプレビューも表示する。

v1.19.0: 運用設定で変更できる項目を拡張。変換系 (aspect / fit /
  orientation / portrait_rotate) と失敗通知 (alert_after_failures /
  alert_notify_service) も調整WebUIの「運用設定」から変更でき、
  変換系は bridge が毎サイクル、失敗通知は監視ループがチェックの
  たびに ops_settings.json を読み直して再起動なしで反映する。
  調整WebUIは長さ対策として、プレビューを変換調整の直後へ移動し、
  設定系カードを折りたたみ (初期は閉) にした。

v1.18.0: 天気のデバイス側合成に対応。フィードに /feed/weather/
  <デバイス名>.bin と .json (マニフェスト) の専用経路を追加し、端末は
  自分の地域の天気ファイルを別に取得する (list.txt には含めない)。
  FW v2.11+ と判別できる端末には bin 応答で帯を差し替えず、二重に
  天気を付けない。デバイス別の地域は device_weather.json (調整WebUIで
  住所から設定)。Push 側は bridge が天気ファイルを単独送信する。

v1.17.0: デバイス別アルバム (device_albums.json、Push先のみ。bridge が
  毎サイクル読み直す)、撮影場所の重ね表示 (EXIF GPS → 逆ジオコーディ
  ング)、天気予報の帯パッチに対応。フィードの bin 応答は取得時点で帯
  だけ差し替え、スプール上の基礎ファイルは天気なしのまま保持する。

v1.16.0: 運用設定 (ops_settings.json) に対応。よく変更する項目
  (interval_minutes / limit_per_cycle / mode / newest_per_cycle /
  random_per_cycle / burst_window_sec / delivery_mode / panels) を
  調整WebUIから変更でき、bridge が毎サイクル読み直して再起動なしで
  反映する。そのため配送は単一の bridge プロセスで push/pull/both を
  切り替える構成に変えた (旧 both の2プロセス構成は廃止。プル側の
  seen_pull.json は bridge が移行のため毎サイクル取り込む)。
  フィードサーバーは基本の配送方式が pull/both のときに起動し、
  運用設定で後から pull/both に切り替えた場合は監視スレッドが
  遅延起動する。スプール削除時はフィードの ack 待ち帳簿も消すよう、
  adjust_ui のフックへ登録した。

v1.15.0: 調整WebUIに「リモート (Altare)」画面を追加。peer_url 先の単体版の
  ハートビート確認・.env 編集・zip更新の送信をHA側から行える。また
  ハートビート画面に Push 端末への「今すぐ配信」ボタンを追加した。

v1.13.0: サーバー間連携 (options の peer_url / peer_token)。連携先
  (Altare等の単体版) の配信済みキーをサイクル開始時に取得して取り込み、
  自分の配信済みキーを相手へ送ることで、メインとバックアップが同じ写真を
  二重に変換・送信しないようにした。相手に繋がらない場合は従来どおり送る。

v1.11.0: 連射除外 (options の burst_window_sec、既定30秒)、撮影日の焼き込み
  (調整WebUIの date_* 設定)、調整WebUIに指定画像の送信ページ /send と
  ハートビート受け口 (POST /heartbeat/<名前>・一覧 /heartbeats) を追加。

v1.10.0: 両パネル同時生成 (options の panels、既定は両方) とパネル別フィード。
  スプールには <写真キー>_gdep.bin / _gdeb.bin が混在し、/feed/list.txt は
  現行ファーム互換のため gdep のみ、/feed/<パネル名>/list.txt でパネル別一覧を返す。
  ack の期待台数はパネル別 (pull_expected_devices / pull_expected_devices_gdeb)。
  push 先は esp32_url の 'URL|パネル' サフィックスでパネルを指定できる。

v1.3.0: 配送方式 pull (ESP32が取りに来る) と到達不能アラートを追加。
  - pull: 変換済み bin を /data/spool に置き、フィードサーバー (feed_port) で
    /feed/list.txt, /feed/<name>.bin, /feed/ack を提供する。ESP32ファーム v2.4 の
    プル型クライアントと組み合わせる。
  - アラート: push時は ESP32 の /api/status を定期確認し、連続失敗が
    alert_after_failures 回に達したら HA の通知サービスを呼ぶ (復旧時も通知)。
    pull時はフィードへの最終アクセスからの経過で判定する。

テスト用に環境変数で差し替え可能:
  OPTIONS_FILE (既定 /data/options.json), EPD_STATE_FILE (既定 /data/seen.json),
  EPD_SPOOL_DIR (既定 /data/spool)
"""
import hashlib
import hmac
import json
import os
import re
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bridge  # noqa: E402
try:
    import adjust_ui  # noqa: E402  調整WebUI (失敗しても本体は止めない)
except Exception as _e:  # pragma: no cover
    adjust_ui = None
    print(f"[gphotos-epd-bridge] adjust-ui import failed: {_e}", flush=True)

FEED_STATE = {"last_contact": time.time(), "token": "", "acks": {},
              "expected": 1, "expected_gdeb": 1}


def _set_tz_jst():
    """v1.33 (①): プロセスのローカル時刻を JST に統一する。
    アドオン/単体版は UTC で動くため、strftime 等の localtime 書式が
    そのままでは UTC 表示になっていた。"""
    os.environ["TZ"] = "Asia/Tokyo"
    if hasattr(time, "tzset"):
        time.tzset()

# 帯の基本の設置向き (アドオン設定由来)。main() で opt から設定する。
# フィード経路の帯生成では、運用設定 (ops_settings.json) があれば
# そちらを優先して実配信と同じ向きに解決する (v1.31)
FEED_BASE = {"orientation": "landscape", "portrait_rotate": -90}

# スプール削除 (調整WebUI) のときに ack 待ち帳簿も一緒に消す (v1.16)
if adjust_ui is not None:
    adjust_ui.SPOOL_DELETE_HOOKS.append(
        lambda names: [FEED_STATE["acks"].pop(n, None) for n in names])

# スプール内のファイル名サフィックス -> パネル名 (bridge.py の PANEL_SUFFIX と対応)
PANEL_LIST_SUFFIX = {"gdep073e01": "_gdep.bin", "gdeb0709e01": "_gdeb.bin"}

# v1.38.3: /feed/list.txt で一度に返す件数の上限。端末は先頭から
# 処理して ack で消していくため、先頭から切っても繰り上がりで
# 取りこぼしは起きない。端末側が一覧全文をメモリに保持する負担と、
# 応答サイズを抑えるための上限 (端末の1周期の完了上限は5件)。
FEED_LIST_MAX = 50


# デバイス別変種ファイル (v1.32、⑦): <写真キー>_<パネル接尾>_dv<6字>.bin
_DV_BIN_RE = re.compile(r"_(gdep|gdeb)_dv[0-9a-f]{6}\.bin$")


def panel_of_bin(name: str):
    """ファイル名のパネルサフィックスからパネル名を返す (サフィックス無しは None)。"""
    m = _DV_BIN_RE.search(name)
    if m:
        return "gdep073e01" if m.group(1) == "gdep" else "gdeb0709e01"
    for panel, suffix in PANEL_LIST_SUFFIX.items():
        if name.endswith(suffix):
            return panel
    return None


def is_variant_bin(name: str) -> bool:
    """デバイス別変種ファイルかどうか (v1.32、⑦)。"""
    return bool(_DV_BIN_RE.search(name))


def favorites_txt_body(fav_path: Path) -> bytes:
    """お気に入り一覧 (favorites.json) を /feed/favorites.txt の本文にする。
    端末はプル同期のついでにこれを取得し、自動削除の保護に使う (v1.12)。
    v1.33 (②): 旧名 (ID名) で保存されたお気に入りは、対応表
    (photo_index.json) で撮影日時ベースの新名へ読み替えて返す。"""
    try:
        names = json.loads(fav_path.read_text(encoding="utf-8"))
        names = [str(n) for n in names if isinstance(n, str)]
    except Exception:
        names = []
    index = bridge.load_photo_index(fav_path.parent / bridge.PHOTO_INDEX_NAME)
    if index:
        names = bridge.remap_favorite_names(names, index)
    lines = sorted(n for n in names
                   if n.endswith(".bin") and "/" not in n and "\\" not in n)
    return ("\n".join(lines) + ("\n" if lines else "")).encode()


def _prune_stale_acks(spool: Path):
    """スプールに実在しないファイルの ack 待ち帳簿を掃除する (v1.33、②)。
    bridge の移行掃除で旧形式名ファイルが消えた分をここで落とす。"""
    for name in list(FEED_STATE["acks"]):
        if not (spool / name).is_file():
            FEED_STATE["acks"].pop(name, None)


def feed_list_body(spool: Path, panel: str) -> bytes:
    """指定パネルのファイルだけの /feed/list.txt 本文を作る。
    v1.38.2: 単体版 (run_standalone) と揃え、ディスクに書けず
    メモリ保持中のファイルも一覧に含める。メモリ保持がある名前は
    ディスクのエントリがあってもメモリ側のサイズ・mtime で
    上書きする (内容取得のメモリ優先と意味論を揃え、書きかけの
    0 バイトファイルに実データが隠れないようにする)。
    v1.38.3: エントリ確定後、先頭から最大 FEED_LIST_MAX 件に
    制限する (並び順は従来どおり mtime 昇順)。"""
    _prune_stale_acks(spool)
    suffix = PANEL_LIST_SUFFIX[panel]
    entries = {}  # 名前 -> (サイズ, mtime)
    for f in spool.glob(f"*{suffix}"):
        st = f.stat()
        entries[f.name] = (st.st_size, st.st_mtime)
    for name, size, mt in bridge.mem_blobs_under(spool):
        if name.endswith(suffix):
            entries[name] = (size, mt)
    lines = [f"{name} {size}" for name, (size, _mt) in
             sorted(entries.items(), key=lambda kv: kv[1][1])]
    lines = lines[:FEED_LIST_MAX]
    return ("\n".join(lines) + ("\n" if lines else "")).encode()


def dv_suffix_for(spool: Path, device_id: str):
    """端末にデバイス別 表示設定の変換系の上書きがあれば変種接尾辞
    (bridge.device_variant_suffix) を返し、無ければ None (v1.32、⑦)。
    判定は bridge 側の解決 (別名キー照合) に揃える。"""
    if not device_id:
        return None
    data_dir = spool.parent
    store = bridge.load_device_settings(
        data_dir / bridge.DEVICE_SETTINGS_NAME)
    if not store:
        return None
    hbs = bridge.load_heartbeats(data_dir / bridge.HEARTBEATS_NAME)
    devices = bridge.load_devices(data_dir / bridge.DEVICES_NAME)
    keys = bridge.device_alias_keys(device_id, hbs, devices)
    _k, ent = bridge.device_settings_match(store, keys)
    values = bridge.device_settings_values(ent)
    if any(k in values for k in bridge.DEVICE_SETTINGS_PARAM_KEYS
           + bridge.DEVICE_SETTINGS_ADJ_KEYS):
        return bridge.device_variant_suffix(device_id)
    return None


def panel_for_device(spool: Path, device_id: str, query: str = "") -> str:
    """端末のパネルを判定する (v1.83)。優先順: クエリ ?panel=、
    ハートビートの現在表示ファイル名の接尾 (_gdep/_gdeb)。
    どちらも無ければ従来互換で gdep073e01。
    /feed/list.txt が gdep 固定だったため gdeb 端末へ誤った
    サイズの変種版が配られた事故 (2026-12-24) への対処。"""
    from urllib.parse import parse_qs
    q = parse_qs(query or "")
    panel = (q.get("panel") or [""])[0]
    if panel in PANEL_LIST_SUFFIX:
        return panel
    if device_id:
        hbs = bridge.load_heartbeats(
            spool.parent / bridge.HEARTBEATS_NAME)
        for rec in hbs.values():
            data = (rec or {}).get("data") or {}
            if str(data.get("device_id") or "") != str(device_id):
                continue
            cur = str(data.get("current") or "")
            for name, suffix in PANEL_LIST_SUFFIX.items():
                stem = suffix[:-4]  # "_gdep" / "_gdeb"
                if cur.endswith(stem + ".bin") or (stem + "_dv") in cur:
                    return name
    return "gdep073e01"


def feed_list_body_dv(spool: Path, panel: str, dv: str) -> bytes:
    """デバイス別変種だけの /feed/list.txt 本文を作る (v1.32、⑦)。
    v1.38.2: feed_list_body と同じく、メモリ保持中のファイルも
    含め、メモリ保持がある名前はメモリ側で上書きする。
    v1.38.3: feed_list_body と同じく、先頭から最大 FEED_LIST_MAX
    件に制限する。"""
    _prune_stale_acks(spool)
    suffix = PANEL_LIST_SUFFIX[panel][:-4] + f"_dv{dv}.bin"
    entries = {}  # 名前 -> (サイズ, mtime)
    for f in spool.glob(f"*{suffix}"):
        st = f.stat()
        entries[f.name] = (st.st_size, st.st_mtime)
    for name, size, mt in bridge.mem_blobs_under(spool):
        if name.endswith(suffix):
            entries[name] = (size, mt)
    lines = [f"{name} {size}" for name, (size, _mt) in
             sorted(entries.items(), key=lambda kv: kv[1][1])]
    lines = lines[:FEED_LIST_MAX]
    return ("\n".join(lines) + ("\n" if lines else "")).encode()


def device_url(entry: str) -> str:
    """esp32エントリ 'URL|パネル' から URL 部分を取り出す (状態確認/UI用)。"""
    if "|" in entry:
        url, panel = entry.rsplit("|", 1)
        if panel in bridge.PANELS:
            return url
    return entry


def opt_panels(opt) -> list:
    """変換対象パネル (options の panels)。未設定/不正なら両パネル。"""
    v = opt.get("panels")
    if isinstance(v, str):
        v = split_multi(v)
    chosen = [p for p in bridge.PANELS if v and p in v]
    return chosen or list(bridge.PANELS)


def split_multi(value) -> list:
    """カンマ/改行区切りの複数指定をリスト化する (複数アルバム/複数台ESP32用)。"""
    import re as _re
    if not value:
        return []
    return [s.strip() for s in _re.split(r"[,\n]", str(value)) if s.strip()]


def ha_notify(service: str, title: str, message: str):
    """HA の通知サービスを Supervisor 経由で呼ぶ。トークンが無ければログのみ。"""
    svc = (service or "").strip()
    if svc.startswith("notify."):
        svc = svc[len("notify."):]
    if not svc:
        print(f"[alert] (通知サービス未設定) {title}: {message}", flush=True)
        return
    token = os.environ.get("SUPERVISOR_TOKEN", "")
    if not token:
        print(f"[alert] SUPERVISOR_TOKEN が無いため通知できません: {title}: {message}", flush=True)
        return
    try:
        r = requests.post(
            f"http://supervisor/core/api/services/notify/{svc}",
            headers={"Authorization": f"Bearer {token}"},
            json={"title": title, "message": message}, timeout=15)
        print(f"[alert] notify -> HTTP {r.status_code}: {title}", flush=True)
    except Exception as e:
        print(f"[alert] notify failed: {e}", flush=True)


def _feed_device_context(spool: Path, device_id: str):
    """フィード要求元の端末情報 (ハートビート名, FW版数, 地域設定)。
    ハートビートの device_id (v2.11+) から引く。"""
    data_dir = spool.parent
    hbs = bridge.load_heartbeats(data_dir / bridge.HEARTBEATS_NAME)
    # v1.27: デバイスIDから同一端末の別名全体を候補にして引く
    keys = bridge.device_alias_keys(
        device_id or "", hbs,
        bridge.load_devices(data_dir / bridge.DEVICES_NAME))
    hb_name = next((k for k in keys if k in hbs), None)
    fw = ""
    if hb_name:
        fw = str(((hbs.get(hb_name) or {}).get("data") or {}).get("fw") or "")
    dev_weather = bridge.load_device_weather(
        data_dir / bridge.DEVICE_WEATHER_NAME)
    ent = bridge.device_weather_entry(dev_weather, keys)
    return hb_name, fw, ent


def feed_bin_bytes(spool: Path, name: str, device_id: str = "") -> bytes:
    """デバイスへ返す bin バイト列。v1.22 でサーバー側の帯合成
    (スプライス) を廃止したため、スプール上の基礎データを帯なしの
    まま返す (FW 版数による出し分けもしない)。帯は /feed/weather/
    の専用経路で別に取得し、端末側で写真の上に合成する。"""
    return (spool / name).read_bytes()


def feed_weather_file(spool: Path, key: str, panel: str):
    """デバイス名/ID → その端末の帯ファイル (v1.18天気 / v1.21
    メッセージ)。名前がデバイス別設定に無ければ全体設定の地域で
    作る。帯が不要な設定や予報が取れない場合は None。生成時刻は
    bridge.strip_generated で鮮度 (生成+6時間) を切らさないよう
    進める。メッセージも天気も無いがボードに登録がある場合は、
    期間終了後に端末へ残ったメッセージを消すため無地の帯を返す。
    v1.22: 端末ごとの帯表示が OFF の端末には None を返し、呼び出し
    側でマニフェスト自体を返さない (端末側の鮮度切れで最大6時間
    以内に自動で表示されなくなる)。
    v1.24: 全面モード (band_overlay) で残った帯を消す場合も、無地の
    帯を返すと写真の端が覆われるため None を返す。端末はマニフェスト
    の生成時刻が保管中より新しい場合だけ本体を取得するので、過去の
    生成時刻で消去を届けることはできず、OFF の端末と同じく鮮度
    切れで消える。"""
    data_dir = spool.parent
    try:
        adj = bridge.load_adjust_file(str(data_dir / "adjust.json"), {})
        if not (adj.get("weather") or adj.get("msg_board")):
            return None
        hbs = bridge.load_heartbeats(data_dir / bridge.HEARTBEATS_NAME)
        # v1.27: 問い合わせキー (拠点名 / ハートビート名 / デバイスID /
        # 登録名) から同一端末の別名全体を候補にして照合する。端末が
        # ハートビートURL末尾の名前で問い合わせても、サーバー側の登録が
        # 別名 (旧名やデバイスID) でも同じ帯ファイルにたどり着ける。
        keys = bridge.device_alias_keys(
            key or "", hbs,
            bridge.load_devices(data_dir / bridge.DEVICES_NAME))
        band_devices = bridge.load_band_devices(
            data_dir / bridge.BAND_DEVICES_NAME)
        if not bridge.band_enabled(band_devices, keys):
            return None
        msgs = bridge.load_messages(data_dir / bridge.MESSAGES_NAME)
        msg = (bridge.active_message(msgs, keys)
               if adj.get("msg_board") else None)
        wx = fetched = None
        if (msg is None and adj.get("weather")) or (
                msg is not None and msg.get("merge_weather")
                and adj.get("weather")):
            dev_weather = bridge.load_device_weather(
                data_dir / bridge.DEVICE_WEATHER_NAME)
            ent = bridge.device_weather_entry(dev_weather, keys)
            lat, lon = bridge.device_latlon(
                ent, adj, data_dir / "geocode_cache.json")
            wx, fetched = bridge.current_weather_at(
                lat, lon, data_dir / bridge.WEATHER_LOC_CACHE_NAME,
                max_age=60)  # v1.34: 帯 Pull 時は60秒超のキャッシュを再取得
        blank = (msg is None and wx is None and not adj.get("weather")
                 and adj.get("msg_board") and bool(msgs))
        if blank and adj.get("band_overlay"):
            # 全面モード (v1.24): 無地を返すと写真の端が覆われるため
            # 返さない (鮮度切れで消える。上の docstring 参照)
            return None
        if msg is None and wx is None and not blank:
            # v1.28: 天気が有効なのに予報が取れず帯を返せない場合は
            # サーバーログに残す (端末側は 404 としか分からないため)
            if adj.get("weather"):
                print(f"[feed] weather unavailable ({key}): "
                      "forecast fetch failed and no cache", flush=True)
            return None
        base = int(fetched or 0)
        if msg is not None:
            base = max(base, int(msg["start"]))
        # v1.31: 帯の向きは実配信と同じ解決 (運用設定 > アドオン設定)
        ori, rot = bridge.effective_band_orientation(
            bridge.load_ops_settings(data_dir / "ops_settings.json"),
            FEED_BASE["orientation"], FEED_BASE["portrait_rotate"])
        # v1.32: デバイス別 表示設定 (帯の位置・背景・スタイル・
        # サイズ・向き) があれば、その端末の実効値で帯を作る (⑦)
        ctx = bridge.device_settings_context(
            bridge.load_device_settings(
                data_dir / bridge.DEVICE_SETTINGS_NAME),
            key or "", hbs,
            bridge.load_devices(data_dir / bridge.DEVICES_NAME),
            adj=adj, fit="blur", orientation=ori, rotate=rot,
            aspect="all", panels=[panel], videos="")
        return bridge.band_file_build(
            panel, ctx["adj"], wx=wx, msg=msg, blank=blank,
            generated=bridge.strip_generated(
                base,
                refresh_sec=bridge.weather_refresh_sec(ctx["adj"])),
            orientation=ctx["orientation"],
            portrait_rotate=ctx["rotate"])
    except Exception as e:
        print(f"[feed] weather file failed ({key}): {e}", flush=True)
        return None


_FEED_DEV_LOCK = threading.Lock()


def note_feed_device(spool: Path, device_id: str):
    """フィードへ来た端末のデバイスIDを feed_devices.json に記録する
    (調整WebUIの「デバイス別 天気の地域」でプル型端末を選べるように)。
    書き込みは新規IDか5分以上空いたときだけ。"""
    if not device_id:
        return
    path = spool.parent / bridge.FEED_DEVICES_NAME
    with _FEED_DEV_LOCK:
        cur = bridge.load_json_file(path, {})
        if not isinstance(cur, dict):
            cur = {}
        prev = cur.get(device_id)
        now = time.time()
        if prev is None or now - float(prev or 0) > 300:
            cur[device_id] = now
            try:
                bridge.atomic_write_text(
                    path, json.dumps(cur, ensure_ascii=False))
            except Exception:
                pass


def make_feed_handler(spool: Path):
    class FeedHandler(BaseHTTPRequestHandler):
        timeout = 30  # v1.35 (S4): 接続の読み取りタイムアウト (秒)

        def _authed(self) -> bool:
            tok = FEED_STATE["token"]
            # v1.36 (S5): fail-closed。トークン未設定 (空) は常に
            # 拒否する。比較は定数時間 (hmac.compare_digest)。
            # v1.36.1 (G2): 最小長 16 文字未満の設定トークンも
            # fail-closed で全拒否する。
            if len(tok) < 16:
                return False
            given = self.headers.get("X-API-Token") or ""
            return hmac.compare_digest(given.encode("utf-8"),
                                       tok.encode("utf-8"))

        def _authed_device(self, device_id=None) -> bool:
            # v1.38 (#6 段階A): 端末向け。マスターに加えて、当該
            # 端末の導出トークン (HMAC-SHA256(マスター, device_id))
            # も受理する。DEVICE_AUTH_DERIVED_ONLY=1 (段階D) の
            # ときはマスター受理を止め、導出のみにする。
            # (run_standalone の FeedHandler と同じ実装)
            tok = FEED_STATE["token"]
            if len(tok) < 16:
                return False
            given = self.headers.get("X-API-Token") or ""
            if device_id:
                dt = bridge.device_token(tok, str(device_id))
                if dt and hmac.compare_digest(
                        given.encode("utf-8"), dt.encode("utf-8")):
                    return True
            if bridge.derived_only():
                return False
            return self._authed()

        def _send(self, code: int, body: bytes, ctype: str = "text/plain"):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            path = urlparse(self.path).path
            # v1.38 (#6 段階A): 端末を特定してから端末向け認証を
            # 行う。/devcfg/<id>.json はパス内の id が確実。
            # それ以外は X-Device-Id ヘッダ (無ければマスターのみ)。
            dev_id = self.headers.get("X-Device-Id") or ""
            if path.startswith("/devcfg/") and path.endswith(".json"):
                dev_id = unquote(
                    path[len("/devcfg/"):-len(".json")]) or dev_id
            if not self._authed_device(dev_id):
                self._send(403, b"forbidden")
                return
            note_feed_device(spool, self.headers.get("X-Device-Id") or "")
            if path.startswith("/feed/weather/"):
                # 天気ファイルの専用経路 (v1.18)。list.txt には含めない
                # (旧ファームが写真と誤認しないため)。名前が不明なら
                # 全体設定の地域の天気ファイルを返す
                FEED_STATE["last_contact"] = time.time()
                rest = path[len("/feed/weather/"):]
                q = parse_qs(urlparse(self.path).query)
                panel = (q.get("panel") or ["gdep073e01"])[0]
                if panel not in PANEL_LIST_SUFFIX:
                    panel = "gdep073e01"
                if rest.endswith(".json"):
                    raw_key, kind = rest[:-len(".json")], "json"
                elif rest.endswith(".bin"):
                    raw_key, kind = rest[:-len(".bin")], "bin"
                else:
                    self._send(404, b"not found")
                    return
                # v1.27: パーセント符号化 (FW v2.18) と生UTF-8 (旧FW) の
                # どちらの名前でも復号して照合する
                key = bridge.decode_path_name(raw_key)
                if not key or "/" in key or "\\" in key:
                    self._send(404, b"not found")
                    return
                wfile = feed_weather_file(spool, key, panel)
                if wfile is None:
                    self._send(404, b"no weather")
                    return
                if kind == "json":
                    info = bridge.weather_file_parse(wfile)
                    _adj = bridge.load_adjust_file(
                        str(spool.parent / "adjust.json"), {})
                    manifest = {
                        "version": bridge.WEATHER_FILE_VERSION,
                        "panel": info["panel"], "pos": info["pos"],
                        "height": info["height"],
                        "rowbytes": info["rowbytes"],
                        "generated": info["generated"],
                        # v1.30: 予報の有効期限 (時間)。FW v2.21+ は
                        # 鮮度判定をこの値に従わせる
                        "valid_hours": bridge.weather_valid_hours(_adj),
                        "size": len(wfile),
                        "md5": hashlib.md5(wfile).hexdigest(),
                    }
                    self._send(200, json.dumps(manifest, separators=(",", ":")).encode(),
                               "application/json")
                else:
                    self._send(200, wfile, "application/octet-stream")
                return
            if path == "/feed/list.txt":
                # 従来経路は現行ファーム (gdep表示専用) 互換のため gdep のみ返す。
                # サフィックス無しの旧ファイルは一覧に出さない。
                # v1.32: 表示設定の上書きがある端末には変種の一覧を返す (⑦)
                FEED_STATE["last_contact"] = time.time()
                dev = self.headers.get("X-Device-Id") or ""
                panel = panel_for_device(
                    spool, dev, urlparse(self.path).query)
                dv = dv_suffix_for(spool, dev)
                if dv:
                    self._send(200, feed_list_body_dv(spool, panel, dv))
                else:
                    self._send(200, feed_list_body(spool, panel))
                return
            if path == "/feed/favorites.txt":
                # お気に入り同期 (v1.12)。favorites.json はデータ置き場の直下
                # (スプールの親) にある。ファイルが無ければ空の一覧を返す。
                FEED_STATE["last_contact"] = time.time()
                self._send(200, favorites_txt_body(spool.parent / "favorites.json"))
                return
            if path.startswith("/feed/") and path.endswith("/list.txt"):
                panel = path[len("/feed/"):-len("/list.txt")]
                if panel in PANEL_LIST_SUFFIX:
                    FEED_STATE["last_contact"] = time.time()
                    # v1.32: 表示設定の上書きがある端末には変種の一覧 (⑦)
                    dv = dv_suffix_for(
                        spool, self.headers.get("X-Device-Id") or "")
                    if dv:
                        self._send(200, feed_list_body_dv(spool, panel, dv))
                    else:
                        self._send(200, feed_list_body(spool, panel))
                    return
            if path.startswith("/devcfg/") and path.endswith(".json"):
                # 遠隔設定配信 (v1.29)。予約が無い端末には 404 を返し、
                # 端末は「新しい設定なし」として無視する。
                dev_id = unquote(path[len("/devcfg/"):-len(".json")])
                if dev_id and "/" not in dev_id and "\\" not in dev_id:
                    FEED_STATE["last_contact"] = time.time()
                    with bridge.DEVCFG_LOCK:
                        cfgs = bridge.load_device_configs(
                            spool.parent / bridge.DEVCFG_NAME)
                    entry = cfgs.get(dev_id)
                    if entry and int(entry.get("version") or 0) > 0:
                        # v1.32: サーバー側のデバイス別設定の写し (srv)
                        # も併せて返す (⑧)
                        srv = bridge.srv_payload(
                            bridge.load_device_settings(
                                spool.parent / bridge.DEVICE_SETTINGS_NAME),
                            dev_id,
                            bridge.load_heartbeats(
                                spool.parent / bridge.HEARTBEATS_NAME),
                            bridge.load_devices(
                                spool.parent / bridge.DEVICES_NAME))
                        self._send(200, bridge.devcfg_body(entry, srv=srv),
                                   "application/json")
                        return
                self._send(404, b"not found")
                return
            if path.startswith("/cert/") and path.endswith(".json"):
                # 証明書自動更新 (v1.39)。run_standalone と同じ。
                dev_id = unquote(path[len("/cert/"):-len(".json")])
                if dev_id and "/" not in dev_id and "\\" not in dev_id:
                    if not self._authed_device(dev_id):
                        self._send(403, b"forbidden")
                        return
                    FEED_STATE["last_contact"] = time.time()
                    pub = bridge.cert_public(spool.parent, dev_id)
                    if pub is not None:
                        # 端末の簡易 JSON 読み (jsonStrField) は
                        # "key":"value" (空白なし) 前提のため compact 必須
                        self._send(200, json.dumps(
                            pub, separators=(",", ":")).encode("utf-8"),
                                   "application/json")
                        return
                self._send(404, b"not found")
                return
            if path.startswith("/feed/"):
                name = unquote(path[len("/feed/"):])
                target = spool / name
                if name and "/" not in name and "\\" not in name and target.is_file() and target.suffix == ".bin":
                    FEED_STATE["last_contact"] = time.time()
                    self._send(200, feed_bin_bytes(
                        spool, name, self.headers.get("X-Device-Id") or ""),
                        "application/octet-stream")
                    return
            self._send(404, b"not found")

        def do_POST(self):
            path = urlparse(self.path).path
            if path == "/devcfg_ack":
                # 遠隔設定の適用結果 (v1.29)。device_configs.json の
                # applied_* に記録し、調整WebUIの画面で確認できる。
                # v1.38 (#6 段階A): 認証は本文の device_id で特定
                # する端末向け (マスターまたは当該端末の導出)。
                # そのため認証より先に本文を読む。
                length = int(self.headers.get("Content-Length", 0))
                if length > 4096:  # v1.35 (S4): 本文の上限
                    self._send(413, b"too large")
                    return
                try:
                    req = json.loads(self.rfile.read(length) or b"{}")
                except Exception:
                    self._send(400, b"bad json")
                    return
                dev_id = str(req.get("device_id") or "")
                if not dev_id or "/" in dev_id or "\\" in dev_id:
                    self._send(400, b"bad device_id")
                    return
                if not self._authed_device(dev_id):
                    self._send(403, b"forbidden")
                    return
                note_feed_device(
                    spool, self.headers.get("X-Device-Id") or "")
                FEED_STATE["last_contact"] = time.time()
                cpath = spool.parent / bridge.DEVCFG_NAME
                with bridge.DEVCFG_LOCK:
                    cfgs = bridge.load_device_configs(cpath)
                    entry = cfgs.get(dev_id) or {"version": 0, "config": {}}
                    entry["applied_version"] = int(req.get("version") or 0)
                    entry["applied_status"] = str(req.get("status") or "")[:40]
                    entry["applied_detail"] = str(req.get("detail") or "")[:200]
                    entry["applied_at"] = time.time()
                    cfgs[dev_id] = entry
                    bridge.save_device_configs(cpath, cfgs)
                print(f"[devcfg] ack {dev_id}: v{entry['applied_version']} "
                      f"{entry['applied_status']}", flush=True)
                self._send(200, b'{"ok":true}', "application/json")
                return
            if path == "/cert_ack":
                # 証明書自動更新の端末応答 (v1.39)。run_standalone と同じ。
                length = int(self.headers.get("Content-Length", 0))
                if length > 16384:
                    self._send(413, b"too large")
                    return
                try:
                    req = json.loads(self.rfile.read(length) or b"{}")
                except Exception:
                    self._send(400, b"bad json")
                    return
                dev_id = str(req.get("device_id") or "")
                if not dev_id or "/" in dev_id or "\\" in dev_id:
                    self._send(400, b"bad device_id")
                    return
                if not self._authed_device(dev_id):
                    self._send(403, b"forbidden")
                    return
                FEED_STATE["last_contact"] = time.time()
                res = bridge.cert_handle_ack(spool.parent, dev_id, req)
                self._send(200, json.dumps(
                    res, separators=(",", ":")).encode("utf-8"),
                           "application/json")
                return
            # v1.38 (#6 段階A): それ以外の POST は X-Device-Id で
            # 特定する端末向け認証 (ヘッダが無ければマスターのみ)。
            if not self._authed_device(
                    self.headers.get("X-Device-Id") or ""):
                self._send(403, b"forbidden")
                return
            note_feed_device(spool, self.headers.get("X-Device-Id") or "")
            if path == "/feed/ack":
                length = int(self.headers.get("Content-Length", 0))
                if length > 4096:  # v1.35 (S4): 本文の上限 (ファイル名のみ)
                    self._send(413, b"too large")
                    return
                name = self.rfile.read(length).decode("utf-8", "replace").strip()
                target = spool / name
                if name and "/" not in name and "\\" not in name and target.is_file():
                    FEED_STATE["last_contact"] = time.time()
                    dev = self.headers.get("X-Device-Id") or "unknown"
                    # 期待台数はファイルのパネル別に数える (gdeb は専用設定)
                    # v1.32: デバイス別変種は対象端末しか取得しないため
                    # 期待台数は 1 (⑦)
                    if is_variant_bin(name):
                        expected = 1
                    elif panel_of_bin(name) == "gdeb0709e01":
                        expected = FEED_STATE["expected_gdeb"]
                    else:
                        expected = FEED_STATE["expected"]
                    got = FEED_STATE["acks"].setdefault(name, set())
                    got.add(dev)
                    if len(got) < expected:
                        print(f"[feed] ack: {name} from {dev} ({len(got)}/{expected} 台)", flush=True)
                        self._send(200, b"ok")
                        return
                    FEED_STATE["acks"].pop(name, None)
                    target.unlink()
                    preview = spool / (name[:-4] + "_preview.png")
                    if preview.is_file():
                        preview.unlink()
                    print(f"[feed] ack: {name} (全 {expected} 台が取得、spool から削除)", flush=True)
                    self._send(200, b"ok")
                    return
                self._send(404, b"unknown file")
                return
            self._send(404, b"not found")

        def log_message(self, *args):
            pass

    return FeedHandler


def start_feed_server(spool: Path, port: int, token: str):
    spool.mkdir(parents=True, exist_ok=True)
    FEED_STATE["token"] = token or ""
    FEED_STATE["last_contact"] = time.time()
    server = ThreadingHTTPServer(("0.0.0.0", port), make_feed_handler(spool))
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    print(f"[feed] serving {spool} on port {port} (auth {'on' if token else 'OFF'})", flush=True)
    return server


def monitor_loop(opt: dict, ops_path=None):
    """到達不能の検知と HA 通知。push: /api/status 監視 / pull: フィード最終接触で判定。

    v1.19: しきい値 (alert_after_failures) と通知サービス
    (alert_notify_service) は、運用設定 (ops_settings.json) に指定が
    あればそちらを優先し、チェックのたびに読み直す (再起動なしで反映)。
    しきい値が 0 の間は判定せず、失敗カウンタと通知済み状態をリセット
    する (後から有効化しても過去の失敗を持ち越さない)。"""
    base_threshold = int(opt.get("alert_after_failures", 3))
    base_service = opt.get("alert_notify_service") or ""
    mode = opt.get("delivery_mode", "push")
    esp32_urls = [device_url(u) for u in split_multi(opt.get("esp32_url"))]
    token = opt.get("api_token") or ""
    interval_min = int(opt.get("interval_minutes", 60))
    fails = 0
    alerted = False
    disabled_noted = False
    while True:
        time.sleep(120)
        ops = bridge.load_ops_settings(ops_path) if ops_path else {}
        threshold = ops.get("alert_after_failures", base_threshold)
        service = ops.get("alert_notify_service", base_service)
        if threshold <= 0:
            if not disabled_noted:
                print("[alert] disabled (alert_after_failures=0)", flush=True)
                disabled_noted = True
            fails = 0
            alerted = False
            continue
        disabled_noted = False
        oks = []
        details = []
        if mode in ("pull", "both"):
            # v1.56: GAS 経由のアクセスも生存に数える (GAS ミラーが
            # gas_feed_contact.json に最終アクセス時刻を残す)
            last_contact = FEED_STATE["last_contact"]
            if ops_path:
                try:
                    _cj = json.loads(bridge.read_text_with_fallback(
                        ops_path.parent / bridge.GAS_CONTACT_NAME))
                    last_contact = max(last_contact,
                                       float(_cj.get("ts") or 0))
                except Exception:
                    pass
            silent_min = (time.time() - last_contact) / 60.0
            limit_min = max(180.0, interval_min * 3.0)
            oks.append(silent_min <= limit_min)
            details.append(f"フィードへの最終アクセスから {silent_min:.0f} 分 (上限 {limit_min:.0f} 分)")
        if mode in ("push", "both"):
            headers = {"X-API-Token": token} if token else {}
            down = []
            for u in esp32_urls:
                try:
                    r = requests.get(u.rstrip("/") + "/api/status", headers=headers, timeout=15)
                    if r.status_code != 200:
                        down.append(f"{u} (HTTP {r.status_code})")
                except Exception as e:
                    down.append(f"{u} ({e})")
            oks.append(not down)
            details.append("到達不可: " + ", ".join(down) if down else f"全 {len(esp32_urls)} 台 OK")
        ok = all(oks)
        detail = " / ".join(details)
        if ok:
            if alerted:
                ha_notify(service, "電子ペーパーフレーム復旧",
                          f"フレームへの到達が回復しました ({detail})")
                alerted = False
            fails = 0
        else:
            fails += 1
            print(f"[alert] unreachable check {fails}/{threshold}: {detail}", flush=True)
            if fails >= threshold and not alerted:
                ha_notify(service, "電子ペーパーフレーム到達不能",
                          f"フレームに到達できません ({detail})。電源・Wi-Fi・DDNS設定を確認してください。")
                alerted = True


def cert_loop(data_dir: Path):
    """証明書自動更新の定期駆動 (v1.39)。run_standalone と同じ。"""
    while True:
        try:
            bridge.cert_tick(data_dir)
        except Exception as e:
            print(f"[cert] tick error: {e}", flush=True)
        time.sleep(600)


def hb_alert_loop(opt: dict, data_dir: Path, ops_path=None):
    """ハートビート途絶アラート (v1.29)。heartbeats.json の最終受信が
    hb_alert_hours (アドオンオプション、既定26時間) を超えた端末を
    1回だけ HA 通知する。新しい受信があればリセットし、再び途絶
    したら改めて通知する。通知サービスは失敗通知と同じ解決
    (運用設定 > アドオンオプション) を使う。"""
    try:
        hours = float(opt.get("hb_alert_hours", 26) or 26)
    except Exception:
        hours = 26.0
    if hours <= 0:
        print("[hb-alert] disabled (hb_alert_hours<=0)", flush=True)
        return
    base_service = opt.get("alert_notify_service") or ""
    alerted = {}  # 名前 -> 通知した時点の最終受信epoch
    while True:
        time.sleep(120)
        try:
            hbs = bridge.load_heartbeats(data_dir / bridge.HEARTBEATS_NAME)
            ops = bridge.load_ops_settings(ops_path) if ops_path else {}
            service = ops.get("alert_notify_service", base_service)
            now = time.time()
            stale = dict(bridge.hb_stale_devices(hbs, now, hours))
            for name, at in stale.items():
                if alerted.get(name) == at:
                    continue
                alerted[name] = at
                silent_h = (now - at) / 3600.0
                ha_notify(service, "電子ペーパーフレーム ハートビート途絶",
                          f"{name} から {silent_h:.0f} 時間ハートビートが"
                          f"届いていません (しきい値 {hours:.0f} 時間)。"
                          "電源・Wi-Fiを確認してください。")
            for name in list(alerted):
                if name not in stale:
                    del alerted[name]
        except Exception as e:
            print(f"[hb-alert] check failed: {e}", flush=True)


def make_argv(opt, state_path, spool_dir):
    """bridge.py 引数を組み立てる (v1.16: 単一プロセス構成)。

    配送先は push (esp32) と pull (out-dir) の両方を渡し、基本の配送方式は
    --delivery-mode で渡す。運用設定 (ops_settings.json) があれば bridge が
    毎サイクルそちらを優先する。"""
    rotate = int(opt.get("portrait_rotate", -90))
    if rotate not in (90, -90):
        rotate = -90
    argv = ["bridge.py", "--source", "shared"]
    for u in split_multi(opt.get("album_url")):
        argv += ["--url", u]
    for p in opt_panels(opt):
        argv += ["--panel", p]
    argv += [
        "--token", opt.get("api_token") or "",
        "--fit", opt.get("fit", "blur"),
        "--orientation", opt.get("orientation", "landscape"),
        "--portrait-rotate", str(rotate),
        "--videos", opt.get("videos", "skip"),
        "--burst-window-sec", str(int(opt.get("burst_window_sec", 30))),
        "--limit", str(int(opt.get("limit_per_cycle", 5))),
        "--spool-limit", str(int(opt.get("spool_limit", 0))),
        "--mode", opt.get("mode", "new"),
        "--aspect", opt.get("aspect", "all"),
        "--newest", str(int(opt.get("newest_per_cycle", 3))),
        "--random-count", str(int(opt.get("random_per_cycle", 2))),
        "--adjust-file", str(Path(state_path).with_name("adjust.json")),
        "--state", state_path,
        "--peer-url", opt.get("peer_url") or "",
        "--peer-token", opt.get("peer_token") or "",
        "--peer-auth-header", opt.get("peer_auth_header") or "",
        "--interval", str(int(opt.get("interval_minutes", 60)) * 60),
        "--delivery-mode", opt.get("delivery_mode", "push"),
        "--ops-file", str(Path(state_path).with_name("ops_settings.json")),
        "--out-dir", str(spool_dir),
    ]
    for u in split_multi(opt.get("esp32_url")):
        argv += ["--esp32", u]
    if opt.get("batch_upload", True):
        argv.append("--batch")
    if opt.get("direct_draw", False):
        argv.append("--direct")
    return argv


def _check_version_against_config():
    """バージョン表示の出所 (bridge.VERSION) とアドオンの config.yaml の
    version が食い違っていないか、見つけられる場合だけ確認して警告する
    (v1.20)。実コンテナでは config.yaml は見えないので、その場合は
    何もしない (リポジトリ配置でのみ効く保険)。"""
    try:
        import re as _re
        here = Path(__file__).resolve()
        for cand in (here.parents[2] / "config.yaml",
                     here.parent / "config.yaml"):
            if cand.is_file():
                m = _re.search(r"(?m)^version:\s*\"?([0-9][^\s\"]*)",
                               cand.read_text(encoding="utf-8"))
                if m and m.group(1) != bridge.VERSION:
                    print(f"[gphotos-epd-bridge] WARNING: version mismatch: "
                          f"bridge.VERSION={bridge.VERSION} vs "
                          f"config.yaml={m.group(1)}", flush=True)
                return
    except Exception:
        pass


def main():
    _set_tz_jst()  # v1.33 (①): 時刻表示を JST に統一する
    _check_version_against_config()
    options_path = os.environ.get("OPTIONS_FILE", "/data/options.json")
    state_path = os.environ.get("EPD_STATE_FILE", "/data/seen.json")
    spool_dir = Path(os.environ.get("EPD_SPOOL_DIR", "/data/spool"))
    with open(options_path, encoding="utf-8") as f:
        opt = json.load(f)

    # v1.31: フィード経路の帯生成で使う基本の設置向き
    FEED_BASE["orientation"] = opt.get("orientation", "landscape")
    try:
        _brot = int(opt.get("portrait_rotate", -90))
    except (TypeError, ValueError):
        _brot = -90
    FEED_BASE["portrait_rotate"] = _brot if _brot in (90, -90) else -90

    # v1.40.11: 端末別トークン段階C (HA 側)。options の push_device_token を
    # bridge.push_uses_derived() が読む環境変数へ写す。未設定なら master
    # (従来動作)。derived にすると HA からの Push も端末別トークンになる。
    os.environ["PUSH_DEVICE_TOKEN"] = (
        str(opt.get("push_device_token") or "master").strip().lower())

    # v1.45: 端末別トークン段階D (HA 側)。options の
    # device_auth_derived_only を bridge.derived_only() が読む環境変数
    # へ写す。true にすると端末向けの受け口でマスタートークンの受理
    # を止め、端末ごとの導出トークンだけにする。
    os.environ["DEVICE_AUTH_DERIVED_ONLY"] = (
        "1" if opt.get("device_auth_derived_only") else "0")

    # v1.46: 主系/待機系の指定。options の peer_role を
    # bridge.peer_role_config() が読む環境変数へ写す。auto (既定) は
    # 従来どおり (報告側は待機系+フェイルオーバー)。primary にすると
    # このサーバーが主系になり、連携先は待機系 (PEER_ROLE=standby)
    # に設定する。
    os.environ["PEER_ROLE"] = (
        str(opt.get("peer_role") or "auto").strip().lower())

    # v1.56: GAS ミラー。options の gas_* を bridge.gas_mirror_loop
    # が読む環境変数へ写す。
    os.environ["GAS_MIRROR"] = "1" if opt.get("gas_mirror") else "0"
    os.environ["GAS_FEED_URL"] = str(opt.get("gas_feed_url") or "").strip()
    os.environ["GAS_ADMIN_SECRET"] = \
        str(opt.get("gas_admin_secret") or "").strip()
    # v1.82: GAS ミラーの担当範囲 (例 exclude-dv92af2d)。
    os.environ["GAS_MIRROR_OWNER"] = \
        str(opt.get("gas_mirror_owner") or "").strip()

    # v1.45: 通知 Webhook の汎用化。notify_webhook があれば
    # NOTIFY_WEBHOOK_URL へ、従来の discord_webhook は互換として
    # DISCORD_WEBHOOK_URL へ写す (解決の優先順位は bridge 側)。
    if str(opt.get("notify_webhook") or "").strip():
        os.environ["NOTIFY_WEBHOOK_URL"] = \
            str(opt.get("notify_webhook")).strip()
    if str(opt.get("discord_webhook") or "").strip():
        os.environ["DISCORD_WEBHOOK_URL"] = \
            str(opt.get("discord_webhook")).strip()

    # v1.26: 未設定でも終了しない。未設定の機能だけを止め、調整WebUI・
    # フィード・監視は通常どおり起動する (設定は次回起動から反映)。
    album_urls = split_multi(opt.get("album_url"))
    if not album_urls:
        print("[gphotos-epd-bridge] WARNING: album_url が未設定です。"
              "写真の取得・変換は行いませんが、調整WebUIとフィードは起動します。"
              "アドオンの「設定」タブで入力すると次回起動から有効になります。", flush=True)
    if not split_multi(opt.get("esp32_url")):
        print("[gphotos-epd-bridge] WARNING: esp32_url が未設定です。"
              "Push送信は行いません (pull配信は利用できます)。", flush=True)
    if len(opt.get("api_token") or "") < 16:
        # v1.35 (S2): トークン未設定ではフィード・調整WebUIの認証が
        # 全開放になってしまうため、起動を拒否する
        # v1.36.1 (G2): 最小長 16 文字未満のトークンも起動拒否する
        print("[gphotos-epd-bridge] ERROR: api_token が未設定か短すぎ"
              "ます (16文字以上必要です)。認証なしでは起動できない"
              "ため終了します。アドオンの「設定」タブで api_token を"
              "設定してください。", flush=True)
        sys.exit(1)

    mode = opt.get("delivery_mode", "push")
    threading.Thread(
        target=monitor_loop,
        args=(opt, Path(state_path).with_name("ops_settings.json")),
        daemon=True).start()
    threading.Thread(
        target=hb_alert_loop,
        args=(opt, Path(state_path).parent,
              Path(state_path).with_name("ops_settings.json")),
        daemon=True).start()
    threading.Thread(
        target=cert_loop, args=(Path(state_path).parent,),
        daemon=True).start()
    # v1.56: GAS ミラー (gas_mirror オプションで有効化)。待機系でも
    # スプールは連携ミラーで保たれるため、役割に関係なく回す。
    threading.Thread(
        target=bridge.gas_mirror_loop,
        args=(Path(state_path).parent, spool_dir,
              Path(state_path).with_name("ops_settings.json")),
        daemon=True).start()

    if adjust_ui is not None:
        try:
            _rot = int(opt.get("portrait_rotate", -90))
            adjust_ui.start_adjust_ui(
                int(opt.get("adjust_port", 8767)), split_multi(opt.get("album_url")),
                str(Path(state_path).with_name("adjust.json")), opt.get("api_token") or "",
                {"panel": opt.get("panel", "gdep073e01"),
                 "orientation": opt.get("orientation", "landscape"),
                 "portrait_rotate": _rot if _rot in (90, -90) else -90,
                 # v1.15: 今すぐ配信が通常サイクルと同じ state キーと候補を
                 # 再現するために、サイクル設定も渡す
                 "fit": opt.get("fit", "blur"),
                 "videos": opt.get("videos", "skip"),
                 "aspect": opt.get("aspect", "all"),
                 "panels": opt_panels(opt),
                 "burst_window_sec": int(opt.get("burst_window_sec", 30)),
                 # v1.16: 運用設定の基本値と /remote の差分比較用に、
                 # アドオン設定の対応値も渡す
                 "interval_minutes": int(opt.get("interval_minutes", 60)),
                 "limit_per_cycle": int(opt.get("limit_per_cycle", 5)),
                 "mode": opt.get("mode", "new"),
                 "newest_per_cycle": int(opt.get("newest_per_cycle", 3)),
                 "random_per_cycle": int(opt.get("random_per_cycle", 2)),
                 "delivery_mode": mode,
                 "pull_expected_devices": int(opt.get("pull_expected_devices", 1)),
                 "pull_expected_devices_gdeb": int(opt.get("pull_expected_devices_gdeb", 1)),
                 "feed_port": int(opt.get("feed_port", 8766)),
                 "adjust_port": int(opt.get("adjust_port", 8767)),
                 # v1.19: 運用設定の基本値 (失敗通知) として渡す
                 "alert_after_failures": int(opt.get("alert_after_failures", 3)),
                 "alert_notify_service": opt.get("alert_notify_service") or ""},
                # パネルサフィックス付きのまま渡す (指定送信でパネル判定に使う)
                devices=split_multi(opt.get("esp32_url")),
                presets_path=str(Path(state_path).with_name("presets.json")),
                peer_url=opt.get("peer_url") or "",
                peer_token=opt.get("peer_token") or "",
                peer_auth_header=opt.get("peer_auth_header") or "",
                # v1.41: 報告+キュー方式の報告側 (peer_report=true で有効)
                peer_report=bool(opt.get("peer_report")),
                # v1.42: 障害通知の Webhook。v1.45 で汎用化:
                # notify_webhook を優先し、discord_webhook は互換
                discord_webhook=(opt.get("notify_webhook")
                                 or opt.get("discord_webhook") or ""))
        except Exception as e:
            print(f"[gphotos-epd-bridge] adjust-ui start FAILED: {e}", flush=True)

    # フィードサーバー (v1.16): 基本の配送方式が pull/both のときは即時起動。
    # push のみで起動した場合でも、運用設定で後から pull/both に切り替えたら
    # 監視スレッドが遅延起動する (再起動なしで pull が使えるように)。
    FEED_STATE["expected"] = max(1, int(opt.get("pull_expected_devices", 1)))
    FEED_STATE["expected_gdeb"] = max(1, int(opt.get("pull_expected_devices_gdeb", 1)))
    feed_lock = threading.Lock()
    feed_on = {"started": False}

    def ensure_feed_server():
        with feed_lock:
            if feed_on["started"]:
                return
            start_feed_server(spool_dir, int(opt.get("feed_port", 8766)),
                              opt.get("api_token") or "")
            feed_on["started"] = True

    if mode in ("pull", "both"):
        ensure_feed_server()

    ops_path = Path(state_path).with_name("ops_settings.json")

    def ops_feed_watch():
        while True:
            time.sleep(30)
            try:
                eff = bridge.load_ops_settings(ops_path).get(
                    "delivery_mode", mode)
                if eff in ("pull", "both"):
                    ensure_feed_server()
            except Exception:
                pass

    threading.Thread(target=ops_feed_watch, daemon=True).start()

    argv = make_argv(opt, state_path, spool_dir)
    # v1.42: 待機系ゲート。報告スレッドが書く役割ファイルで配信を制御
    argv += ["--delivery-role-file",
             str(Path(state_path).with_name("peer_role.json"))]
    print(f"[gphotos-epd-bridge] start: delivery={mode} fit={opt.get('fit')} "
          f"orientation={opt.get('orientation')} interval={opt.get('interval_minutes')}min "
          f"limit={opt.get('limit_per_cycle')} mode={opt.get('mode')} "
          f"panels={','.join(opt_panels(opt))}", flush=True)
    if not album_urls:
        # v1.26: アルバム未設定では bridge の変換ループを起動せず、
        # 調整WebUI・フィード・監視スレッドだけを動かし続ける
        print("[gphotos-epd-bridge] album_url 未設定のため待機します "
              "(調整WebUI・フィードは動作中)", flush=True)
        while True:
            time.sleep(3600)
    sys.argv = argv
    bridge.main()


if __name__ == "__main__":
    main()
