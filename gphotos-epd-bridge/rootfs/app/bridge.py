#!/usr/bin/env python3
"""
GDEP073E01 (800x480, 7色) 電子ペーパー用 Googleフォト中継ブリッジ v2

中継機 (Home Assistantホスト / PC等) で動き、
  1. 共有アルバム (またはフォルダ) から写真を取得する
  2. 向き・比率を整えて 800x480・7色・192,000 byte の .bin に変換する
  3. ESP32ファームの /upload か /api/draw へ送る

v2での調整 (実アルバム 301件の内訳: 縦長222 / 横長79 / 動画26 を実測して設計):
  - 動画: 埋め込みデータの動画情報フィールドで判別し、既定はスキップ
           (--videos poster でポスター画像を表示、フォルダの動画は ffmpeg があれば1秒地点のフレーム)
  - 縦長/横長: 既定は「ぼかし背景で全面フィット」(--fit blur)。写真を一切切り取らない。
           --fit fit   = 白背景に全体フィット (余白は白)
           --fit crop  = 従来の中央切り抜き (縦長写真は半分以上が切れるので非推奨)
  - 設置向き: --orientation portrait で縦設置向け (480x800で組んでから回転して送る)
           上下が逆になったら --portrait-rotate 90 に変える
  - EXIF回転を適用 (フォルダ取り込み時)
  - 変換設定 (fit/orientation) が変わったら同じ写真でも送り直す (stateキーに設定を含む)
  - --out-dir の時はプレビューPNGも一緒に保存する
  - 両パネル同時生成 (v1.10): --panel は複数指定可 (省略時は両パネル)。
    out-dir のファイル名は <写真キー>_gdep.bin / _gdeb.bin (+ _preview.png)。
    push 先は 'URL|パネル' でパネルを指定でき、そのパネルのデータだけを送る

v1.17 での追加:
  - デバイス別アルバム: データ置き場の device_albums.json で Push 送信先
    (esp32エントリ文字列) ごとにアルバム (共有URL / フォルダパスを混在可)
    を指定でき、その端末にはそのアルバムの写真だけを送る。未指定の端末と
    pull は既定のアルバムを使う (pull はフィード取得時に端末を識別でき
    ないため共通アルバムのまま)
  - 撮影場所の重ね表示: 調整値 date_place が ON のとき、EXIF GPS から
    逆ジオコーディング (Nominatim) で市区町村レベルの地名を求め、撮影日と
    同じ設定 (位置・サイズ・色) で重ねる。結果は geocode_cache.json に
    キャッシュする。GPS が無い写真では何も出さない
  - 天気予報の帯パッチ: 調整値 weather が ON のとき、変換では帯 (画面の
    上端/下端) の土台 (無地) だけを用意し、配信の直前に Open-Meteo の
    今日・明日の予報を帯の行範囲だけ描いて bin に差し替える。写真本体は
    再変換しない。スプールには土台のまま (天気なし) で保持し、pull は
    フィード送信時にパッチする。天気は weather_cache.json に30分キャッシュ

v1.18 での追加:
  - 天気のデバイス側合成: ファームウェア v2.11 以上の端末には、帯だけを
    描いた「天気ファイル」を写真とは別に配り、端末が描画直前に帯の行へ
    上書き合成する。サーバーはハートビートのFW版数で判別し、v2.11 未満
    (判別できない場合も) には従来のサーバー側差し替えを続ける。二重に
    天気を付けることはない。Push では内容が変わったときだけ天気ファイルを
    単独送信し、Pull では /feed/weather/<デバイス名>.bin と .json
    (マニフェスト) の専用経路で端末が取得する。鮮度は生成時刻から6時間
  - デバイス別の天気の地域: データ置き場の device_weather.json で端末
    ごとに住所を設定でき、Nominatim の前方検索で緯度経度へ変換して
    geocode_cache.json にキャッシュする。未設定の端末は全体の緯度経度を
    使う。天気取得のキャッシュは地域ごとに分ける (weather_loc_cache.json)

v1.21 での追加:
  - メッセージボード: データ置き場の messages.json に「文字・表示期間
    (開始/終了)・対象端末・天気マージ可否」を複数登録でき、調整値
    msg_board が ON の間、期間中のメッセージが天気の帯の代わりに表示
    される (期間が終われば天気に戻る)。帯の確保は天気 ON または
    メッセージボード ON のとき。配信経路は天気ファイルと同じ (FW
    v2.11+ は帯ファイル、未満はサーバー側差し替え、pull は
    /feed/weather/ 経路) で、帯ファイルの生成時刻は鮮度 (生成+6時間)
    を切らさないよう WEATHER_REFRESH_SEC 刻みで更新して再送する

v1.22 での変更:
  - 帯のサーバー側合成 (スプライス) を廃止し、帯は常に ESP32 側で
    写真の上に重ねて合成する方式に一本化した。サーバー側で帯を合成
    した写真は、変換時点の古い予報が表示され続ける問題があったため。
    全ての配信経路 (通常サイクル・今すぐ配信・指定送信・プレビュー
    配信・pull フィード応答) で写真は帯なし (変換時に確保した無地の
    帯地のまま) で送り、FW 版数による出し分けも廃止した。帯ファイル
    (EWX1、形式不変) は帯合成に対応する FW v2.11 以上で、かつ端末別
    設定が ON の端末にだけ送る。v2.11 未満の端末には帯を送らない
    (帯を表示するにはファームウェア更新が必要)。画面上のプレビュー
    だけは、端末で合成した後の見た目を示すシミュレーションとして
    従来どおり合成した画像を表示する (配信物ではない)
  - 端末ごとの帯表示 ON/OFF: データ置き場の band_devices.json に
    OFF の端末だけを記録する (未記録は ON = 従来動作)。調整WebUIの
    「デバイス別 帯表示」カードで切り替え、bridge は毎サイクル
    読み直す。Push 端末で ON→OFF に切り替えたら、無地の帯ファイル
    を1回送って上書きし、即座に帯が見えなくなるようにする。pull は
    OFF の端末に帯マニフェストを返さない (端末側の鮮度切れで最大
    6時間以内に自動で表示されなくなる)

v1.24 での追加:
  - 帯を写真に重ねる変換モード: 調整値 band_overlay が ON のとき、変換で
    帯の土台 (無地) を予約せず、写真を全面 (帯の領域を含む) で変換する。
    帯は端末側で写真の端に重なって表示される。OFF (既定) は従来どおり
    土台を予約する。ON/OFF は setting_key に含まれるため、切り替えると
    写真が1回だけ全件再変換・再配信される。帯ファイル (EWX1) の形式・
    配信条件・鮮度の仕組みは不変
  - 全面モードでの帯の消し方: 無地の帯ファイルで上書きすると写真の端が
    覆われてしまうため、生成時刻を過去 (BAND_EXPIRE_GEN) にした帯
    ファイルを1回送る。ファームウェアは受信時に生成時刻を検証せず、
    描画時に生成時刻 +6時間 (WEATHER_FRESH_SEC) を過ぎた帯を古いもの
    として合成しない (wxPrepare / wxAgeSec) ため、次の描画から帯が
    消える。pull は従来どおりマニフェストを返さない方法のまま (端末は
    マニフェストの生成時刻が保管中より新しい場合だけ取得するため、
    過去の生成時刻の帯ファイルは pull では届けられない)

v1.25 での追加:
  - 日本語フォントの同梱: Noto Sans JP (フルフォント) をアプリ直下の
    NotoSansJP-Regular.ttf として同梱し、帯・日付・場所・メッセージの
    描画で最優先に使う。単体版 (Altare等) でも日本語が豆腐にならない
  - デバイス登録 (devices.json): 調整WebUIで登録した Push デバイスを
    --esp32 / ESP32_URL の指定との和集合で配信対象にする (毎サイクル
    読み直し)。拠点名は画面の表示名にも使う

v1.30 での追加:
  - 天気帯の表示バリエーション: 調整値 weather_style で classic
    (従来) / arrow (カーブ矢印) / ampm (午前・午後) / hourly
    (1時間ごと) / weekly (1週間) を切り替える。必要データが無い
    場合は classic にフォールバックする。予報取得は日別7日分と
    時間別の気温まで拡張した (days に hours と tam/tpm、week を追加)
  - 帯のサイズ: 調整値 band_height (倍率%、既定100・50〜200) で
    帯の高さを拡縮する。メッセージボードの帯も同じ高さになる
  - 予報の有効期限: 調整値 weather_valid_hours (既定6・1〜72)。
    生成時刻の前進間隔は weather_refresh_sec (有効期限 - 1時間)
    に連動し、マニフェストの valid_hours で端末 (FW v2.21+) の
    鮮度判定にも反映される

v1.30.1 での追加:
  - カーブ矢印式は矢印を小さくし、今日・明日の2日分を表示する
  - 午前・午後式は「今からの12時間×2枠」 (午前中は今日AM→今日PM、
    午後は今日PM→明日AM) にし、AM/PM表記・日付・最高/最低気温を出す。
    予報取得に日の出・日の入りと前半/後半の最低気温 (tamin/tpmin) を追加
  - 1時間式は夜 (日の入り後〜日の出前) の晴れアイコンを月のマークにする
    (hours の各要素に night フラグを持つ)
  - 表示バリエーションの複数選択ローテーション: 調整値 weather_styles
    (リスト) で複数を選ぶと、帯の生成サイクルが進むごとに順送りする。
    選出は生成時刻から決定的に導く (weather_style_at)。従来の単一値
    weather_style は1要素のリストとして互換読みする

注意 (shared): Google公式APIではありません。共有ページの埋め込みデータから
メディア情報を抽出します。ページ仕様変更で動かなくなる可能性があります。
"""
import argparse, base64, datetime, hashlib, hmac, json, math, os, re, subprocess, sys, threading, time
import random as _random
from urllib.parse import urlsplit, unquote
from io import BytesIO
from pathlib import Path

import numpy as np
import requests
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

W, H = 800, 480
BIN_SIZE = 192000  # 800*480/2, 4bpp packed

# Display_EPD_W21.h / プレビュー用パレットと一致
PALETTE = [
    ((0, 0, 0),       0x0),  # black
    ((255, 255, 255), 0x1),  # white
    ((255, 255, 0),   0x2),  # yellow
    ((255, 0, 0),     0x3),  # red
    ((0, 0, 255),     0x5),  # blue
    ((0, 128, 0),     0x6),  # green
    ((220, 220, 220), 0x7),  # gray / clean
]
PAL_RGB = np.array([p[0] for p in PALETTE], dtype=np.float32)
PAL_CODE = [p[1] for p in PALETTE]
CODE_TO_RGB = {code: rgb for rgb, code in PALETTE}

# ---------------- 画像の組み立て (向き・比率) ----------------

def _fill(img: Image.Image, cw: int, ch: int) -> Image.Image:
    """canvas いっぱいに切り抜きリサイズ (crop の中身・blur の背景用)"""
    ratio = cw / ch
    r = img.width / img.height
    if r > ratio:
        nw = int(img.height * ratio); x = (img.width - nw) // 2
        img = img.crop((x, 0, x + nw, img.height))
    else:
        nh = int(img.width / ratio); y = (img.height - nh) // 2
        img = img.crop((0, y, img.width, y + nh))
    return img.resize((cw, ch), Image.LANCZOS)

def _fit_size(img: Image.Image, cw: int, ch: int):
    scale = min(cw / img.width, ch / img.height)
    return (max(1, int(img.width * scale)), max(1, int(img.height * scale)))

def compose(img: Image.Image, cw: int, ch: int, fit: str) -> Image.Image:
    """cw x ch の画面に写真を配置する。写真自体は fit/blur では切り取らない"""
    if fit == "crop":
        return _fill(img, cw, ch)
    fg = img.resize(_fit_size(img, cw, ch), Image.LANCZOS)
    if fit == "fit":
        canvas = Image.new("RGB", (cw, ch), (255, 255, 255))
    else:  # blur: 背景は全面切り抜きを強くぼかして少し暗くする (Nest Hub方式)
        canvas = _fill(img, cw, ch).filter(ImageFilter.GaussianBlur(24))
        canvas = Image.eval(canvas, lambda v: int(v * 0.82))
    canvas.paste(fg, ((cw - fg.width) // 2, (ch - fg.height) // 2))
    return canvas

PANELS = {
    "gdep073e01": (800, 480),     # 7.3" 800x480 (現行)
    "gdeb0709e01": (1200, 1600),  # 7.09" 1600x1200 (移行先。ネイティブ走査は縦 1200x1600)
}
# パネルのネイティブ向き (この向きなら回転なしでそのまま流せる)
PANEL_NATIVE = {"gdep073e01": "landscape", "gdeb0709e01": "portrait"}
# パネル別パレット (gdeb0709e01 は Spectra 6 の6色のみ。メーカー公式変換JSでも
# 灰色 0x7 は出てこないため、ディザ候補から外す)
PANEL_PALETTES = {
    "gdeb0709e01": [e for e in PALETTE if e[1] != 0x7],
}
# ファイル名のパネルサフィックス (スプール/フィードで両パネル分を区別する)。
# 生成ファイルは <写真キー>_gdep.bin / <写真キー>_gdeb.bin の形になる。
PANEL_SUFFIX = {"gdep073e01": "gdep", "gdeb0709e01": "gdeb"}

def adjust_image(img: Image.Image, brightness: int = 0, contrast: float = 1.0,
                 saturation: float = 1.0, gamma: float = 1.0) -> Image.Image:
    """ディザ前の色調整。brightness: -100..100 (加算寄りの倍率換算),
    contrast/saturation: 倍率 (1.0=無変更), gamma: 指数 (1.0=無変更)。"""
    if brightness:
        img = ImageEnhance.Brightness(img).enhance(1.0 + brightness / 100.0)
    if contrast != 1.0:
        img = ImageEnhance.Contrast(img).enhance(contrast)
    if saturation != 1.0:
        img = ImageEnhance.Color(img).enhance(saturation)
    if gamma != 1.0:
        g = min(5.0, max(0.1, gamma))
        table = [min(255, int(((i / 255.0) ** g) * 255 + 0.5)) for i in range(256)]
        img = img.point(table * 3)
    return img

# サーバー全体のバージョン (v1.20)。表示・リモート連携での版数共有の
# 出所はこの単一定数。HAアドオン版は config.yaml の version と一致させる
# こと (run_addon が起動時に見つけられれば突き合わせて警告する)。
# v1.36.4: /fw/ 配布に Cache-Control: no-store を追加しクエリ付き
# URL に対応 (Cloudflare キャッシュで古い FW が配られる問題の修正)
# v1.36.5: 遠隔設定に帯の取得待ち5項目 (band_wait_pause_feed /
# band_wait_pause_hb / band_wait_pause_ota / band_wait_cap_min /
# band_wait_fallback) を追加 (FW v2.50 と対)
# v1.37.0: ディスク書き込み失敗時のメモリ保持フォールバック。
# ノード側のディスク枯渇 (ENOSPC) などで書けない間、状態 JSON と
# アルバムキャッシュはメモリに保持して処理を継続し、フィード生成物
# (スプールの .bin) は上限 256MB のメモリキャッシュから配信する。
# 書き込みが回復したら保留分をディスクへ書き戻す。FW アップロードは
# 対象外 (従来どおり書けなければエラー)。
# v1.38.0: #6 段階A (端末別トークン HMAC 導出の両対応＋ハートビート
# 応答での配布。段階C/D は .env フラグ PUSH_DEVICE_TOKEN /
# DEVICE_AUTH_DERIVED_ONLY で内蔵し既定は現行動作) と #3 サーバー側
# (FW 実体を不変名 <board>-<version>-<sha256先頭8桁>.bin でも書き、
# メタに file を追加。不変名は長期キャッシュ可で配信)。
# v1.38.1: スプールプレビューの 0 バイト問題の修正。プレビュー保存も
# フォールバック経由にし (従来は直接保存で、書けない環境では
# 0 バイトファイルだけが残った)、書き込み失敗時に書きかけの残骸を
# 消す。プレビュー配信はフォールバック読み＋.bin からの再生成
# (自己修復) になり、一覧は中身のあるプレビューだけを表示する。
VERSION = "1.87.1"

# ---------------- 自動調整 (v1.14) ----------------
# 調整値 auto=True のとき、変換対象 (パネルサイズに組み立てた後・色調整の前)
# を解析し、写真ごとにディザ方式と調整値を決める。ルールは単純な閾値ベース
# で、入力は画像の内容だけなので同じ写真は毎回同じ結果になる (決定的)。
# ルールを変えたら AUTO_VERSION を上げること。state の setting_key は auto の
# とき adj ハッシュではなく "auto<版>" になるため、再変換・再送信は版上げ時
# のみで、手動調整値を変えても走らない。v1.18.1 で全体を明るめに再調整し、
# ユーザー調整 (明るさの加減・強さ・項目トグル) を導入したため版を 2 に上げ、
# それらの設定値も setting_key に含める (変えたら再変換・再送信される)。
AUTO_VERSION = 2

# 自動調整のユーザー調整 (adj キー)。初期値はチューニング後の標準。
AUTO_OFFSET_DEFAULT = 0     # 明るさの加減 (自動補正へのオフセット)
AUTO_OFFSET_MIN, AUTO_OFFSET_MAX = -50, 100
AUTO_FACTOR_DEFAULT = 1.0   # 自動調整の強さ (補正量全体への倍率)
AUTO_FACTOR_MIN, AUTO_FACTOR_MAX = 0.0, 2.0
AUTO_TOGGLE_KEYS = ("auto_use_dither", "auto_use_brightness",
                    "auto_use_contrast", "auto_use_saturation",
                    "auto_use_gamma")


def auto_tuning(adj: dict) -> dict:
    """adj から自動調整のユーザー調整を正規化して返す。
    {offset: int, factor: float, use: {項目: bool}}。"""
    try:
        offset = int(adj.get("auto_bright_offset", AUTO_OFFSET_DEFAULT))
    except (TypeError, ValueError):
        offset = AUTO_OFFSET_DEFAULT
    offset = min(AUTO_OFFSET_MAX, max(AUTO_OFFSET_MIN, offset))
    try:
        factor = float(adj.get("auto_factor", AUTO_FACTOR_DEFAULT))
    except (TypeError, ValueError):
        factor = AUTO_FACTOR_DEFAULT
    factor = min(AUTO_FACTOR_MAX, max(AUTO_FACTOR_MIN, factor))
    use = {k: bool(adj.get(k, True)) for k in AUTO_TOGGLE_KEYS}
    return {"offset": offset, "factor": factor, "use": use}


def analyze_canvas(canvas: Image.Image) -> dict:
    """組み立て済みキャンバスを解析し、自動調整の判断材料を返す。
    縮小コピー (最大 200x200) で測るので高速で、結果は決定的。"""
    small = canvas.convert("RGB")
    small.thumbnail((200, 200), Image.LANCZOS)
    a = np.asarray(small).astype(np.float64) / 255.0
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    lum = 0.299 * r + 0.587 * g + 0.114 * b
    mx = a.max(axis=2)
    mn = a.min(axis=2)
    sat = np.where(mx > 0, (mx - mn) / np.maximum(mx, 1e-9), 0.0)
    # 色の豊かさ (Hasler & Süsstrunk の colorfulness 指標)
    rg = r - g
    yb = 0.5 * (r + g) - b
    colorful = float(np.sqrt(rg.std() ** 2 + yb.std() ** 2)
                     + 0.3 * np.sqrt(rg.mean() ** 2 + yb.mean() ** 2)) * 100.0
    # なだらかさ: 隣接画素との輝度差 (グラデーション主体ほど差が小さく、
    # 差が小さい画素の割合が高い)
    diffs = np.concatenate([np.abs(np.diff(lum, axis=1)).ravel(),
                            np.abs(np.diff(lum, axis=0)).ravel()])
    return {
        "lum_mean": float(lum.mean()),          # 輝度の平均 (0..1)
        "lum_std": float(lum.std()),            # 輝度のばらつき
        "dark_ratio": float(np.mean(lum < 0.15)),    # 暗部の割合
        "bright_ratio": float(np.mean(lum > 0.85)),  # 明部の割合
        "sat_mean": float(sat.mean()),          # 彩度の平均 (0..1)
        "colorful": colorful,                   # 色の豊かさ
        "grad": float(diffs.mean()),            # 隣接輝度差の平均 (細部の多さ)
        "smooth": float(np.mean(diffs < 0.03)),  # なだらかな画素の割合
    }


def auto_params(canvas: Image.Image) -> dict:
    """解析結果から採用パラメータを決める。新しい調整項目は増やさず、
    既存項目 (dither/strength/brightness/contrast/saturation/gamma) の
    範囲内で決める。"""
    st = analyze_canvas(canvas)
    lm, ls = st["lum_mean"], st["lum_std"]
    # 明るさ: 電子ペーパーでは全体に暗く出るため、目標平均輝度を高めに
    # 置き、標準的な写真でも少し持ち上げる (v1.18.1)。明るすぎる写真
    # だけ少し落とす。白飛ばしが目立たないよう上限を抑え、既に明部が
    # 多い写真では持ち上げ量を絞る。
    brightness = 10
    if lm < 0.45:
        brightness += int(round((0.45 - lm) * 110))
    elif lm > 0.75:
        brightness = -int(round((lm - 0.75) * 50))
    if st["bright_ratio"] > 0.30 and brightness > 15:
        brightness = 15
    brightness = min(45, max(-20, brightness))
    # ガンマ: 暗い写真は暗部を持ち上げ (1未満、下限は明るめ寄りの 0.55)、
    # 中庸な写真も僅かに持ち上げ、明るい写真は締める
    gamma = 1.0
    if lm < 0.50:
        gamma = max(0.55, 1.0 - (0.50 - lm) * 1.3)
    elif lm < 0.60:
        gamma = 0.95
    elif lm > 0.65:
        gamma = min(1.25, 1.0 + (lm - 0.65) * 0.8)
    # コントラスト: 輝度のばらつきが標準 (0.18) に寄るよう倍率を決める
    contrast = 1.0
    if ls > 0.03:
        contrast = min(1.35, max(0.85, 0.18 / ls))
    # 彩度: 薄い写真は少し足し、鮮やかすぎる写真は僅かに抑える
    saturation = 1.05
    if st["sat_mean"] < 0.25:
        saturation = 1.0 + (0.25 - st["sat_mean"]) * 1.4
    elif st["sat_mean"] > 0.55:
        saturation = 0.95
    # ディザ方式: ほぼ全面がなだらかなグラデーションなら順序法を弱めに
    # (強くすると色が消えるため 0.5)、色が豊かか細部が多い写真は色保持の
    # 良い誤差拡散、それ以外はハイライトの残る Atkinson
    if st["smooth"] >= 0.90 and st["grad"] <= 0.006:
        dither, strength = "bayer8", 0.5
    elif st["colorful"] >= 30 or st["grad"] >= 0.04:
        dither, strength = "floyd", 1.0
    else:
        dither, strength = "atkinson", 1.0
    return {"dither": dither, "strength": round(strength, 2),
            "brightness": int(brightness), "contrast": round(contrast, 2),
            "saturation": round(saturation, 2), "gamma": round(gamma, 2),
            "stats": {k: round(v, 3) for k, v in st.items()}}


def resolve_adj(canvas: Image.Image, adj: dict,
                report: dict | None = None) -> dict:
    """adj の auto が ON なら、キャンバスを解析して決めた値で調整項目を
    上書きした dict を返す。OFF なら adj をそのまま返す。
    自動調整のユーザー調整 (auto_tuning) も反映する: 明るさの加減は
    オフセットとして加算、強さは各補正量 (中立値からの差分) への倍率、
    項目トグルが OFF の項目は手動指定の値を使う。
    report が渡されれば採用パラメータ (解析値を含む) を report["auto"] に
    入れる (調整WebUIのプレビュー表示用)。"""
    if not adj.get("auto"):
        return adj
    chosen = auto_params(canvas)
    tun = auto_tuning(adj)
    f = tun["factor"]
    use = tun["use"]
    final = dict(chosen)
    # 強さ: 補正量 (中立からの差分) に倍率を掛ける
    final["brightness"] = int(round(chosen["brightness"] * f))
    final["contrast"] = round(min(3.0, max(0.2, 1.0 + (chosen["contrast"] - 1.0) * f)), 2)
    final["saturation"] = round(min(3.0, max(0.0, 1.0 + (chosen["saturation"] - 1.0) * f)), 2)
    final["gamma"] = round(min(3.0, max(0.2, 1.0 + (chosen["gamma"] - 1.0) * f)), 2)
    # 明るさの加減 (オフセット)
    final["brightness"] = min(100, max(-100, final["brightness"] + tun["offset"]))
    # 項目トグル OFF の項目は手動指定に戻す
    if not use["auto_use_dither"]:
        final["dither"] = adj.get("dither", "floyd")
        final["strength"] = float(adj.get("strength", 1.0))
    if not use["auto_use_brightness"]:
        final["brightness"] = int(adj.get("brightness", 0))
    if not use["auto_use_contrast"]:
        final["contrast"] = float(adj.get("contrast", 1.0))
    if not use["auto_use_saturation"]:
        final["saturation"] = float(adj.get("saturation", 1.0))
    if not use["auto_use_gamma"]:
        final["gamma"] = float(adj.get("gamma", 1.0))
    final["bright_offset"] = tun["offset"]
    final["factor"] = tun["factor"]
    if report is not None:
        report["auto"] = final
    eff = dict(adj)
    for k in ("dither", "strength", "brightness", "contrast",
              "saturation", "gamma"):
        eff[k] = final[k]
    return eff


# ---- ディザ方式データ ----
# ESP32内蔵 upload ページ (builtinfiles.h) の変換JS (mF/mB) から機械抽出した
# 全方式。誤差拡散カーネルの読み方はメーカーJS (DP関数) と同じ:
#   s = 1行目にある 0 の位置がアンカー列、タップは (x+i-s, y+j) へ重み m[j][i]、
#   値 1 は「タップなし」のプレースホルダ (0 もタップなし)、加算ごとに 0..255 クランプ。
# 順序法はメーカーJS (BDith関数) と同じ: 行列を d で割り、最大値 z で
#   a -= 0.5*z と中心化し、255 * a * strength のオフセットを加えて最近色を選ぶ。
DIFFUSION_KERNELS = {
    'floyd': ('Floyd-Steinberg', [[1, 0, 0.4375], [0.1875, 0.3125, 0.0625]]),
    'jarvis': ('Jarvis, Judice and Ninke', [[1, 1, 0, 0.14583333333333334, 0.10416666666666667], [0.0625, 0.10416666666666667, 0.14583333333333334, 0.10416666666666667, 0.0625], [0.020833333333333332, 0.0625, 0.10416666666666667, 0.0625, 0.020833333333333332]]),
    'stucki': ('Stucki', [[1, 1, 0, 0.19047619047619047, 0.09523809523809523], [0.047619047619047616, 0.09523809523809523, 0.19047619047619047, 0.09523809523809523, 0.047619047619047616], [0.023809523809523808, 0.047619047619047616, 0.09523809523809523, 0.047619047619047616, 0.023809523809523808]]),
    'sierra': ('Sierra', [[1, 1, 0, 0.15625, 0.09375], [0.0625, 0.125, 0.15625, 0.125, 0.0625], [1, 0.0625, 0.09375, 0.0625, 1]]),
    'sierra_two_row': ('Sierra Two Row', [[1, 1, 0, 0.25, 0.1875], [0.0625, 0.125, 0.1875, 0.125, 0.0625]]),
    'sierra_lite': ('Sierra Lite', [[1, 1, 0, 0.25, 0.1875], [0.0625, 0.125, 0.1875, 0.125, 0.0625]]),
    'atkinson': ('Atkinson', [[1, 0, 0.125, 0.125], [0.125, 0.125, 0.125, 1], [1, 0.125, 1, 1]]),
    'zhigang_fan': ('Zhigang Fan', [[1, 1, 0, 0.4375], [0.0625, 0.1875, 0.3125, 1]]),
    'shiau_fan': ('Shiau-Fan', [[1, 1, 0, 0.5], [0.125, 0.125, 0.25, 1]]),
    'shiau_fan2': ('Shiau-Fan 2', [[1, 1, 1, 0, 0.5], [0.0625, 0.0625, 0.125, 0.25, 1]]),
    'burkes': ('Burkes', [[1, 1, 0, 0.25, 0.125], [0.0625, 0.125, 0.25, 0.125, 0.0625]]),
    'steven_pigeon': ('Steven Pigeon', [[1, 1, 0, 0.14285714285714285, 0.07142857142857142], [1, 0.14285714285714285, 0.14285714285714285, 0.14285714285714285, 1], [0.07142857142857142, 1, 0.07142857142857142, 1, 0.07142857142857142]]),
}

ORDERED_MATRICES = {
    'bayer2': ('Bayer 2x2', ('bayer', 1), 4),
    'bayer4': ('Bayer 4x4', ('bayer', 2), 16),
    'bayer8': ('Bayer 8x8', ('bayer', 3), 64),
    'bayer16': ('Bayer 16x16', ('bayer', 4), 256),
    'matrix_2x2_256': ('Matrix 2x2 1/256', [[51, 206], [153, 102]], 256),
    'matrix_3x3_256': ('Matrix 3x3 1/256', [[181, 231, 131], [50, 25, 100], [156, 75, 206]], 256),
    'matrix_3x3_9': ('Matrix 3x3 1/9', [[0, 5, 2], [3, 8, 7], [6, 1, 4]], 9),
    'matrix_5x3_15': ('Matrix 5x3 1/15', [[0, 12, 7, 3, 9], [14, 8, 1, 15, 11], [6, 4, 10, 13, 2]], 15),
    'matrix_4x4_16': ('Matrix 4x4 1/16', [[1, 9, 3, 11], [13, 5, 15, 7], [4, 12, 2, 10], [16, 8, 14, 6]], 16),
    'matrix_4x4_256': ('Matrix 4x4 1/256', [[15, 195, 60, 240], [135, 75, 180, 120], [45, 225, 30, 210], [165, 105, 150, 90]], 256),
    'matrix_8x8_256': ('Matrix 8x8 1/256', [[0, 128, 32, 160, 8, 136, 40, 168], [192, 64, 224, 96, 200, 72, 232, 104], [48, 176, 16, 144, 56, 184, 24, 152], [240, 112, 208, 80, 248, 120, 216, 88], [12, 140, 44, 172, 4, 132, 36, 164], [204, 76, 236, 108, 196, 68, 228, 100], [60, 188, 28, 156, 52, 180, 20, 148], [252, 124, 220, 92, 244, 116, 212, 84]], 256),
    'matrix_16x16_256': ('Matrix 16x16 1/256', [[0, 191, 48, 239, 12, 203, 60, 251, 3, 194, 51, 242, 15, 206, 63, 254], [127, 64, 175, 112, 139, 76, 187, 124, 130, 67, 178, 115, 142, 79, 190, 127], [32, 223, 16, 207, 44, 235, 28, 219, 35, 226, 19, 210, 47, 238, 31, 222], [159, 96, 143, 80, 171, 108, 155, 92, 162, 99, 146, 83, 174, 111, 158, 95], [8, 199, 56, 247, 4, 195, 52, 243, 11, 202, 59, 250, 7, 198, 55, 246], [135, 72, 183, 120, 131, 68, 179, 116, 138, 75, 186, 123, 134, 71, 182, 119], [40, 231, 24, 215, 36, 227, 20, 211, 43, 234, 27, 218, 39, 230, 23, 214], [167, 104, 151, 88, 163, 100, 147, 84, 170, 107, 154, 91, 166, 103, 150, 87], [2, 193, 50, 241, 14, 205, 62, 253, 1, 192, 49, 240, 13, 204, 61, 252], [129, 66, 177, 114, 141, 78, 189, 126, 128, 65, 176, 113, 140, 77, 188, 125], [34, 225, 18, 209, 46, 237, 30, 221, 33, 224, 17, 208, 45, 236, 29, 220], [161, 98, 145, 82, 173, 110, 157, 94, 160, 97, 144, 81, 172, 109, 156, 93], [10, 201, 58, 249, 6, 197, 54, 245, 9, 200, 57, 248, 5, 196, 53, 244], [137, 74, 185, 122, 133, 70, 181, 118, 136, 73, 184, 121, 132, 69, 180, 117], [42, 233, 26, 217, 38, 229, 22, 213, 41, 232, 25, 216, 37, 228, 21, 212], [169, 106, 153, 90, 165, 102, 149, 86, 168, 105, 152, 89, 164, 101, 148, 85]], 256),
    'clustered_4x4_16': ('Clustered dot 4x4 1/16', [[12, 5, 6, 13], [4, 0, 1, 7], [11, 3, 2, 8], [15, 10, 9, 14]], 16),
    'clustered_5x3_15': ('Clustered dot 5x3 1/15', [[9, 3, 0, 6, 12], [10, 4, 1, 7, 13], [11, 5, 2, 8, 14]], 15),
    'clustered_5x5_25': ('Clustered dot 5x5 1/25', [[20, 21, 22, 23, 24], [19, 6, 7, 8, 9], [18, 5, 0, 1, 10], [17, 4, 3, 2, 11], [16, 15, 14, 13, 12]], 25),
    'clustered_6x6_18': ('Clustered dot 6x6 1/18', [[8, 6, 7, 9, 11, 10], [5, 0, 1, 12, 17, 16], [4, 3, 2, 13, 14, 15], [9, 11, 10, 8, 6, 8], [12, 17, 16, 5, 0, 1], [13, 14, 15, 4, 3, 2]], 18),
    'clustered_6x6_36': ('Clustered dot 6x6 1/36', [[34, 29, 17, 21, 30, 35], [28, 14, 9, 16, 20, 31], [13, 8, 4, 5, 15, 19], [12, 3, 0, 1, 10, 18], [27, 7, 2, 6, 23, 24], [33, 26, 11, 22, 25, 32]], 36),
    'clustered_6x6_36_2': ('Clustered dot 6x6 1/36 (2)', [[35, 33, 31, 30, 32, 34], [23, 21, 19, 18, 20, 22], [11, 9, 7, 6, 8, 10], [5, 3, 1, 0, 2, 4], [17, 15, 13, 12, 14, 16], [29, 27, 25, 24, 26, 28]], 36),
    'clustered_6x6_36_3': ('Clustered dot 6x6 1/36 (3)', [[34, 25, 21, 17, 29, 33], [30, 13, 9, 5, 12, 24], [18, 6, 1, 0, 8, 20], [22, 10, 2, 3, 4, 16], [26, 14, 7, 11, 15, 28], [35, 31, 19, 23, 27, 32]], 36),
    'clustered_6x6_36_4': ('Clustered dot 6x6 1/36 (4)', [[30, 22, 16, 21, 33, 35], [24, 11, 7, 9, 26, 28], [13, 5, 0, 2, 14, 19], [15, 3, 1, 4, 12, 18], [27, 8, 6, 10, 25, 29], [32, 20, 17, 23, 31, 34]], 36),
    'clustered_8x8_32': ('Clustered dot 8x8 1/32', [[13, 11, 12, 15, 18, 20, 19, 16], [4, 3, 2, 9, 27, 28, 29, 22], [5, 0, 1, 10, 26, 31, 30, 21], [8, 6, 7, 14, 23, 25, 24, 17], [18, 20, 19, 16, 13, 11, 12, 15], [27, 28, 29, 22, 4, 3, 2, 9], [26, 31, 30, 21, 5, 0, 1, 10], [23, 25, 24, 17, 8, 6, 7, 14]], 32),
    'clustered_8x8_32_2': ('Clustered dot 8x8 1/32 (2)', [[13, 9, 5, 12, 18, 22, 26, 19], [6, 1, 0, 8, 25, 30, 31, 23], [10, 2, 3, 4, 21, 29, 28, 27], [14, 7, 11, 15, 17, 24, 20, 16], [18, 22, 26, 19, 13, 9, 5, 12], [25, 30, 31, 23, 6, 1, 0, 8], [21, 29, 28, 27, 10, 2, 3, 4], [17, 24, 20, 16, 14, 7, 11, 15]], 32),
    'clustered_8x8_64': ('Clustered dot 8x8 1/64', [[24, 10, 12, 26, 35, 47, 49, 37], [8, 0, 2, 14, 45, 59, 61, 51], [22, 6, 4, 16, 43, 57, 63, 53], [30, 20, 18, 28, 33, 41, 55, 39], [34, 46, 48, 36, 25, 11, 13, 27], [44, 58, 60, 50, 9, 1, 3, 15], [42, 56, 62, 52, 23, 7, 5, 17], [32, 40, 54, 38, 31, 21, 19, 29]], 64),
    'clustered_8x8_64_2': ('Clustered dot 8x8 1/64 (2)', [[3, 9, 17, 27, 25, 15, 7, 1], [11, 29, 38, 46, 44, 36, 23, 5], [19, 40, 52, 58, 56, 50, 34, 13], [31, 48, 60, 63, 62, 54, 42, 21], [30, 47, 59, 63, 61, 53, 41, 20], [18, 39, 51, 57, 55, 49, 33, 12], [10, 28, 37, 45, 43, 35, 22, 4], [2, 8, 16, 26, 24, 14, 6, 0]], 64),
    'clustered_16x16_128': ('Clustered dot 16x16 1/128', [[63, 58, 50, 40, 41, 51, 59, 60, 64, 69, 77, 87, 86, 76, 68, 67], [57, 33, 27, 18, 19, 28, 34, 52, 70, 94, 100, 109, 108, 99, 93, 75], [49, 26, 13, 11, 12, 15, 29, 44, 78, 101, 114, 116, 115, 112, 98, 83], [39, 17, 4, 3, 2, 9, 20, 42, 87, 110, 123, 124, 125, 118, 107, 85], [38, 16, 5, 0, 1, 10, 21, 43, 89, 111, 122, 127, 126, 117, 106, 84], [48, 25, 8, 6, 7, 14, 30, 45, 79, 102, 119, 121, 120, 113, 97, 82], [56, 32, 24, 23, 22, 31, 35, 53, 71, 95, 103, 104, 105, 96, 92, 74], [62, 55, 47, 37, 36, 46, 54, 61, 65, 72, 80, 90, 91, 81, 73, 66], [64, 69, 77, 87, 86, 76, 68, 67, 63, 58, 50, 40, 41, 51, 59, 60], [70, 94, 100, 109, 108, 99, 93, 75, 57, 33, 27, 18, 19, 28, 34, 52], [78, 101, 114, 116, 115, 112, 98, 83, 49, 26, 13, 11, 12, 15, 29, 44], [87, 110, 123, 124, 125, 118, 107, 85, 39, 17, 4, 3, 2, 9, 20, 42], [89, 111, 122, 127, 126, 117, 106, 84, 38, 16, 5, 0, 1, 10, 21, 43], [79, 102, 119, 121, 120, 113, 97, 82, 48, 25, 8, 6, 7, 14, 30, 45], [71, 95, 103, 104, 105, 96, 92, 74, 56, 32, 24, 23, 22, 31, 35, 53], [65, 72, 80, 90, 91, 81, 73, 66, 62, 55, 47, 37, 36, 46, 54, 61]], 128),
}


def _bayer_matrix(m: int):
    """メーカーJSの BM(m) と同じビットインターリーブで Bayer 行列 (2^m x 2^m) を生成する。"""
    d = 1 << m
    out = []
    for y in range(d):
        row = []
        for x in range(d):
            v = 0
            s = m - 1
            i = x ^ y
            j = y
            b = 0
            while b < 2 * m:
                v |= ((j >> s) & 1) << b
                b += 1
                v |= ((i >> s) & 1) << b
                b += 1
                s -= 1
            row.append(v)
        out.append(row)
    return out


def _kernel_taps(kernel):
    """誤差拡散カーネル -> [(dy, [(dx, weight), ...]), ...]。
    アンカー列は1行目の 0 の位置 (メーカーJSの lastIndexOf(0))。値 1 と 0 はタップなし。
    dy=0 かつ dx<=0 のタップは処理済み画素を指すため除外 (全カーネルとも実在しない)。"""
    row0 = kernel[0]
    s = max(i for i, v in enumerate(row0) if v == 0)
    groups = []
    for dy, row in enumerate(kernel):
        taps = []
        for i, v in enumerate(row):
            if v and v != 1:
                dx = i - s
                if dy == 0 and dx <= 0:
                    continue
                taps.append((dx, float(v)))
        if taps:
            groups.append((dy, taps))
    return groups


def _ordered_centered(mat, d):
    """順序法行列 -> (行数, 列数, 中心化済みフラット値リスト)。BDith と同じ正規化。"""
    if isinstance(mat, tuple):  # ("bayer", m)
        mat = _bayer_matrix(mat[1])
    n = len(mat)
    ln = len(mat[0])
    flat = [v / d for row in mat for v in row]
    z = max(flat)
    return n, ln, [v - 0.5 * z for v in flat]


DIFFUSION_TAPS = {mid: _kernel_taps(k) for mid, (_n, k) in DIFFUSION_KERNELS.items()}
ORDERED_PREPARED = {mid: _ordered_centered(m, d) for mid, (_n, m, d) in ORDERED_MATRICES.items()}

# 方式ID -> (表示名, 種別)。調整WebUI の optgroup と CLI の choices はこれを正とする。
DITHER_METHODS = {}
for _mid, (_n, _k) in DIFFUSION_KERNELS.items():
    DITHER_METHODS[_mid] = (_n, "diffusion")
for _mid, (_n, _m, _d) in ORDERED_MATRICES.items():
    DITHER_METHODS[_mid] = (_n, "ordered")
DITHER_METHODS["none"] = ("なし (最近色のみ)", "none")


# ---- ディザ高速化 (numpy) ----
# 順序法 / none は全面ベクトル化する。誤差拡散は波面 (wavefront) 並列化する:
#   波面番号 L = x + K*y (K は全タップで dx + K*dy >= 1 となる最小の整数)。
#   同一波面内の画素は互いに誤差を及ぼし合わないため一括して量子化でき、
#   誤差配分は波面ごとにまとめて加算する。逐次実装との差は、同一波面内の
#   異なるタップが同じ画素に当たる場合に中間クランプが1回省略される点と
#   その加算順序だけで、蓄積は float32、量子化と配分の演算は float64 で行い
#   逐次版 (Python float = float64、保存時 float32) と数値挙動を揃えている。
# 波面構造とタップ対は (幅, 高さ, 方式) 単位でキャッシュし、変換のたびに
# 再構築しない (キャッシュは少量に制限する)。

_FRONT_STRUCT_CACHE = {}  # (w, h, K) -> dict(order, starts, front_of, loc_of, x_of, y_of)
_FRONT_PAIR_CACHE = {}    # (w, h, method) -> (K, [(loc, uniq, seg_starts, wts), ...])


def _front_structure(w, h, K):
    key = (w, h, K)
    st = _FRONT_STRUCT_CACHE.get(key)
    if st is not None:
        return st
    yy, xx = np.mgrid[0:h, 0:w]
    x_of = xx.ravel().astype(np.int32)
    y_of = yy.ravel().astype(np.int32)
    L = x_of + K * y_of
    order = np.argsort(L, kind="stable").astype(np.int32)
    sortedL = L[order]
    starts = np.r_[np.flatnonzero(np.r_[True, np.diff(sortedL) > 0]), w * h].astype(np.int32)
    F = len(starts) - 1
    front_of_sorted = np.repeat(np.arange(F, dtype=np.int32), np.diff(starts))
    loc_of_sorted = (np.arange(w * h, dtype=np.int32) - starts[front_of_sorted])
    front_of = np.empty(w * h, dtype=np.int32)
    front_of[order] = front_of_sorted
    loc_of = np.empty(w * h, dtype=np.int32)
    loc_of[order] = loc_of_sorted
    st = {"order": order, "starts": starts, "front_of": front_of,
          "loc_of": loc_of, "x_of": x_of, "y_of": y_of}
    if len(_FRONT_STRUCT_CACHE) > 4:
        _FRONT_STRUCT_CACHE.clear()
    _FRONT_STRUCT_CACHE[key] = st
    return st


def _front_pairs(w, h, method, groups):
    """方式のタップを波面ごとの (src局所位置, 宛先画素, 重み) に展開してキャッシュする。
    宛先は波面内でソートし、reduceat で合算できる形 (uniq + seg_starts) にしておく。"""
    key = (w, h, method)
    cached = _FRONT_PAIR_CACHE.get(key)
    if cached is not None:
        return cached
    # K = dx の広がり + 1 とすると、全タップで dx + K*dy >= 1 (波面順が
    # ラスタ順の依存関係を含む) になり、かつ同一波面内の異なるタップが
    # 同じ画素に当たることもなくなる (波面ごとに各画素への加算は最大1回)。
    dxs = [dx for _dy, taps in groups for dx, _wt in taps]
    K = max(dxs) - min(dxs) + 1
    st = _front_structure(w, h, K)
    F = len(st["starts"]) - 1
    x_of, y_of = st["x_of"], st["y_of"]
    loc_parts, tgt_parts, w_parts, f_parts = [], [], [], []
    for dy, taps in groups:
        for dx, wt in taps:
            xs = x_of + dx
            ys = y_of + dy
            src = np.flatnonzero((xs >= 0) & (xs < w) & (ys < h))
            if len(src) == 0:
                continue
            loc_parts.append(st["loc_of"][src])
            tgt_parts.append(src + (dy * w + dx))
            w_parts.append(np.full(len(src), float(wt), dtype=np.float64))
            f_parts.append(st["front_of"][src])
    fronts = [(np.empty(0, np.int32), np.empty(0, np.int32),
               np.empty(0, np.int32), np.empty(0, np.float64)) for _ in range(F)]
    if loc_parts:
        loc_all = np.concatenate(loc_parts)
        tgt_all = np.concatenate(tgt_parts)
        w_all = np.concatenate(w_parts)
        f_all = np.concatenate(f_parts)
        sortidx = np.argsort(f_all, kind="stable")
        loc_all, tgt_all, w_all, f_all = (loc_all[sortidx], tgt_all[sortidx],
                                           w_all[sortidx], f_all[sortidx])
        bounds = np.r_[0, np.cumsum(np.bincount(f_all, minlength=F))]
        for f in range(F):
            a, b = int(bounds[f]), int(bounds[f + 1])
            if a == b:
                continue
            loc_f, tgt_f, w_f = loc_all[a:b], tgt_all[a:b], w_all[a:b]
            tsort = np.argsort(tgt_f, kind="stable")
            loc_f, tgt_f, w_f = loc_f[tsort], tgt_f[tsort], w_f[tsort]
            uniq, seg_starts = np.unique(tgt_f, return_index=True)
            fronts[f] = (loc_f, uniq.astype(np.int32),
                         seg_starts.astype(np.int32), w_f)
    cached = (K, fronts)
    if len(_FRONT_PAIR_CACHE) > 2:
        _FRONT_PAIR_CACHE.clear()
    _FRONT_PAIR_CACHE[key] = cached
    return cached


def _nearest_best(vals, pal):
    """(n,3) float64 -> 最近パレットのインデックス (n,)。二乗ユークリッド距離、
    タイは最小インデックス (逐次版の厳密な < 比較と同じ)。"""
    d = None
    for c in range(3):
        diff = vals[:, c:c + 1] - pal[:, c]
        sq = diff * diff
        d = sq if d is None else d + sq
    return np.argmin(d, axis=1)


def _quantize_nearest(img, w, h, pal, pal_code, off):
    """順序法 / 最近色のみ: 行ブロック単位で全面ベクトル化する。
    off は (h, w) float64 の加算オフセット (順序法) か None (最近色のみ)。"""
    arr = np.asarray(img)
    codes = np.empty((h, w), dtype=np.uint8)
    for y0 in range(0, h, 64):
        y1 = min(h, y0 + 64)
        vals = arr[y0:y1].astype(np.float64).reshape(-1, 3)
        if off is not None:
            vals += off[y0:y1].reshape(-1)[:, None]
            np.clip(vals, 0.0, 255.0, out=vals)
        codes[y0:y1] = pal_code[_nearest_best(vals, pal)].reshape(y1 - y0, w)
    return codes.ravel()


def _diffusion_wavefront(img, w, h, method, s, pal, pal_code):
    """誤差拡散を波面並列で実行し、パレットコード配列 (w*h,) uint8 を返す。"""
    groups = DIFFUSION_TAPS[method]
    K, fronts = _front_pairs(w, h, method, groups)
    st = _front_structure(w, h, K)
    order, starts = st["order"], st["starts"]
    work = np.frombuffer(img.tobytes(), dtype=np.uint8).astype(np.float32).reshape(-1, 3)
    codes = np.empty(w * h, dtype=np.uint8)
    for f in range(len(starts) - 1):
        pix = order[starts[f]:starts[f + 1]]
        vals = work[pix].astype(np.float64)
        best = _nearest_best(vals, pal)
        codes[pix] = pal_code[best]
        loc, uniq, seg_starts, wts = fronts[f]
        if len(loc) == 0:
            continue
        err = vals - pal[best]
        contrib = err[loc] * (wts * s)[:, None]
        summed = np.add.reduceat(contrib, seg_starts, axis=0)
        upd = work[uniq].astype(np.float64)
        upd += summed
        np.clip(upd, 0.0, 255.0, out=upd)
        work[uniq] = upd.astype(np.float32)
    return codes


def dither_pack(img: Image.Image, panel: str = "gdep073e01",
                method: str = "floyd", strength: float = 1.0) -> bytes:
    """RGB -> ディザ -> 4bppパック (幅x高さ/2 byte)。
    行優先 (上→下、左→右)、上位ニブル=左画素。メーカー公式変換JSと同一形式。
    method: DITHER_METHODS のID (誤差拡散12種 / 順序法25種 / none)。未知のIDは floyd。
    strength: 誤差拡散の重み倍率 / 順序法のオフセット倍率 (1.0=メーカー既定相当、0で無効)。
    実装は numpy (順序法は全面ベクトル化、誤差拡散は波面並列化)。メーカーJSの
    DE/cmp と同じく、誤差・オフセットの加算ごとに 0..255 へクランプする。"""
    pal = PANEL_PALETTES.get(panel, PALETTE)
    pal64 = np.array([e[0] for e in pal], dtype=np.float64)
    pal_code = np.array([e[1] for e in pal], dtype=np.uint8)
    if img.mode != "RGB":
        img = img.convert("RGB")
    w, h = img.size
    s = float(strength)
    if method not in DITHER_METHODS:
        method = "floyd"
    kind = DITHER_METHODS[method][1]
    if kind == "ordered" and s > 0:
        n, ln, centered = ORDERED_PREPARED[method]
        mat = np.array(centered, dtype=np.float64).reshape(n, ln)
        off = np.tile(mat, ((h + n - 1) // n, (w + ln - 1) // ln))[:h, :w] * (255.0 * s)
        codes = _quantize_nearest(img, w, h, pal64, pal_code, off)
    elif kind == "diffusion" and s > 0:
        codes = _diffusion_wavefront(img, w, h, method, s, pal64, pal_code)
    else:  # none / strength 0: 最近色のみ
        codes = _quantize_nearest(img, w, h, pal64, pal_code, None)
    data = ((codes[0::2] << 4) | codes[1::2]).tobytes()
    assert len(data) == w * h // 2, len(data)
    return data


# ---------------- 撮影日の焼き込み (v1.11) ----------------
# 変換前の画像 (パネル座標に組み立て・色調整した後、ディザ直前) に撮影日を
# 描く。色はパネルの6色パレットと一致する RGB から選ぶ (灰色は gdep のみで
# 日付には使わない)。設定は調整JSON (adj) の date_* キーで持つ。
DATE_COLORS = {"black": (0, 0, 0), "white": (255, 255, 255),
               "yellow": (255, 255, 0), "red": (255, 0, 0),
               "blue": (0, 0, 255), "green": (0, 128, 0)}
DATE_POSITIONS = ("bottom_left", "bottom_center", "bottom_right",
                  "top_left", "top_right")

_FONT_CANDIDATES = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/fonts-dejavu/DejaVuSans.ttf",  # Alpine (font-dejavu)
    "DejaVuSans.ttf",
)


def _load_font(size: int):
    for cand in _FONT_CANDIDATES:
        try:
            return ImageFont.truetype(cand, size)
        except Exception:
            continue
    try:
        return ImageFont.load_default(size)  # Pillow>=10.1 はサイズ指定可
    except Exception:
        return ImageFont.load_default()


# 日本語 (地名・天気・メッセージ) 用フォント候補。DejaVu には日本語
# グリフが無いため、地名や天気の文字列はこちらで描く。
# v1.25: 単体版 (Altare等) ではシステムに日本語フォントが無く帯の漢字が
# 豆腐になっていたため、Noto Sans JP (通常の日本語テキストをカバーする
# フルフォント) をアプリに同梱し、最優先で使う。全形態 (アドオン /
# OCI / 単体) で同じフォント解決になる。
_BUNDLED_FONT_JP = Path(__file__).resolve().parent / "NotoSansJP-Regular.ttf"
_FONT_CJK_CANDIDATES = (
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/fonts-japanese-gothic.ttf",
    "/usr/share/fonts/truetype/fonts-japanese-mincho.ttf",
    "/usr/share/fonts/truetype/takao-mincho/TakaoPMincho.ttf",
    "/usr/share/fonts/truetype/takao-mincho/TakaoMincho.ttf",
    "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
    "NotoSansCJK-Regular.ttc",
)


def _load_font_cjk(size: int):
    if _BUNDLED_FONT_JP.is_file():
        try:
            return ImageFont.truetype(str(_BUNDLED_FONT_JP), size)
        except Exception:
            pass
    for cand in _FONT_CJK_CANDIDATES:
        try:
            return ImageFont.truetype(cand, size)
        except Exception:
            continue
    return _load_font(size)


def draw_date_stamp(img: Image.Image, text: str, adj: dict,
                    avoid_top: int = 0, avoid_bottom: int = 0) -> Image.Image:
    """撮影日テキストを adj の date_* 設定で描画したコピーを返す。
    text は改行区切りで複数行 (撮影日 + 撮影場所) に対応し、ブロックとして
    位置合わせする。日本語を含む行は CJK フォントで描く。
    avoid_top / avoid_bottom は天気の帯と重ならないよう、アンカーを帯の
    分だけ内側へずらす量 (px)。"""
    try:
        size = min(160, max(10, int(adj.get("date_size", 28))))
    except Exception:
        size = 28
    try:
        ow = min(12, max(0, int(adj.get("date_outline", 2))))
    except Exception:
        ow = 2
    color = DATE_COLORS.get(adj.get("date_color"), (255, 255, 255))
    ocolor = DATE_COLORS.get(adj.get("date_outline_color"), (0, 0, 0))
    pos = adj.get("date_pos", "bottom_right")
    if pos not in DATE_POSITIONS:
        pos = "bottom_right"
    lines = [ln for ln in str(text).split("\n") if ln.strip()]
    out = img.copy()
    if not lines:
        return out
    d = ImageDraw.Draw(out)
    font_ascii = _load_font(size)
    font_cjk = None
    drawn = []  # (line, font, bbox, tw, th)
    for ln in lines:
        if any(ord(c) > 127 for c in ln):
            if font_cjk is None:
                font_cjk = _load_font_cjk(size)
            font = font_cjk
        else:
            font = font_ascii
        bbox = d.textbbox((0, 0), ln, font=font, stroke_width=ow)
        drawn.append((ln, font, bbox, bbox[2] - bbox[0], bbox[3] - bbox[1]))
    gap = max(2, size // 4)
    block_h = sum(th for _l, _f, _b, _w, th in drawn) + gap * (len(drawn) - 1)
    margin = max(10, size // 2)
    cw, ch = out.size
    if pos.startswith("bottom"):
        y = ch - block_h - margin - avoid_bottom
    else:
        y = margin + avoid_top
    for ln, font, bbox, tw, th in drawn:
        if pos.endswith("left"):
            x = margin
        elif pos.endswith("center"):
            x = (cw - tw) // 2
        else:
            x = cw - tw - margin
        d.text((x - bbox[0], y - bbox[1]), ln, font=font, fill=color,
               stroke_width=ow, stroke_fill=ocolor)
        y += th + gap
    return out


def exif_ts_ms(img: Image.Image) -> int:
    """EXIFの撮影日時 (DateTimeOriginal/DateTime) を ms epoch で返す。無ければ0。
    フォルダ取り込み時の撮影時刻として使う (連射判定・並び順・撮影日焼き込み)。"""
    try:
        ex = img.getexif()
        raw = ex.get(36867) or ex.get(306)
        if raw:
            dt = datetime.datetime.strptime(str(raw).strip(), "%Y:%m:%d %H:%M:%S")
            return int(dt.timestamp() * 1000)
    except Exception:
        pass
    return 0


def photo_date_str(img: Image.Image, ts_ms: int = 0) -> str | None:
    """撮影日 'YYYY/MM/DD' を返す。EXIF (DateTimeOriginal/DateTime) を優先し、
    無ければ ts_ms (アルバムの creationTime / ファイル更新時刻) を使う。
    どちらも無ければ None (焼き込みしない)。"""
    try:
        ex = img.getexif()
        raw = ex.get(36867) or ex.get(306)
        if raw:
            date = str(raw).strip().replace(":", "/", 2).split(" ")[0]
            if len(date) == 10 and date[4] == "/" and date[7] == "/":
                return date
    except Exception:
        pass
    if ts_ms:
        try:
            return datetime.datetime.fromtimestamp(ts_ms / 1000).strftime("%Y/%m/%d")
        except Exception:
            pass
    return None


# ---------------- 撮影日時ベースのファイル名 (v1.33、②) ----------------
# スプール/送信ファイル名は従来 <写真ID>_gdep.bin だったが、人間には
# 判別できないため、撮影日時ベースの <YYYYMMDD_HHMMSS>_<ID断片>_gdep.bin
# に変える。日時は EXIF DateTimeOriginal を最優先 (壁時計としてそのまま
# 使う)、無ければアルバム ts (追加日時) をローカル時刻 (JST 前提) で
# 書式化し、どちらも無ければ従来の ID 名にフォールバックする。
# 変換時に id -> {stem, dt} の対応表 (photo_index.json) をデータ
# ディレクトリへ記録し、お気に入りの旧名→新名の読み替えに使う。
PHOTO_INDEX_NAME = "photo_index.json"
_DT_NAME_RE = re.compile(r"^\d{8}_\d{6}")
_SPOOL_BIN_RE = re.compile(r"_(?:gdep|gdeb)(?:_dv[0-9a-f]{6})?\.bin$")


def photo_id_fragment(photo_id: str) -> str:
    """写真IDの断片: 先頭共通部「AF1Qip」を除いた位置から6字。
    同一秒の連射でもファイル名が衝突しないようにするための識別子。"""
    pid = str(photo_id or "")
    if pid.startswith("AF1Qip"):
        pid = pid[len("AF1Qip"):]
    return pid[:6]


def exif_datetime_str(img) -> str | None:
    """EXIF の撮影日時を 'YYYYMMDD_HHMMSS' (壁時計そのまま) で返す。
    無ければ None。"""
    try:
        ex = img.getexif()
        raw = ex.get(36867) or ex.get(306)
        if raw:
            dt = datetime.datetime.strptime(str(raw).strip(),
                                            "%Y:%m:%d %H:%M:%S")
            return dt.strftime("%Y%m%d_%H%M%S")
    except Exception:
        pass
    return None


def photo_datetime_str(img, ts_ms: int = 0) -> str | None:
    """ファイル名用の撮影日時 'YYYYMMDD_HHMMSS'。EXIF を最優先し、
    無ければ ts_ms をローカル時刻 (JST 前提) で書式化する。
    どちらも無ければ None。"""
    if img is not None:
        s = exif_datetime_str(img)
        if s:
            return s
    if ts_ms:
        try:
            return datetime.datetime.fromtimestamp(
                ts_ms / 1000).strftime("%Y%m%d_%H%M%S")
        except Exception:
            pass
    return None


def photo_stem(photo_id: str, img=None, ts_ms: int = 0):
    """(ファイル名の幹, 日時文字列) を返す。幹は '<日時>_<ID断片>' で、
    日時が取れなければ従来どおり写真IDそのもの (dt は None)。"""
    dt = photo_datetime_str(img, ts_ms)
    if not dt:
        return str(photo_id), None
    frag = photo_id_fragment(photo_id)
    return (f"{dt}_{frag}" if frag else dt), dt


# ---------------- ディスク書き込み失敗時のメモリ保持 (v1.37) ----------------
# ホスティング先ノードのディスク枯渇 (ENOSPC) などで書き込みが
# OSError になる間、最新内容をメモリに保持して処理を継続する。
# 読み取りは「メモリに保留中の新しい値があればそれを優先」とし、
# 書き込みが再び成功するようになったら保留分をディスクへ書き戻す
# (成功した書き込みのついで、または読み取り時の 30 秒スロットル付き
# 試行)。プロセスが再起動すると保留分は失われる (ディスク側の古い
# 内容に戻る)。対象は atomic_write_text / load_json_file を通る
# テキスト (状態 JSON・キャッシュ・.env) と、store/fetch ヘルパーを
# 通るフィード生成物バイナリ。FW アップロードは対象外。
_MEM_TEXTS = {}         # 正規化パス -> (text, backup, mode)
_MEM_TEXTS_LOCK = threading.Lock()
_MEM_BLOBS = {}         # 正規化パス -> (bytes, mtime) (挿入順 = LRU 順)
_MEM_BLOBS_LOCK = threading.Lock()
_MEM_BLOBS_TOTAL = 0
MEM_BLOB_CAP_BYTES = 256 * 1024 * 1024  # 生成物メモリキャッシュの上限


def mem_blob_cap_bytes() -> int:
    """メモリ保持フォールバックの上限 (バイト) を解決する (v1.38.3)。
    環境変数 MEM_BLOB_CAP_MB (整数、MB単位) が正の値ならそれを優先し、
    未設定・空・不正値・0以下なら既定の MEM_BLOB_CAP_BYTES を返す。
    #6 フラグと同じく呼び出し時に os.environ を読むため、再起動なしの
    変更は次回呼び出しから効く (実運用では .env + 再起動で設定)。"""
    raw = os.environ.get("MEM_BLOB_CAP_MB", "").strip()
    if raw:
        try:
            mb = int(raw)
        except ValueError:
            mb = 0
        if mb > 0:
            return mb * 1024 * 1024
    return MEM_BLOB_CAP_BYTES
_MEM_FLUSH_AT = 0.0     # テキスト書き戻しを最後に試みた時刻
_MEM_BLOB_FLUSH_AT = 0.0  # バイナリ書き戻しを最後に試みた時刻
_MEM_NOTED = set()      # 保持開始をログ済みのパス (ログ氾濫防止)


def _mem_key(path) -> str:
    import os
    return os.path.abspath(str(path))


def _mem_text_get(path):
    with _MEM_TEXTS_LOCK:
        ent = _MEM_TEXTS.get(_mem_key(path))
    return ent[0] if ent else None


def _flush_pending_texts(force: bool = False) -> None:
    """メモリ保留中のテキストをディスクへ書き戻す。成功した分は
    保留から外す。force でない場合は 30 秒に 1 回までしか試みない。"""
    global _MEM_FLUSH_AT
    now = time.time()
    if not force and now - _MEM_FLUSH_AT < 30:
        return
    _MEM_FLUSH_AT = now
    with _MEM_TEXTS_LOCK:
        items = list(_MEM_TEXTS.items())
    for key, (text, backup, mode) in items:
        try:
            _atomic_write_text_disk(key, text, backup=backup, mode=mode)
        except OSError:
            continue
        with _MEM_TEXTS_LOCK:
            cur = _MEM_TEXTS.get(key)
            if cur is not None and cur[0] == text:
                _MEM_TEXTS.pop(key, None)
        print(f"[mem-fallback] flushed pending file: {key}", flush=True)


def _mem_blob_put(key, data: bytes) -> None:
    global _MEM_BLOBS_TOTAL
    with _MEM_BLOBS_LOCK:
        old = _MEM_BLOBS.pop(key, None)
        if old is not None:
            _MEM_BLOBS_TOTAL -= len(old[0])
        _MEM_BLOBS[key] = (data, time.time())
        _MEM_BLOBS_TOTAL += len(data)
        while _MEM_BLOBS_TOTAL > mem_blob_cap_bytes() and len(_MEM_BLOBS) > 1:
            k0 = next(iter(_MEM_BLOBS))
            d0 = _MEM_BLOBS.pop(k0)
            _MEM_BLOBS_TOTAL -= len(d0[0])
            print(f"[mem-fallback] blob cache evict: {k0}", flush=True)


def store_bytes_with_fallback(path, data: bytes) -> bool:
    """バイナリをディスクへ書く (v1.37)。成功したら True。OSError の
    ときはメモリキャッシュ (LRU、上限は mem_blob_cap_bytes() =
    既定 MEM_BLOB_CAP_BYTES、環境変数 MEM_BLOB_CAP_MB で変更可)
    へ保持して False を返す (例外は出さない)。"""
    p = Path(path)
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    except OSError as e:
        # v1.38.1: write_bytes は open でファイルを作ってから失敗する
        # ため、書きかけの空/欠けファイルが残ると「存在するのに空」の
        # 状態になり、一覧や配信が実データよりそちらを優先して壊れる。
        # メモリ保持へ移る前に当該パスだけを消す (失敗しても例外に
        # しない)。
        try:
            p.unlink()
        except OSError:
            pass
        key = _mem_key(path)
        _mem_blob_put(key, data)
        if key not in _MEM_NOTED:
            _MEM_NOTED.add(key)
            print(f"[mem-fallback] disk write failed ({e}); "
                  f"keeping blob in memory: {key}", flush=True)
        return False
    mem_blob_drop(path)
    _flush_pending_blobs(force=True)
    return True


def store_preview_with_fallback(path, data: bytes, panel: str) -> bool:
    """プレビュー PNG をフォールバック経由で保存する (v1.38.1)。
    従来は render_preview(...).save(path) の直接保存で、書けない
    環境 (ENOSPC 等) では 0 バイトのファイルだけが残り、実データが
    どこにも残らなかった。BytesIO へ描いてから
    store_bytes_with_fallback で保存し、.bin と同じくメモリ保持の
    対象にする。描画側の OSError は従来どおり握りつぶして False。"""
    try:
        buf = BytesIO()
        render_preview(data, panel).save(buf, format="PNG")
    except OSError:
        return False  # プレビューは補助情報
    return store_bytes_with_fallback(path, buf.getvalue())


def fetch_bytes_with_fallback(path):
    """メモリ保持分があればそれを、無ければディスクの内容を返す。
    どちらも無ければ None (v1.37)。"""
    _flush_pending_blobs()
    key = _mem_key(path)
    with _MEM_BLOBS_LOCK:
        ent = _MEM_BLOBS.get(key)
        if ent is not None:
            _MEM_BLOBS[key] = _MEM_BLOBS.pop(key)  # LRU 更新
            return ent[0]
    try:
        return Path(path).read_bytes()
    except OSError:
        return None


def mem_blob_exists(path) -> bool:
    with _MEM_BLOBS_LOCK:
        return _mem_key(path) in _MEM_BLOBS


def mem_blob_drop(path) -> None:
    global _MEM_BLOBS_TOTAL
    key = _mem_key(path)
    with _MEM_BLOBS_LOCK:
        ent = _MEM_BLOBS.pop(key, None)
        if ent is not None:
            _MEM_BLOBS_TOTAL -= len(ent[0])
    _MEM_NOTED.discard(key)


def _flush_pending_blobs(force: bool = False) -> None:
    """メモリ保持中のバイナリをディスクへ書き戻す (v1.38.1)。
    成功した分はメモリから落とす。失敗した分はメモリに残す
    (例外は出さない)。force でない場合は 30 秒に 1 回までしか
    試みない (テキストの _flush_pending_texts と同間隔・同流儀)。
    呼び出しは fetch_bytes_with_fallback の読み取り時 (スロットル
    付き) と store_bytes_with_fallback の書き込み成功時 (force)。
    ディスク書き込みの間は _MEM_BLOBS_LOCK を保持しない (キーの
    スナップショットを取ってから書き、落とす前にエントリが
    差し替わっていないか確認する)。"""
    global _MEM_BLOB_FLUSH_AT
    now = time.time()
    if not force and now - _MEM_BLOB_FLUSH_AT < 30:
        return
    _MEM_BLOB_FLUSH_AT = now
    with _MEM_BLOBS_LOCK:
        items = list(_MEM_BLOBS.items())
    for key, (data, _mt) in items:
        p = Path(key)
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
        except OSError:
            # v1.38.2: store_bytes_with_fallback と同じく、書きかけの
            # 空/欠けファイルを残さない。残るとフィード一覧などが
            # ディスク側 (サイズ 0) を優先してメモリ保持中の実データ
            # が隠れてしまう (unlink 自体の失敗は例外にしない)。
            try:
                p.unlink()
            except OSError:
                pass
            continue
        with _MEM_BLOBS_LOCK:
            cur = _MEM_BLOBS.get(key)
            if cur is None or cur[0] != data:
                continue
        mem_blob_drop(key)
        print(f"[mem-fallback] flushed pending blob: {key}", flush=True)


def mem_blobs_under(dir_path):
    """dir_path 直下にメモリ保持中のファイルの (名前, サイズ, mtime)
    一覧を返す (v1.37、フィード一覧の合成用)。"""
    import os
    base = _mem_key(dir_path)
    out = []
    with _MEM_BLOBS_LOCK:
        items = list(_MEM_BLOBS.items())
    for key, (data, mt) in items:
        if os.path.dirname(key) == base:
            out.append((os.path.basename(key), len(data), mt))
    return out


# ---------------- メモリ保持の状況・スナップショット・復元 (v1.40) ----
# メモリ保持分はプロセス再起動で失われる (v1.37 の仕様)。再起動前に
# 管理 API 経由で外部へ退避 (mem_export) し、再起動後に書き戻す
# (mem_import) ことで、再起動を跨いでも保持内容を失わないようにする。
# 書き戻しは通常の書き込み経路 (atomic_write_text /
# store_bytes_with_fallback) を使うため、ディスクに書ける状態なら
# ディスクへ、書けなければ再びメモリ保持になる。保持状況は
# mem_status で内容を含まない一覧として確認できる。


def _mem_relpath(key):
    """保持キーの絶対パスを、このファイルのフォルダ (アプリ基準)
    からの相対パスへ変換する。基準配下でなければ None。"""
    import os
    base = os.path.dirname(os.path.abspath(__file__))
    try:
        rel = os.path.relpath(key, base)
    except ValueError:
        return None
    if rel.startswith(".."):
        return None
    return rel


def mem_status() -> dict:
    """メモリ保持中のテキスト/バイナリの一覧と合計を返す (v1.40)。
    内容そのものは含まない (状況確認用)。"""
    with _MEM_TEXTS_LOCK:
        texts = [{"path": k, "rel": _mem_relpath(k),
                  "size": len(v[0].encode("utf-8")), "backup": bool(v[1])}
                 for k, v in _MEM_TEXTS.items()]
    with _MEM_BLOBS_LOCK:
        blobs = [{"path": k, "rel": _mem_relpath(k),
                  "size": len(v[0]), "mtime": int(v[1])}
                 for k, v in _MEM_BLOBS.items()]
    return {
        "texts": texts,
        "blobs": blobs,
        "text_count": len(texts),
        "blob_count": len(blobs),
        "text_bytes": sum(t["size"] for t in texts),
        "blob_bytes": sum(b["size"] for b in blobs),
        "blob_cap_bytes": mem_blob_cap_bytes(),
    }


def mem_export() -> dict:
    """メモリ保持中の全データをスナップショット形式で返す (v1.40)。
    バイナリは base64。パスは絶対 (path) とアプリ基準の相対 (rel) の
    両方を持ち、復元側は rel を優先する (配置先が変わっても戻せる)。"""
    import base64 as _b64
    with _MEM_TEXTS_LOCK:
        texts = [{"path": k, "rel": _mem_relpath(k), "text": v[0],
                  "backup": bool(v[1]), "mode": v[2]}
                 for k, v in _MEM_TEXTS.items()]
    with _MEM_BLOBS_LOCK:
        blobs = [{"path": k, "rel": _mem_relpath(k),
                  "data_b64": _b64.b64encode(v[0]).decode("ascii"),
                  "mtime": int(v[1])}
                 for k, v in _MEM_BLOBS.items()]
    return {"format": "epd-mem-snapshot-1",
            "exported_at": int(time.time()),
            "texts": texts, "blobs": blobs}


def _mem_restore_roots():
    """復元先として許可する基点 (v1.71)。アプリのフォルダとデータ
    フォルダのみ。データフォルダは DATA_DIR 環境変数 (未設定時は
    ランナーの既定 /data) から取る。"""
    import os
    roots = []
    for r in (os.path.dirname(os.path.abspath(__file__)),
              os.environ.get("DATA_DIR", "/data")):
        r = os.path.realpath(r)
        if r not in roots:
            roots.append(r)
    return roots


def _mem_under_roots(path):
    """正規化したパスが許可フォルダの配下ならそのパス、他は None。"""
    import os
    p = os.path.realpath(path)
    for root in _mem_restore_roots():
        if p == root or p.startswith(root + os.sep):
            return p
    return None


# 復元を許可するファイル (v1.72 で allowlist 化)。データ直下は
# 状態・設定ファイルの実名のみ、サブフォルダは用途ごとの拡張子のみ。
# .env やコード類は対象に含めない。
_MEM_RESTORE_ROOT_FILES = {
    "acme_account_key.pem", "adjust.json", "album_cache.json",
    "band_devices.json", "cert_jobs.json", "cert_status.json",
    "comms.json", "device_albums.json", "device_configs.json",
    "device_settings.json", "device_weather.json", "devices.json",
    "favorites.json", "favorites.txt", "feed_devices.json",
    "gas_ack_state.json", "gas_feed_contact.json", "gas_status.json",
    "geocode_cache.json", "heartbeats.json", "messages.json",
    "ops_settings.json", "peer_queue.json", "peer_report.json",
    "peer_role.json",
    "peer_seen.json", "peer_sync.json", "photo_index.json",
    "presets.json", "seen.json", "seen_pull.json", "self_update.json",
    "selfcert_account.json", "selfcert_state.json", "weather_cache.json",
    "weather_loc_cache.json", "weather_sent.json",
}
_MEM_RESTORE_SUBDIRS = {
    "spool": {".bin", ".png", ".jpg", ".jpeg"},
    "devlog": {".json", ".log"},
    # firmware/ は対象外 (v1.72.3)。登録は署名検査つきの通常経路に
    # 一本化し、メタデータも復元では戻さない。
}
# 容量上限 (v1.72、全体は v1.72.2 で引き締め)。実績 (最大の単体
# 約1MiB、全体 約30MiB) に余裕を持たせた値。超過分はデコード・
# 書き込みの前に読み飛ばす。
_MEM_ITEM_MAX = 4 * 1024 * 1024
_MEM_TOTAL_MAX = 40 * 1024 * 1024


def _mem_rel_allowed(rel):
    """基点からの相対パスが allowlist に合うか。単体サーバーでは
    データフォルダがアプリ配下の data/ になるため、その場合は
    接頭辞を外してから判定する。"""
    import os
    parts = rel.split(os.sep)
    if parts[0] == "data" and len(parts) > 1:
        parts = parts[1:]
    if len(parts) == 1:
        return parts[0] in _MEM_RESTORE_ROOT_FILES
    if len(parts) == 2:
        exts = _MEM_RESTORE_SUBDIRS.get(parts[0])
        if exts is None:
            return False
        return os.path.splitext(parts[1])[1].lower() in exts
    return False


def _mem_name_allowed(path):
    import os
    for root in _mem_restore_roots():
        rel = os.path.relpath(path, root)
        if rel.startswith(".."):
            continue
        if _mem_rel_allowed(rel):
            return True
    return False


def _mem_restore_target(entry):
    """復元先パスを決める (v1.71 で許可フォルダ配下に限定し、
    v1.72 で allowlist 方式に変更)。
    rel があればアプリ基準で解決し、無ければ絶対 path を使う。
    正規化後に許可フォルダの配下で、かつ allowlist に合う
    ファイルでなければ None。"""
    import os
    rel = entry.get("rel")
    if rel:
        base = os.path.dirname(os.path.abspath(__file__))
        target = _mem_under_roots(os.path.join(base, rel))
    else:
        path = entry.get("path") or ""
        if not path:
            return None
        target = _mem_under_roots(path)
    if target is None or not _mem_name_allowed(target):
        return None
    return target


_MEM_IMPORT_LOCK = threading.Lock()


# v1.72.6: 復元ペイロードの構造上限。実スナップショットの実測
# (texts 最大15件 / blobs 最大179件) の5倍超に置く。
_MEM_TEXTS_MAX = 256
_MEM_BLOBS_MAX = 1024


def _mem_validate_payload(payload) -> None:
    """復元ペイロードの構造を、書き込み前に検証する (v1.72.6)。
    型の想定外や件数の超過は ValueError で弾き、部分適用しない。
    項目単位の可否 (許可リスト・サイズ) は従来どおり
    _mem_import_locked 側のスキップで扱う。"""
    if not isinstance(payload, dict):
        raise ValueError("payload must be an object")
    for key, cap in (("texts", _MEM_TEXTS_MAX),
                     ("blobs", _MEM_BLOBS_MAX)):
        items = payload.get(key)
        if items is None:
            continue
        if not isinstance(items, list):
            raise ValueError(f"{key} must be a list")
        if len(items) > cap:
            raise ValueError(
                f"{key} has too many entries: {len(items)} > {cap}")
        for ent in items:
            if not isinstance(ent, dict):
                raise ValueError(f"{key} entry must be an object")
    for ent in payload.get("texts") or []:
        if not isinstance(ent.get("text", ""), str):
            raise ValueError("texts entry 'text' must be a string")
    for ent in payload.get("blobs") or []:
        if not isinstance(ent.get("data_b64", ""), str):
            raise ValueError("blobs entry 'data_b64' must be a string")


def mem_import(payload: dict) -> dict:
    """復元は常に1件ずつ直列に実行する (v1.72.3)。大きな本文の
    展開が同時に走ってメモリを圧迫しないようにするため。"""
    _mem_validate_payload(payload)
    with _MEM_IMPORT_LOCK:
        return _mem_import_locked(payload)


def _mem_import_locked(payload: dict) -> dict:
    """mem_export の内容を書き戻す (v1.40)。書き込みは通常経路を
    使うため、ディスクに書ければディスクへ、書けなければ再び
    メモリ保持になる。戻り値は項目ごとの行き先 (disk/memory)。"""
    import base64 as _b64
    results = {"texts": [], "blobs": [], "skipped": 0}
    total = 0
    for ent in payload.get("texts") or []:
        target = _mem_restore_target(ent)
        if not target:
            results["skipped"] += 1
            continue
        text = ent.get("text", "")
        n = len(text.encode("utf-8"))
        declared = ent.get("size")
        if n > _MEM_ITEM_MAX or total + n > _MEM_TOTAL_MAX or \
                (isinstance(declared, int) and declared > _MEM_ITEM_MAX):
            results["skipped"] += 1
            continue
        atomic_write_text(target, text,
                          backup=bool(ent.get("backup")),
                          mode=ent.get("mode"))
        total += n
        where = "memory" if _mem_text_get(target) is not None else "disk"
        results["texts"].append({"path": target, "where": where})
    for ent in payload.get("blobs") or []:
        target = _mem_restore_target(ent)
        if not target:
            results["skipped"] += 1
            continue
        b64 = ent.get("data_b64", "")
        declared = ent.get("size")
        # デコード前に、宣言サイズと Base64 長からの上限で弾く
        if (isinstance(declared, int) and declared > _MEM_ITEM_MAX) or \
                (len(b64) * 3) // 4 > _MEM_ITEM_MAX:
            results["skipped"] += 1
            continue
        try:
            data = _b64.b64decode(b64)
        except Exception:
            results["skipped"] += 1
            continue
        if len(data) > _MEM_ITEM_MAX or total + len(data) > _MEM_TOTAL_MAX:
            results["skipped"] += 1
            continue
        ok = store_bytes_with_fallback(target, data)
        total += len(data)
        results["blobs"].append({"path": target,
                                 "where": "disk" if ok else "memory"})
    results["text_count"] = len(results["texts"])
    results["blob_count"] = len(results["blobs"])
    print(f"[mem-fallback] import: texts={results['text_count']} "
          f"blobs={results['blob_count']} "
          f"skipped={results['skipped']}", flush=True)
    return results


def _atomic_write_text_disk(path, text: str, backup: bool = False,
                            mode=None) -> None:
    """atomic_write_text のディスク書き込み本体。失敗時は OSError を
    そのまま送出する (呼び出し側でメモリ保持に回す)。"""
    import os
    import shutil
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    if backup and p.is_file():
        try:
            shutil.copyfile(p, str(p) + ".bak")
        except Exception:
            pass
    tmp = p.with_name(p.name + f".tmp{os.getpid()}")
    tmp.write_text(text, encoding="utf-8")
    if mode is not None:
        os.chmod(tmp, mode)
    os.replace(tmp, p)


def atomic_write_text(path, text: str, backup: bool = False,
                      mode=None) -> None:
    """テキストファイルを原子的に書き込む (v1.35、S5)。同じフォルダの
    一時ファイルへ書いてから os.replace で差し替えるため、書き込み
    途中の電源断やクラッシュで本体が壊れたまま残らない。backup=True
    のときは差し替え前に既存の内容を '<ファイル名>.bak' へコピーし、
    load_json_file の復旧に使う。mode を渡すと差し替え前に一時
    ファイルへそのパーミッションを設定する (v1.36、S7: .env の
    0600 維持用)。
    v1.37: ディスク書き込みが OSError で失敗した場合は例外を出さず、
    内容をメモリに保留して処理を継続する (読み取りは保留分を優先し、
    書き込みが回復したら書き戻される)。"""
    try:
        _atomic_write_text_disk(path, text, backup=backup, mode=mode)
    except OSError as e:
        key = _mem_key(path)
        with _MEM_TEXTS_LOCK:
            _MEM_TEXTS[key] = (text, backup, mode)
        if key not in _MEM_NOTED:
            _MEM_NOTED.add(key)
            print(f"[mem-fallback] disk write failed ({e}); "
                  f"keeping in memory: {key}", flush=True)
        return
    key = _mem_key(path)
    with _MEM_TEXTS_LOCK:
        _MEM_TEXTS.pop(key, None)
        _MEM_NOTED.discard(key)
    _flush_pending_texts(force=True)


def load_json_file(path, default=None):
    """JSON ファイルを読む (v1.35、S5)。本体が壊れていたら '.bak'
    (atomic_write_text の backup で残した直前の正常な内容) を試し、
    それも読めなければ default を返す。
    v1.37: ディスクへ書けずメモリに保留中の新しい値があれば、
    ディスクより先にそちらを読む。"""
    _flush_pending_texts()
    txt = _mem_text_get(path)
    if txt is not None:
        try:
            return json.loads(txt)
        except Exception:
            pass
    try:
        cands = (Path(path), Path(str(path) + ".bak"))
    except Exception:
        return default
    for cand in cands:
        try:
            return json.loads(cand.read_text(encoding="utf-8"))
        except Exception:
            continue
    return default


def read_text_with_fallback(path):
    """テキストファイルを読む (v1.37)。メモリに保留中の新しい値が
    あればそれを返し、無ければ従来どおり Path.read_text の結果を
    返す (ファイルが無い場合などの例外も従来どおり送出する)。"""
    _flush_pending_texts()
    txt = _mem_text_get(path)
    if txt is not None:
        return txt
    return Path(path).read_text(encoding="utf-8")


# ---------------- リリース署名の検証 (v1.36、S1) ----------------
# OTA ファームと Python 自己更新 ZIP の発行者署名を検証する。方式は
# RSA-2048 / PKCS#1 v1.5 / SHA-256。秘密鍵はこの環境の保護フォルダ
# (hidden_files/signing/) にだけあり、サーバー・FW・配布物には
# 公開鍵 (n, e) だけを置く。検証は外部依存なしの純 Python で、
# pow の結果を DigestInfo 前缀つきの期待ブロックと厳密に照合する。
RELEASE_PUBKEY_E = 65537
RELEASE_PUBKEY_N = 0xd107f3852b97677d47b377ac357d27a6c3487504118429fa419e441a006e3ca034f07e3736b791606f6ae6fe58feef97c67f9223ee2f1ea549a25725f6ea8b359ccf97caf67a9a9987f703adb7e01d155b91b5b3719993a9f951a02c7de327b6ee7ac806f558f4d527b324a606d714ae1c571859bd4264e8b4c95bdde18cbfcbbe8aff31cb2486ca9048258e6b070a7e8f11ce9676c158c1901e51f52431b30a9e9f9e8d4cc518c150d1a07fe9a9815631356437ff2cb333f0953048fb90838c87e5fb0654aae489589f3c0badf286c1823e6fd637f85501030f55286c8de5023ff18bdffe5839dfa74d0be3b6f3a40ca81063ecaf3d57557ca1e0139860ef4d
# ASN.1 DigestInfo の前缀 (SHA-256 用、RFC 8017)
_RELEASE_DIGESTINFO_SHA256 = bytes.fromhex(
    "3031300d060960864801650304020105000420")


def release_files_field(files) -> str:
    """python-update の署名対象 files フィールドを作る。各エントリは
    {"name", "size", "sha256"} の dict で、"name:size:sha256" を
    名前順に ";" で連結した1行を返す。"""
    items = []
    for f in files or []:
        items.append((str(f["name"]), int(f["size"]), str(f["sha256"])))
    items.sort(key=lambda t: t[0])
    return ";".join(f"{name}:{size}:{sha}" for name, size, sha in items)


def release_canonical_text(kind, fields) -> str:
    """署名対象の canonical text (UTF-8、各行 "key=value\n" の連結、
    キーは種別ごとの固定順)。署名ツールと検証で同じ関数を使う。"""
    fields = fields or {}
    if kind == "esp32-firmware":
        lines = [("type", "esp32-firmware"),
                 ("version", str(fields.get("version", ""))),
                 ("board", str(fields.get("board", ""))),
                 ("size", str(int(fields.get("size", 0)))),
                 ("sha256", str(fields.get("sha256", "")))]
    elif kind == "python-update":
        files = fields.get("files")
        files_field = files if isinstance(files, str) \
            else release_files_field(files)
        lines = [("type", "python-update"),
                 ("version", str(fields.get("version", ""))),
                 ("files", files_field)]
    else:
        raise ValueError(f"unknown release type: {kind}")
    return "".join(f"{k}={v}\n" for k, v in lines)


def verify_release_sig(kind, fields, sig_b64) -> bool:
    """署名 (base64) が canonical text に対する正しい RSA 署名か
    検証する。形式不正・長さ不一致・改変・種別取り違えはすべて
    False (例外は出さない)。"""
    import base64 as _b64
    import hmac as _hmac
    try:
        text = release_canonical_text(kind, fields)
        sig = _b64.b64decode(sig_b64 or "", validate=True)
    except Exception:
        return False
    k = (RELEASE_PUBKEY_N.bit_length() + 7) // 8
    if len(sig) != k:
        return False
    s = int.from_bytes(sig, "big")
    if s >= RELEASE_PUBKEY_N:
        return False
    em = pow(s, RELEASE_PUBKEY_E, RELEASE_PUBKEY_N).to_bytes(k, "big")
    digest = hashlib.sha256(text.encode("utf-8")).digest()
    t = _RELEASE_DIGESTINFO_SHA256 + digest
    if k < len(t) + 11:
        return False
    expected = b"\x00\x01" + b"\xff" * (k - len(t) - 3) + b"\x00" + t
    return _hmac.compare_digest(em, expected)


def load_photo_index(path) -> dict:
    """photo_index.json (id -> {stem, dt}) を読む。無ければ空 dict。"""
    d = load_json_file(path, {})
    return d if isinstance(d, dict) else {}


def save_photo_index(path, index: dict) -> None:
    try:
        atomic_write_text(path, json.dumps(index, ensure_ascii=False))
    except Exception:
        pass


def _favorite_id_and_suffix(name: str):
    """お気に入りファイル名 → (写真ID, 接尾部)。旧形式 (ID名) で
    なければ None。接尾部は '_gdep.bin' / '_gdeb_dv<6字>.bin' の形で
    元の形を保持する (変種の _dv も含む)。"""
    if not name.endswith(".bin"):
        return None
    base = name[:-len(".bin")]
    dv = ""
    m = re.search(r"(_dv[0-9a-f]{6})$", base)
    if m:
        dv = m.group(1)
        base = base[:m.start()]
    for suf in ("_gdep", "_gdeb"):
        if base.endswith(suf):
            pid = base[:-len(suf)]
            if pid and not _DT_NAME_RE.match(pid):
                return pid, suf + dv + ".bin"
            return None
    return None


def remap_favorite_name(name: str, index: dict) -> str:
    """旧名 (ID名) のお気に入りを対応表で新名へ読み替える。
    対象外 (新名・対応表に無い ID) はそのまま返す。"""
    got = _favorite_id_and_suffix(str(name))
    if not got:
        return str(name)
    pid, suffix = got
    ent = index.get(pid)
    if not isinstance(ent, dict) or not ent.get("stem"):
        return str(name)
    return f"{ent['stem']}{suffix}"


def remap_favorite_names(names, index: dict) -> list:
    """お気に入り名の一覧を読み替える (順序保持、重複は除く)。"""
    out = []
    for n in names:
        m = remap_favorite_name(n, index)
        if m not in out:
            out.append(m)
    return out


def cleanup_old_spool(out_dir) -> list:
    """移行掃除 (v1.33、②): 日時で始まらない旧形式名のスプール .bin と
    対応する _preview.png を消す。消した .bin 名の一覧を返す。
    ack 帳簿の該当エントリはランナー側が一覧生成時に掃除する。"""
    out = Path(out_dir)
    removed = []
    if not out.is_dir():
        return removed
    for f in sorted(out.glob("*.bin")):
        if _DT_NAME_RE.match(f.name) or not _SPOOL_BIN_RE.search(f.name):
            continue
        try:
            f.unlink()
            removed.append(f.name)
            preview = out / (f.name[:-len(".bin")] + "_preview.png")
            if preview.is_file():
                preview.unlink()
        except Exception:
            pass
    return removed


# ---------------- 撮影場所の重ね表示 (v1.17) ----------------
# EXIF GPS から Nominatim (OpenStreetMap) で逆ジオコーディングし、
# 市区町村レベルの地名 (例: 東京都八王子市) を得る。座標を小数3桁に丸めた
# キーで geocode_cache.json にキャッシュし、同じ場所では再問い合わせしない。
# Nominatim の利用ポリシーに従い、実リクエストは1秒以上間隔をあける。
# 日本の address には都道府県名が入らないため、ISO3166-2 コードから補う。
JP_PREFECTURES = {
    "JP-01": "北海道", "JP-02": "青森県", "JP-03": "岩手県", "JP-04": "宮城県",
    "JP-05": "秋田県", "JP-06": "山形県", "JP-07": "福島県", "JP-08": "茨城県",
    "JP-09": "栃木県", "JP-10": "群馬県", "JP-11": "埼玉県", "JP-12": "千葉県",
    "JP-13": "東京都", "JP-14": "神奈川県", "JP-15": "新潟県", "JP-16": "富山県",
    "JP-17": "石川県", "JP-18": "福井県", "JP-19": "山梨県", "JP-20": "長野県",
    "JP-21": "岐阜県", "JP-22": "静岡県", "JP-23": "愛知県", "JP-24": "三重県",
    "JP-25": "滋賀県", "JP-26": "京都府", "JP-27": "大阪府", "JP-28": "兵庫県",
    "JP-29": "奈良県", "JP-30": "和歌山県", "JP-31": "鳥取県", "JP-32": "島根県",
    "JP-33": "岡山県", "JP-34": "広島県", "JP-35": "山口県", "JP-36": "徳島県",
    "JP-37": "香川県", "JP-38": "愛媛県", "JP-39": "高知県", "JP-40": "福岡県",
    "JP-41": "佐賀県", "JP-42": "長崎県", "JP-43": "熊本県", "JP-44": "大分県",
    "JP-45": "宮崎県", "JP-46": "鹿児島県", "JP-47": "沖縄県",
}

_GEO_LOCK = threading.Lock()
_GEO_LAST_TS = [0.0]


def exif_gps(img: Image.Image):
    """EXIF GPS から (緯度, 経度) を返す。無ければ None。"""
    try:
        gps = img.getexif().get_ifd(0x8825)
    except Exception:
        return None
    if not gps:
        return None

    def _dms(vals):
        try:
            d, m, s = (float(v) for v in vals)
            return d + m / 60.0 + s / 3600.0
        except Exception:
            return None

    lat = _dms(gps.get(2))
    lon = _dms(gps.get(4))
    if lat is None or lon is None or (lat == 0 and lon == 0):
        return None
    if str(gps.get(1, "N")).strip().upper().startswith("S"):
        lat = -lat
    if str(gps.get(3, "E")).strip().upper().startswith("W"):
        lon = -lon
    return (round(lat, 6), round(lon, 6))


def _geo_cache_load(path) -> dict:
    d = load_json_file(path, {})
    return d if isinstance(d, dict) else {}


def reverse_geocode(lat: float, lon: float, cache_path=None) -> str | None:
    """(緯度, 経度) -> '都道府県＋市区町村' の地名。失敗・該当なしは None。
    成功結果 (地名が空の場合も含む) はキャッシュし、再問い合わせしない。"""
    key = f"{lat:.3f},{lon:.3f}"
    cache = _geo_cache_load(cache_path) if cache_path else {}
    if key in cache:
        return cache[key] or None
    with _GEO_LOCK:
        # ロック待ちの間に他スレッドがキャッシュしたかもしれない
        cache = _geo_cache_load(cache_path) if cache_path else {}
        if key in cache:
            return cache[key] or None
        wait = 1.1 - (time.time() - _GEO_LAST_TS[0])
        if wait > 0:
            time.sleep(wait)
        place = None
        try:
            r = requests.get(
                "https://nominatim.openstreetmap.org/reverse",
                params={"lat": f"{lat:.6f}", "lon": f"{lon:.6f}",
                        "format": "jsonv2", "zoom": 14,
                        "accept-language": "ja"},
                headers={"User-Agent": "epd-google-photos-bridge/1.17 "
                                       "(personal photo frame)"},
                timeout=15)
            _GEO_LAST_TS[0] = time.time()
            r.raise_for_status()
            addr = (r.json() or {}).get("address") or {}
        except Exception as e:
            print(f"  geocode FAILED ({key}): {e}", file=sys.stderr)
            return None  # 失敗はキャッシュしない (次回再試行できるように)
        city = (addr.get("city") or addr.get("town") or addr.get("village")
                or addr.get("county") or "")
        state = addr.get("state") or ""
        if not state and addr.get("country_code") == "jp":
            state = JP_PREFECTURES.get(addr.get("ISO3166-2-lvl4") or "", "")
        place = (state + city).strip() or None
        if cache_path:
            try:
                cache[key] = place or ""
                atomic_write_text(cache_path,
                                  json.dumps(cache, ensure_ascii=False))
            except Exception:
                pass
        return place


def photo_place_str(img: Image.Image, cache_path=None) -> str | None:
    """写真の撮影場所 (市区町村レベルの地名)。GPS が無ければ None。"""
    gps = exif_gps(img)
    if not gps:
        return None
    return reverse_geocode(gps[0], gps[1], cache_path)


def build_stamp_text(img: Image.Image, ts_ms: int, adj: dict,
                     geo_cache_path=None) -> str | None:
    """重ね表示テキスト (撮影日 [+ 撮影場所]、改行区切り) を組み立てる。
    adj の date_stamp / date_place が ON の行だけを含む。どちらも無ければ
    None (何も焼かない)。"""
    lines = []
    if adj.get("date_stamp"):
        d = photo_date_str(img, ts_ms)
        if d:
            lines.append(d)
    if adj.get("date_place"):
        pl = photo_place_str(img, geo_cache_path)
        if pl:
            lines.append(pl)
    return "\n".join(lines) if lines else None


# ---------------- 天気予報の帯パッチ (v1.17) ----------------
# 変換 (convert_to_bin) では帯の土台 (無地) だけを用意し、配信の直前に
# apply_weather_patch で帯の行範囲だけを最新予報で差し替える。写真本体は
# 再変換しない。天気は Open-Meteo (キー不要) から取得し、30分キャッシュ。
# 取得に失敗したら前回キャッシュを使い、それも無ければ土台のまま送る。
WEATHER_DEFAULT_LAT = 35.6812   # 東京 (既定値。利用者の地域は設定で変更する)
WEATHER_DEFAULT_LON = 139.7671
WEATHER_CACHE_TTL = 30 * 60
WEATHER_CODE_JA = {
    0: "晴れ", 1: "晴れ", 2: "晴れ時々曇り", 3: "曇り",
    45: "霧", 48: "霧", 51: "霧雨", 53: "霧雨", 55: "霧雨", 56: "霧雨",
    57: "霧雨", 61: "雨", 63: "雨", 65: "大雨", 66: "雨", 67: "雨",
    71: "雪", 73: "雪", 75: "大雪", 77: "雪", 80: "にわか雨", 81: "雨",
    82: "激しい雨", 83: "雪", 85: "雪", 86: "雪", 95: "雷雨", 96: "雷雨",
    99: "雷雨",
}


def weather_strip_height(panel: str, adj: dict | None = None) -> int:
    """帯の高さ (px)。パネルの物理サイズが近いため、縦px数に比例させる
    (gdep 800x480 で 48px、gdeb 1200x1600 で 160px)。v1.30: adj の
    band_height (倍率%、既定100・範囲50〜200) で拡縮できる。端末側の
    合成はマニフェスト/ヘッダの高さを使うため、範囲はパネル高の
    半分までに制限する。"""
    _pw, ph = PANELS[panel]
    base = max(40, round(48 * ph / 480))
    pct = 100
    if adj:
        try:
            pct = int(adj.get("band_height", 100) or 100)
        except (TypeError, ValueError):
            pct = 100
    pct = min(200, max(50, pct))
    return max(24, min(ph // 2, round(base * pct / 100)))


def weather_strip_rows(panel: str, adj: dict):
    """帯の行範囲 (y0, y1) を返す。位置は adj の weather_pos (top/bottom)。"""
    _pw, ph = PANELS[panel]
    sh = weather_strip_height(panel, adj)
    if adj.get("weather_pos") == "top":
        return (0, sh)
    return (ph - sh, ph)


def band_rotation(panel: str, orientation, portrait_rotate) -> int:
    """帯ファイルの回転フラグ (EWX1 ヘッダ byte7)。設置向きがパネル
    本来の向きと異なる場合、帯は viewer 座標 (設置した人が見る向き)
    で組み、端末 (FW v2.22+) が回転しながら写真の側面列へ合成する。
    0=回転なし (従来形式)、1=サーバー回転 -90 度、2=同 +90 度。
    portrait_rotate が ±90 以外のときは従来形式に倒す (写真変換も
    ±90 前提のため)。"""
    if not orientation or orientation == PANEL_NATIVE.get(panel):
        return 0
    try:
        r = int(portrait_rotate)
    except (TypeError, ValueError):
        r = -90
    if r == 90:
        return 2
    if r == -90:
        return 1
    return 0


def band_viewer_width(panel: str) -> int:
    """回転帯の viewer 座標での帯の幅 (px)。パネルの高さpxに一致する
    (縦設置ではパネルの短辺が viewer の横幅になる)。"""
    return PANELS[panel][1]


def effective_band_orientation(ops: dict | None, base_orientation,
                               base_rotate) -> tuple:
    """帯の有効な設置向きを、実配信 (bridge.main) と同じ優先順位で
    解決する: 運用設定 (ops) > 基本値。戻り値は
    (orientation, portrait_rotate)。"""
    ops = ops or {}
    ori = ops.get("orientation", base_orientation)
    if ori not in ("landscape", "portrait"):
        ori = "landscape"
    rot = ops.get("portrait_rotate", base_rotate)
    try:
        rot = int(rot)
    except (TypeError, ValueError):
        rot = -90
    return ori, rot


def weather_colors(adj: dict):
    """(帯の背景色, 文字色)。背景は adj の weather_bg (white/black)。"""
    if adj.get("weather_bg") == "black":
        return (0, 0, 0), (255, 255, 255)
    return (255, 255, 255), (0, 0, 0)


def _wx_at(lst, i):
    try:
        v = lst[i]
        return None if v is None else float(v)
    except Exception:
        return None


def fetch_weather_openmeteo(lat: float, lon: float) -> dict:
    """Open-Meteo から今日・明日の予報と1週間予報を取る。
    戻り値: {"days": [{label, date, code, text, tmax, tmin, pop,
                       kind_am, kind_pm, tam, tpm, hours}, ...] (2日分),
             "week": [{date, code, kind, tmax, tmin, pop}, ...] (7日分)}
    (date は ISO形式の日付、code は WMO天気コード。気温・降水確率は
    int に丸め、欠けた項目は None。kind_am / kind_pm は時間別コード
    から求めた前半 (0〜12時) / 後半 (12〜24時) の代表区分 (v1.20)。
    時間別データが取れなければ None で、表示は従来の日別のみになる。
    v1.30: 帯のバリエーション (1時間式・1週間式・午前午後式) 用に
    日別を7日分取り、時間別の気温も保持する。hours はその日の
    [{h, code, kind, temp}] (24件)、tam / tpm は前半/後半の最高気温
    (時間別気温が無ければ None)。
    v1.30.1: 日の出・日の入り (sunrise / sunset、その日の0時からの分)
    と前半/後半の最低気温 (tamin / tpmin) を追加し、hours の各要素に
    夜かどうか (night: 日の入り後〜日の出前) を持たせる。"""
    r = requests.get(
        "https://api.open-meteo.com/v1/forecast",
        params={"latitude": f"{lat:.4f}", "longitude": f"{lon:.4f}",
                "daily": "weather_code,temperature_2m_max,"
                         "temperature_2m_min,precipitation_probability_max,"
                         "sunrise,sunset",
                "hourly": "weather_code,temperature_2m",
                "forecast_days": 7, "timezone": "Asia/Tokyo"},
        timeout=15)
    r.raise_for_status()
    payload = r.json() or {}
    daily = payload.get("daily") or {}
    # 時間別コード・気温を日付 -> {hour: (code, temp)} に整理する
    hourly = payload.get("hourly") or {}
    h_times = hourly.get("time") or []
    h_codes = hourly.get("weather_code") or []
    h_temps = hourly.get("temperature_2m") or []
    by_date = {}
    for i, t in enumerate(h_times):
        try:
            temp = h_temps[i] if i < len(h_temps) else None
            by_date.setdefault(str(t)[:10], {})[int(str(t)[11:13])] = (
                h_codes[i] if i < len(h_codes) else None, temp)
        except Exception:
            continue
    times = daily.get("time") or []
    labels = ["今日", "明日", "明後日"]
    all_days = []
    week = []
    for i in range(min(7, len(times))):
        code = _wx_at(daily.get("weather_code") or [], i)
        tmax = _wx_at(daily.get("temperature_2m_max") or [], i)
        tmin = _wx_at(daily.get("temperature_2m_min") or [], i)
        pop = _wx_at(daily.get("precipitation_probability_max") or [], i)
        hours_map = by_date.get(str(times[i]), {})
        kind_am = _wx_half_kind(
            [(hours_map.get(h) or (None, None))[0] for h in range(0, 12)])
        kind_pm = _wx_half_kind(
            [(hours_map.get(h) or (None, None))[0] for h in range(12, 24)])

        def _half_tmax(lo, hi):
            vals = []
            for h in range(lo, hi):
                ent = hours_map.get(h)
                if ent and ent[1] is not None:
                    try:
                        vals.append(float(ent[1]))
                    except (TypeError, ValueError):
                        pass
            return int(round(max(vals))) if vals else None

        def _half_tmin(lo, hi):
            vals = []
            for h in range(lo, hi):
                ent = hours_map.get(h)
                if ent and ent[1] is not None:
                    try:
                        vals.append(float(ent[1]))
                    except (TypeError, ValueError):
                        pass
            return int(round(min(vals))) if vals else None

        def _sun_min(lst):
            """日の出・日の入り (ISO文字列) → その日の0時からの分。"""
            v = lst[i] if i < len(lst) else None
            if not v:
                return None
            try:
                return int(str(v)[11:13]) * 60 + int(str(v)[14:16])
            except Exception:
                return None

        sunrise = _sun_min(daily.get("sunrise") or [])
        sunset = _sun_min(daily.get("sunset") or [])
        hours = []
        for h in range(24):
            ent = hours_map.get(h)
            hc = ent[0] if ent else None
            ht = ent[1] if ent else None
            mid = h * 60 + 30  # その時間帯の中央で昼夜を判定する
            night = bool((sunrise is not None and mid < sunrise)
                         or (sunset is not None and mid >= sunset))
            hours.append({
                "h": h,
                "code": int(hc) if hc is not None else None,
                "kind": weather_icon_kind(hc),
                "temp": int(round(float(ht))) if ht is not None else None,
                "night": night,
            })
        day = {
            "label": labels[i] if i < len(labels) else "",
            "date": str(times[i]) if i < len(times) else None,
            "code": int(code) if code is not None else None,
            "text": WEATHER_CODE_JA.get(int(code), "—") if code is not None else "—",
            "tmax": int(round(tmax)) if tmax is not None else None,
            "tmin": int(round(tmin)) if tmin is not None else None,
            "pop": int(round(pop)) if pop is not None else None,
            "kind_am": kind_am,
            "kind_pm": kind_pm,
            "tam": _half_tmax(0, 12),
            "tpm": _half_tmax(12, 24),
            "tamin": _half_tmin(0, 12),
            "tpmin": _half_tmin(12, 24),
            "sunrise": sunrise,
            "sunset": sunset,
            "hours": hours,
        }
        all_days.append(day)
        week.append({
            "date": day["date"], "code": day["code"],
            "kind": weather_icon_kind(day["code"]),
            "tmax": day["tmax"], "tmin": day["tmin"], "pop": day["pop"],
        })
    days = all_days[:2]
    if not days:
        raise ValueError("open-meteo: daily データがありません")
    return {"days": days, "week": week}


def current_weather(adj: dict, cache_path=None) -> dict | None:
    """現在の天気予報 (帯パッチ用)。adj の weather が OFF なら None。
    キャッシュ (30分) を優先し、取得失敗時は古いキャッシュ、それも
    無ければ None (帯は土台のままになる)。"""
    if not adj.get("weather"):
        return None
    try:
        lat = float(adj.get("weather_lat", WEATHER_DEFAULT_LAT))
    except (TypeError, ValueError):
        lat = WEATHER_DEFAULT_LAT
    try:
        lon = float(adj.get("weather_lon", WEATHER_DEFAULT_LON))
    except (TypeError, ValueError):
        lon = WEATHER_DEFAULT_LON
    key = f"{lat:.2f},{lon:.2f}"
    cache = {}
    if cache_path:
        d = load_json_file(cache_path, {})
        if isinstance(d, dict):
            cache = d
    if (cache.get("key") == key and cache.get("data")
            and time.time() - float(cache.get("fetched") or 0) < WEATHER_CACHE_TTL):
        return cache["data"]
    try:
        data = fetch_weather_openmeteo(lat, lon)
    except Exception as e:
        print(f"  weather fetch FAILED: {e}", file=sys.stderr)
        if cache.get("key") == key and cache.get("data"):
            return cache["data"]  # 前回キャッシュで配信を続ける
        return None
    if cache_path:
        try:
            atomic_write_text(cache_path, json.dumps(
                {"key": key, "fetched": time.time(), "data": data},
                ensure_ascii=False))
        except Exception:
            pass
    return data


# 天気帯の配色 (パレットの実色のみを使う。量子化は method="none" の
# 最近傍なので中間色は避ける)
WX_RED = (255, 0, 0)        # 最高気温
WX_BLUE = (0, 0, 255)       # 最低気温・雨粒・雪印
WX_YELLOW = (255, 255, 0)   # 稲妻
WX_GRAY = (220, 220, 220)   # 雲 (gdeb では最近傍で白になる)
WEEKDAY_JA = "月火水木金土日"


def weather_icon_kind(code) -> str | None:
    """WMO天気コード → アイコン種別 (sun/sun_cloud/cloud/rain/snow/
    thunder/fog)。不明なコードは None (アイコンなし)。"""
    if code is None:
        return None
    try:
        c = int(code)
    except (TypeError, ValueError):
        return None
    if c in (0, 1):
        return "sun"
    if c == 2:
        return "sun_cloud"
    if c == 3:
        return "cloud"
    if c in (45, 48):
        return "fog"
    if c in (51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82):
        return "rain"
    if c in (71, 73, 75, 77, 83, 85, 86):
        return "snow"
    if c in (95, 96, 99):
        return "thunder"
    return None


# 区分 → 表示名 (「晴れ後曇り」のような時間変化の文言用、v1.20)
WX_KIND_JA = {"sun": "晴れ", "sun_cloud": "晴れ時々曇り", "cloud": "曇り",
              "rain": "雨", "snow": "雪", "thunder": "雷雨", "fog": "霧"}
# 代表区分が同数のときの優先度 (目立つ天気を代表にする)
WX_KIND_SEVERITY = {"thunder": 6, "snow": 5, "rain": 4, "fog": 3,
                    "cloud": 2, "sun_cloud": 1, "sun": 0}


def _wx_half_kind(codes) -> str | None:
    """時間別WMOコードの列 (半日分) → 代表区分。最頻の区分を選び、
    同数なら目立つ天気 (雷雨 > 雪 > 雨 > 霧 > 曇り > 晴れ時々曇り >
    晴れ) を優先する。有効なコードが無ければ None。"""
    counts = {}
    for c in codes or []:
        k = weather_icon_kind(c)
        if k:
            counts[k] = counts.get(k, 0) + 1
    if not counts:
        return None
    return max(counts, key=lambda k: (counts[k], WX_KIND_SEVERITY[k]))


def _wx_date_label(d: dict) -> str:
    """日のラベル。date (ISO形式) があれば「11/24(火)」、無ければ
    従来の label (今日/明日) にフォールバックする。"""
    iso = d.get("date")
    if iso:
        try:
            dt = datetime.date.fromisoformat(str(iso)[:10])
            return f"{dt.month}/{dt.day}({WEEKDAY_JA[dt.weekday()]})"
        except Exception:
            pass
    return str(d.get("label", "") or "")


def _icon_cloud(dr, x, y, s, fg, fill=None):
    """雲を (x, y) から幅 s の箱に描く (v1.60 で GAS 資産の画法に
    統一)。高さは幅の 0.62 倍。塗りの上に黒い弧と底線で輪郭を付ける。
    fill を変えると霧用の白雲になる。"""
    if fill is None:
        fill = WX_GRAY
    w = s
    h = w * 0.62
    lw = max(1, round(w * 0.045))
    parts = [
        (x, y + h * 0.25, x + w * 0.45, y + h),
        (x + w * 0.28, y, x + w * 0.78, y + h * 0.85),
        (x + w * 0.55, y + h * 0.30, x + w, y + h),
    ]
    for box in parts:
        dr.ellipse(box, fill=fill)
    dr.rectangle((x + w * 0.02, y + h * 0.55, x + w * 0.98, y + h * 0.98),
                 fill=fill)
    for box in parts:
        dr.arc(box, 180, 360, fill=(0, 0, 0), width=lw)
    dr.line((x + w * 0.01, y + h * 0.99, x + w * 0.99, y + h * 0.99),
            fill=(0, 0, 0), width=lw)


def _icon_sun(dr, cx, cy, r, fg):
    """太陽を中心 (cx, cy)・半径 r で描く (v1.60 で GAS 資産の画法に
    統一: 赤い光条は黒の下地付き、円は赤の塗りに黒輪郭)。"""
    w = max(1, round(r * 0.22))
    halo = w + max(1, round(r * 0.12))
    for k in range(8):
        a = math.pi * k / 4
        x0 = cx + (r * 1.12) * math.cos(a)
        y0 = cy + (r * 1.12) * math.sin(a)
        x1 = cx + (r * 1.59) * math.cos(a)
        y1 = cy + (r * 1.59) * math.sin(a)
        dr.line((x0, y0, x1, y1), fill=(0, 0, 0), width=halo)
        dr.line((x0, y0, x1, y1), fill=WX_RED, width=w)
    dr.ellipse((cx - r, cy - r, cx + r, cy + r), fill=WX_RED,
               outline=(0, 0, 0), width=max(1, round(r * 0.16)))


def _icon_moon(dr, cx, cy, r, fg):
    """三日月を中心 (cx, cy)・半径 r で描く (v1.30.1、夜の晴れ用)。
    黄色い円に、帯の背景色の円を右上へずらして重ねて三日月にする。
    背景色は fg (黒/白) から推定する (weather_colors の組合わせ専用)。"""
    bgc = (0, 0, 0) if fg == (255, 255, 255) else (255, 255, 255)
    lw = max(1, round(r / 6))
    dr.ellipse((cx - r, cy - r, cx + r, cy + r), fill=WX_YELLOW,
               outline=(0, 0, 0), width=lw)
    cr = r * 0.84
    ccx, ccy = cx + r * 0.44, cy - r * 0.30
    dr.ellipse((ccx - cr, ccy - cr, ccx + cr, ccy + cr), fill=bgc)


def draw_weather_icon(dr, kind, x, y, s, fg):
    """天気アイコンを (x, y) から一辺 s の箱に描く。色はパレット実色。
    v1.60 で GAS 側のアイコン資産 (256px 画法) の配置・輪郭に統一
    した: 黒い輪郭とハロー付き、霧は白雲に黒の 3 本線、雷は黒縁の
    黄色い稲妻、雨粒は黒の下地付き。fg は月の背景推定にだけ使う。"""
    if kind == "sun":
        _icon_sun(dr, x + s * 0.5, y + s * 0.5, s * 0.227, fg)
    elif kind == "moon":
        _icon_moon(dr, x + s / 2, y + s / 2, s * 0.32, fg)
    elif kind == "moon_cloud":
        _icon_moon(dr, x + s * 0.34, y + s * 0.32, s * 0.21, fg)
        _icon_cloud(dr, x + s * 0.24, y + s * 0.42, s * 0.70, fg)
    elif kind == "sun_cloud":
        _icon_sun(dr, x + s * 0.344, y + s * 0.328, s * 0.156, fg)
        _icon_cloud(dr, x + s * 0.242, y + s * 0.461, s * 0.703, fg)
    elif kind == "cloud":
        _icon_cloud(dr, x + s * 0.109, y + s * 0.227, s * 0.781, fg)
    elif kind == "rain":
        _icon_cloud(dr, x + s * 0.148, y + s * 0.070, s * 0.703, fg)
        for fx in (0.273, 0.5, 0.727):
            dr.line((x + fx * s, y + s * 0.695, x + (fx - 0.078) * s,
                     y + s * 0.906), fill=(0, 0, 0),
                    width=max(1, round(s * 0.066)))
            dr.line((x + fx * s, y + s * 0.695, x + (fx - 0.078) * s,
                     y + s * 0.906), fill=WX_BLUE,
                    width=max(1, round(s * 0.039)))
    elif kind == "snow":
        _icon_cloud(dr, x + s * 0.148, y + s * 0.070, s * 0.703, fg)
        for fx in (0.273, 0.5, 0.727):
            cx, cy, r = x + fx * s, y + s * 0.8125, s * 0.066
            for (dx, dy) in ((1, 0), (0.5, 0.87), (0.5, -0.87)):
                dr.line((cx - dx * r, cy - dy * r, cx + dx * r, cy + dy * r),
                        fill=WX_BLUE, width=max(1, round(s * 0.031)))
    elif kind == "thunder":
        _icon_cloud(dr, x + s * 0.148, y + s * 0.070, s * 0.703, fg)
        pts = [(0.547, 0.625), (0.406, 0.906), (0.5, 0.906),
               (0.4375, 1.0), (0.641, 0.734), (0.539, 0.734),
               (0.625, 0.625)]
        dr.polygon([(x + px * s, y + py * s) for (px, py) in pts],
                   fill=WX_YELLOW, outline=(0, 0, 0),
                   width=max(1, round(s * 0.027)))
    elif kind == "fog":
        _icon_cloud(dr, x + s * 0.148, y + s * 0.031, s * 0.703, fg,
                    fill=(255, 255, 255))
        for fy in (0.711, 0.836, 0.906):
            dr.line((x + s * 0.203, y + fy * s, x + s * 0.797, y + fy * s),
                    fill=(0, 0, 0), width=max(1, round(s * 0.039)))


def render_weather_strip(panel: str, adj: dict, wx: dict,
                         height: int | None = None,
                         width: int | None = None) -> Image.Image:
    """帯の画像 (パネル幅 x 帯高さ) を描く。表示バリエーションは
    adj の weather_style (arrow/ampm/hourly/weekly、既定 arrow)
    で切り替える (v1.30)。arrow (今日明日) は GAS 側の帯と同じ
    レイアウトで、合成アイコン + 日付・気温・降水確率を 2 日分
    並べる。wx が無ければ土台 (無地) のまま。
    height を指定すると帯高さの代わりにその高さで描く (メッセージとの
    マージ表示で帯を上下に割るときに使う)。width を指定するとその幅で
    描く (回転帯を viewer 座標で組むとき、v1.31)。"""
    pw = int(width) if width else PANELS[panel][0]
    sh = height or weather_strip_height(panel, adj)
    bg, fg = weather_colors(adj)
    img = Image.new("RGB", (pw, sh), bg)
    days = (wx or {}).get("days") or []
    if not days:
        return img
    dr = ImageDraw.Draw(img)
    _draw_weather_styled(dr, pw, sh, wx, adj, 0, 0, fg)
    return img


# 天気帯の表示バリエーション (v1.30 / v1.30.1)
WEATHER_STYLES = ("arrow", "ampm", "hourly", "weekly")


def weather_style_list(adj) -> list:
    """選択中の表示バリエーション一覧。adj の weather_styles
    (リスト、v1.30.1 の複数選択) を優先し、無ければ従来の単一値
    weather_style を1要素のリストとして読む (互換)。不正な値と
    重複は落とし、空なら ["arrow"]。v1.60 で廃止した classic は
    保存済み設定に残っていても読み捨てる。"""
    out = []
    raw = (adj or {}).get("weather_styles")
    if isinstance(raw, (list, tuple)):
        for s in raw:
            s = str(s)
            if s in WEATHER_STYLES and s not in out:
                out.append(s)
    if not out:
        s = str((adj or {}).get("weather_style") or "arrow")
        out = [s if s in WEATHER_STYLES else "arrow"]
    return out


def weather_style_at(adj, generated) -> str:
    """生成時刻 generated の帯で使うバリエーションを決定的に選ぶ。
    複数選択時は、生成サイクル (weather_refresh_sec 刻み) が進む
    ごとに選択リストを順送りする。状態を持たないため、同じ
    generated では常に同じスタイルになる (v1.30.1)。"""
    styles = weather_style_list(adj)
    if len(styles) == 1:
        return styles[0]
    step = max(1, weather_refresh_sec(adj))
    return styles[(int(generated or 0) // step) % len(styles)]


def _draw_weather_styled(dr, avail_w: int, sh: int, wx: dict, adj: dict,
                         x0: int, y0: int, fg, now: float | None = None):
    """天気の内容を (x0, y0) から幅 avail_w・高さ sh の箱に描く。
    adj の weather_style でバリエーションを選び、必要なデータが
    無い・箱に収まらない場合は今日明日式 (arrow) にフォールバック
    する。weather_style が単一値でない場合 (複数選択のプレビュー
    等) は選択リストの先頭を使う。実際に配信する帯では
    band_file_build が生成時刻から選んだスタイルを weather_style
    に入れて渡す (v1.30.1)。"""
    style = str((adj or {}).get("weather_style") or "")
    if style not in WEATHER_STYLES:
        style = weather_style_list(adj)[0]
    days = (wx or {}).get("days") or []
    drawn = False
    if style == "arrow":
        drawn = _draw_weather_today(dr, avail_w, sh, days, x0, y0, fg, adj)
    elif style == "ampm":
        drawn = _draw_weather_ampm(dr, avail_w, sh, days, x0, y0, fg,
                                   now=now)
    elif style == "hourly":
        drawn = _draw_weather_hourly(dr, avail_w, sh, wx, x0, y0, fg,
                                     now=now)
    elif style == "weekly":
        drawn = _draw_weather_weekly(dr, avail_w, sh, wx, x0, y0, fg)
    if not drawn and style != "arrow":
        _draw_weather_today(dr, avail_w, sh, days, x0, y0, fg, adj)


def _wx_text_w(dr, text, font) -> int:
    bb = dr.textbbox((0, 0), text, font=font)
    return bb[2] - bb[0]


def _wx_draw_temp_pair(dr, x, ty, d, font, fg):
    """「17/6」を最高=赤・最低=青で描き、進んだ x を返す。
    単位記号は付けない (v1.61、午前・午後式用)。"""
    if d.get("tmax") is not None:
        t = f"{d['tmax']}"
        dr.text((x, ty), t, font=font, fill=WX_RED, stroke_width=1, stroke_fill=WX_RED)
        x += _wx_text_w(dr, t, font)
    if d.get("tmax") is not None and d.get("tmin") is not None:
        dr.text((x, ty), "/", font=font, fill=fg, stroke_width=1, stroke_fill=fg)
        x += _wx_text_w(dr, "/", font)
    if d.get("tmin") is not None:
        t = f"{d['tmin']}"
        dr.text((x, ty), t, font=font, fill=WX_BLUE, stroke_width=1, stroke_fill=WX_BLUE)
        x += _wx_text_w(dr, t, font)
    return x


def _wx_icon_spec(d):
    """1 日分のアイコン構成を GAS 側 (wxIconSpec_) と同じ規則で決める。
    (kind,) = 単独アイコン、(a, b, "arrow") = 前半→後半の変化、
    (a, b, "slash") = 時々 (晴れ時々曇り)。"""
    kam, kpm = d.get("kind_am"), d.get("kind_pm")
    if kam in WX_KIND_JA and kpm in WX_KIND_JA and kam != kpm:
        return (kam, kpm, "arrow")
    try:
        code = int(d.get("code"))
    except (TypeError, ValueError):
        code = None
    if code == 2:
        return ("sun", "cloud", "slash")
    kind = kam if kam in WX_KIND_JA else weather_icon_kind(code)
    if kind is None and kpm in WX_KIND_JA:
        kind = kpm
    return (kind,) if kind else ()


def _wx_draw_spec_icon(dr, spec, bx, by, b, fg):
    """アイコン構成 (spec) を (bx, by) から一辺 b の箱に描く。
    合成時は GAS 側 (wxPlaceIcons_) と同じ配置: 前半を左上に 0.60b、
    後半を右下に 0.60b、区切り (矢印/スラッシュ) を中央に 0.66b。"""
    if not spec:
        return
    if len(spec) == 1:
        draw_weather_icon(dr, spec[0], bx, by, b, fg)
        return
    ka, kb, sep = spec
    mini = b * 0.60
    draw_weather_icon(dr, ka, bx, by, mini, fg)
    draw_weather_icon(dr, kb, bx + b * 0.40, by + b * 0.40, mini, fg)
    sx, sy, ss = bx + b * 0.17, by + b * 0.17, b * 0.66
    halo = max(2, round(b * 0.077))
    core = max(1, round(b * 0.039))
    if sep == "slash":
        p0 = (sx + ss * 0.617, sy + ss * 0.305)
        p1 = (sx + ss * 0.383, sy + ss * 0.695)
        dr.line((p0, p1), fill=(255, 255, 255), width=halo)
        dr.line((p0, p1), fill=(0, 0, 0), width=core)
    else:  # arrow: 左上→右下の直線矢印 (GAS 資産の画法)
        p0 = (sx + ss * 0.344, sy + ss * 0.344)
        p1 = (sx + ss * 0.625, sy + ss * 0.625)
        dr.line((p0, p1), fill=(255, 255, 255), width=halo)
        dr.line((p0, p1), fill=(0, 0, 0), width=core)
        dr.polygon([(sx + ss * 0.656, sy + ss * 0.5),
                    (sx + ss * 0.656, sy + ss * 0.672),
                    (sx + ss * 0.484, sy + ss * 0.672)], fill=(0, 0, 0))


def _draw_weather_today(dr, avail_w, sh, days, x0, y0, fg,
                        adj=None) -> bool:
    """今日明日式 (v1.60、旧カーブ矢印を GAS 側の帯に完全準拠させて
    改名): 今日・明日の 2 日分を半分ずつ並べ、各日は「合成アイコン
    + 日付 (M/D(曜)) / 最高℃・最低℃・降水確率」の GAS 帯と同じ
    レイアウト。日本語の天気名は出さない。日が無ければ False。
    v1.85: adj の band_layout=large_top のときは降水確率を出さず、
    日付と気温を同じ大きさに拡大する (端末別設定で勝浦だけに
    適用する想定)。v1.87: 曜日括弧を半角にし、large_top の
    文字を帯高さの約41.7% (240px帯で100px) へ拡大、2行の
    実インク高さで帯領域の上下中央に、アイコン+文字の
    ブロックごと各セルの左右中央にも配置する。"""
    groups = [d for d in (days or [])[:2]]
    if not groups:
        return False
    large = (adj or {}).get("band_layout") == "large_top"
    cell_w = avail_w / 2
    b = sh * 0.88
    if large:
        size_d = size_t = max(8, int(sh * 0.4167))
    else:
        size_d = max(8, int(sh * 0.278))
        size_t = max(8, int(sh * 0.231))
    font_d = _load_font_cjk(size_d)

    def _label(d):
        if not d.get("date"):
            return ""
        try:
            dt = datetime.date.fromisoformat(str(d["date"])[:10])
            return f"{dt.month}/{dt.day}({WEEKDAY_JA[dt.weekday()]})"
        except Exception:
            return ""

    def _temp_segs(d, font):
        segs = []
        if d.get("tmax") is not None and d.get("tmin") is not None:
            segs += [(f"{d['tmax']}℃", WX_RED), ("/", fg),
                     (f"{d['tmin']}℃", WX_BLUE)]
        if not large and d.get("pop") is not None:
            segs.append((f" 雨{d['pop']}%", fg))
        return segs

    def _segs_w(segs, font):
        return sum(_wx_text_w(dr, t, font) for t, _c in segs)

    # 文字行がセルの文字幅に収まるまでフォントを縮小する
    # (large_top では日付行も対象にし、日付と気温は同サイズを保つ)
    text_w_max = cell_w - sh * 0.95 - 4
    font_t = _load_font_cjk(size_t)
    while size_t > 8 and any(
            _segs_w(_temp_segs(d, font_t), font_t) > text_w_max
            or (large and _wx_text_w(dr, _label(d), font_d) > text_w_max)
            for d in groups):
        size_t = int(size_t * 0.9)
        font_t = _load_font_cjk(size_t)
        if large:
            size_d = size_t
            font_d = font_t
    bb1 = dr.textbbox((0, 0), "Hg", font=font_d)
    bb2 = dr.textbbox((0, 0), "Hg", font=font_t)
    h1, h2 = bb1[3] - bb1[1], bb2[3] - bb2[1]
    if large:
        gap = max(1, int(sh * 0.02))
        pitch = bb1[1] + h1 + gap - bb2[1]
        # 実文字列のインク上下端で測って帯の上下中央に置く
        # (Hg 基準だと下に余白が偏るため)
        tops, bottoms = [], []
        for d in groups:
            if _label(d):
                tops.append(dr.textbbox((0, 0), _label(d),
                                        font=font_d)[1])
            ttxt = "".join(t for t, _c in _temp_segs(d, font_t))
            if ttxt:
                bottoms.append(dr.textbbox((0, 0), ttxt,
                                           font=font_t)[3])
        ink_top = min(tops) if tops else bb1[1]
        ink_bot = pitch + (max(bottoms) if bottoms else bb2[3])
        ty1 = y0 + (sh - (ink_bot - ink_top)) // 2 - ink_top
        ty2 = ty1 + pitch
    else:
        gap = max(1, int(sh * 0.05))
        ty1 = y0 + (sh - (h1 + gap + h2)) // 2 - bb1[1]
        ty2 = ty1 + bb1[1] + h1 + gap - bb2[1]
    for i, d in enumerate(groups):
        cell_x = x0 + i * cell_w
        if large:
            # アイコン+文字ブロックをセルの左右中央に置く
            text_w = max(_wx_text_w(dr, _label(d), font_d),
                         _segs_w(_temp_segs(d, font_t), font_t))
            block_w = sh * 0.93 + text_w
            icon_x = cell_x + max(0, (cell_w - block_w) / 2)
            tx = icon_x + sh * 0.93
        else:
            icon_x = cell_x + sh * 0.02
            tx = cell_x + sh * 0.95
        _wx_draw_spec_icon(dr, _wx_icon_spec(d),
                           icon_x, y0 + sh * 0.06, b, fg)
        label = _label(d)
        if label:
            dr.text((tx, ty1), label, font=font_d, fill=fg, stroke_width=1, stroke_fill=fg)
        x = tx
        for t, c in _temp_segs(d, font_t):
            dr.text((x, ty2), t, font=font_t, fill=c, stroke_width=1, stroke_fill=c)
            x += _wx_text_w(dr, t, font_t)
    return True


def _draw_weather_ampm(dr, avail_w, sh, days, x0, y0, fg,
                       now: float | None = None) -> bool:
    """午前・午後式 (v1.30 / v1.30.1): 「今からの12時間×2枠」を
    並べる。現在時刻 (JST) が午前なら [今日AM, 今日PM]、午後
    (12時以降) なら [今日PM, 明日AM]。各枠は「日付 (M/D) + AM/PM
    + アイコン + 最高/最低気温」。気温は時間別の前半/後半の最高
    (tam/tpm) と最低 (tamin/tpmin)。時間別データが無ければ False
    (今日明日式にフォールバック)。"""
    if not days:
        return False
    now = time.time() if now is None else now
    jst = datetime.timezone(datetime.timedelta(hours=9))
    cur_h = datetime.datetime.fromtimestamp(now, jst).hour
    frames = []  # (day, "AM"/"PM", half key)
    if cur_h < 12:
        frames = [(days[0], "AM", "am"), (days[0], "PM", "pm")]
    else:
        frames = [(days[0], "PM", "pm")]
        if len(days) >= 2:
            frames.append((days[1], "AM", "am"))
    built = []
    for d, label, half in frames:
        kind = d.get("kind_am") if half == "am" else d.get("kind_pm")
        kind = kind or weather_icon_kind(d.get("code"))
        tmax = d.get("tam") if half == "am" else d.get("tpm")
        tmin = d.get("tamin") if half == "am" else d.get("tpmin")
        date_txt = ""
        if d.get("date"):
            try:
                dt = datetime.date.fromisoformat(str(d["date"])[:10])
                date_txt = f"{dt.month}/{dt.day}"
            except Exception:
                date_txt = ""
        built.append((date_txt, label, kind, tmax, tmin))
    if all(b[2] is None for b in built):
        return False

    def _layout(f):
        icon_s = max(8, int(sh * 0.70 * f))
        font_l = _load_font_cjk(max(8, int(sh * 0.34 * f)))
        font_t = _load_font_cjk(max(8, int(sh * 0.40 * f)))
        gap = max(3, int(sh * 0.10 * f))
        total = day_gap * (len(built) - 1)
        widths = []
        for date_txt, label, kind, tmax, tmin in built:
            w = 0
            if date_txt:
                w += _wx_text_w(dr, date_txt, font_l) + gap
            w += _wx_text_w(dr, label, font_l)
            if kind:
                w += gap + icon_s
            tw = 0
            if tmax is not None:
                tw += _wx_text_w(dr, f"{tmax}°", font_t)
            if tmax is not None and tmin is not None:
                tw += _wx_text_w(dr, "/", font_t)
            if tmin is not None:
                tw += _wx_text_w(dr, f"{tmin}°", font_t)
            if tw:
                w += gap + tw
            widths.append(w)
            total += w
        return icon_s, font_l, font_t, gap, widths, total

    day_gap = max(10, int(sh * 0.5))
    f = 1.0
    icon_s, font_l, font_t, gap, widths, total = _layout(f)
    while total > avail_w - 8 and f > 0.3:
        f *= 0.88
        icon_s, font_l, font_t, gap, widths, total = _layout(f)
    if total > avail_w - 8:
        return False
    iy = y0 + (sh - icon_s) // 2
    bb = dr.textbbox((0, 0), "Hg", font_l)
    ty_l = y0 + (sh - (bb[3] - bb[1])) // 2 - bb[1]
    bb = dr.textbbox((0, 0), "Hg", font_t)
    ty_t = y0 + (sh - (bb[3] - bb[1])) // 2 - bb[1]
    x = x0 + (avail_w - total) // 2
    for gi, (date_txt, label, kind, tmax, tmin) in enumerate(built):
        if gi:
            x += day_gap
        if date_txt:
            dr.text((x, ty_l), date_txt, font=font_l, fill=fg, stroke_width=1, stroke_fill=fg)
            x += _wx_text_w(dr, date_txt, font_l) + gap
        dr.text((x, ty_l), label, font=font_l, fill=fg, stroke_width=1, stroke_fill=fg)
        x += _wx_text_w(dr, label, font_l)
        if kind:
            x += gap
            draw_weather_icon(dr, kind, x, iy, icon_s, fg)
            x += icon_s
        if tmax is not None or tmin is not None:
            x += gap
            x = _wx_draw_temp_pair(dr, x, ty_t,
                                   {"tmax": tmax, "tmin": tmin},
                                   font_t, fg)
    return True


def _draw_weather_hourly(dr, avail_w, sh, wx, x0, y0, fg,
                         now: float | None = None) -> bool:
    """1時間式 (v1.30 / v1.30.1): 現在時刻 (JST) から数時間分を、時刻の数字と
    1時間ごとのアイコンで並べ、アイコンの下に気温 (単位記号なし)
    も添える (v1.61 で帯高さによらず常時表示)。夜の時間帯の晴れ
    アイコンは月のマークになる。時間別データが無い・4時間分も
    収まらなければ False。"""
    days = (wx or {}).get("days") or []
    if not days:
        return False
    now = time.time() if now is None else now
    jst = datetime.timezone(datetime.timedelta(hours=9))
    cur_h = datetime.datetime.fromtimestamp(now, jst).hour
    entries = []
    for di, d in enumerate(days[:2]):
        hours = d.get("hours") or []
        for ent in hours:
            if di == 0 and int(ent.get("h", 0)) < cur_h:
                continue
            if ent.get("kind"):
                entries.append(ent)
    if len(entries) < 4:
        return False
    show_temp = True
    icon_s = int(sh * 0.46)
    font_h = _load_font_cjk(max(8, int(sh * 0.24)))
    font_t = _load_font_cjk(max(8, int(sh * 0.20)))
    gap = max(3, int(sh * 0.10))
    cell_w = icon_s + gap
    n = min(10, len(entries), max(1, (avail_w - 8 + gap) // cell_w))
    if n < 4:
        return False
    entries = entries[:n]
    total = n * icon_s + (n - 1) * gap
    x = x0 + (avail_w - total) // 2
    bbh = dr.textbbox((0, 0), "Hg", font=font_h)
    th_h = bbh[3] - bbh[1]
    label_y = y0 + max(1, int(sh * 0.04)) - bbh[1]
    icon_y = y0 + max(1, int(sh * 0.04)) + th_h + max(1, int(sh * 0.05))
    bbt = dr.textbbox((0, 0), "Hg", font=font_t)
    temp_y = icon_y + icon_s + max(1, int(sh * 0.03)) - bbt[1]
    for ent in entries:
        t = str(int(ent["h"]))
        tw = _wx_text_w(dr, t, font_h)
        dr.text((x + (icon_s - tw) / 2, label_y),
                t, font=font_h, fill=fg, stroke_width=1, stroke_fill=fg)
        kind = ent["kind"]
        if ent.get("night"):
            # 夜 (日の入り後〜日の出前) の晴れは月のマークにする
            # (v1.30.1)。night は取得時に日の出・日の入りから付ける
            kind = {"sun": "moon", "sun_cloud": "moon_cloud"}.get(
                kind, kind)
        draw_weather_icon(dr, kind, x, icon_y, icon_s, fg)
        if show_temp and ent.get("temp") is not None:
            tt = f"{ent['temp']}"
            tw2 = _wx_text_w(dr, tt, font_t)
            dr.text((x + (icon_s - tw2) / 2, temp_y), tt,
                    font=font_t, fill=fg, stroke_width=1, stroke_fill=fg)
        x += cell_w
    return True


def _draw_weather_weekly(dr, avail_w, sh, wx, x0, y0, fg) -> bool:
    """1週間式 (v1.30): 7日分を曜日 (1文字)・アイコン・最高/最低
    気温のセルで並べる。日別データが4日分未満なら False。"""
    week = (wx or {}).get("week") or []
    if len(week) < 4:
        days = (wx or {}).get("days") or []
        week = [{"date": d.get("date"), "code": d.get("code"),
                 "kind": weather_icon_kind(d.get("code")),
                 "tmax": d.get("tmax"), "tmin": d.get("tmin")}
                for d in days]
    if len(week) < 4:
        return False
    week = week[:7]
    n = len(week)
    cell_w = avail_w / n
    font_w = _load_font_cjk(max(8, int(sh * 0.24)))
    icon_s = int(sh * 0.40)
    font_t = _load_font_cjk(max(8, int(sh * 0.22)))
    # 気温がセル幅に収まるまでフォントを縮小する
    while font_t.size > 8:
        worst = 0
        for d in week:
            s = ""
            if d.get("tmax") is not None:
                s += f"{d['tmax']}"
            if d.get("tmax") is not None and d.get("tmin") is not None:
                s += "/"
            if d.get("tmin") is not None:
                s += f"{d['tmin']}"
            worst = max(worst, _wx_text_w(dr, s, font_t))
        if worst <= cell_w - 4:
            break
        font_t = _load_font_cjk(font_t.size - 1)
    bb = dr.textbbox((0, 0), "Hg", font=font_w)
    wd_y = y0 + max(0, int(sh * 0.03)) - bb[1]
    icon_y = y0 + (sh - icon_s) // 2 + int(sh * 0.06)
    bb = dr.textbbox((0, 0), "Hg", font=font_t)
    temp_y = y0 + sh - (bb[3] - bb[1]) - max(1, int(sh * 0.05)) - bb[1]
    for i, d in enumerate(week):
        cx = x0 + i * cell_w
        wd = ""
        if d.get("date"):
            try:
                dt = datetime.date.fromisoformat(str(d["date"])[:10])
                wd = WEEKDAY_JA[dt.weekday()]
            except Exception:
                wd = ""
        if wd:
            tw = _wx_text_w(dr, wd, font_w)
            dr.text((cx + (cell_w - tw) / 2, wd_y), wd,
                    font=font_w, fill=fg, stroke_width=1, stroke_fill=fg)
        if d.get("kind"):
            draw_weather_icon(dr, d["kind"],
                              cx + (cell_w - icon_s) / 2, icon_y,
                              icon_s, fg)
        # 気温: 「17/6」を最高=赤・最低=青で中央寄せ
        parts = []
        if d.get("tmax") is not None:
            parts.append((f"{d['tmax']}", WX_RED))
        if d.get("tmax") is not None and d.get("tmin") is not None:
            parts.append(("/", fg))
        if d.get("tmin") is not None:
            parts.append((f"{d['tmin']}", WX_BLUE))
        tw = sum(_wx_text_w(dr, s, font_t) for s, _c in parts)
        tx = cx + (cell_w - tw) / 2
        for s, c in parts:
            dr.text((tx, temp_y), s, font=font_t, fill=c, stroke_width=1, stroke_fill=c)
            tx += _wx_text_w(dr, s, font_t)
    return True


def apply_weather_patch(data: bytes, panel: str, adj: dict,
                        wx: dict | None) -> bytes:
    """基礎bin の帯の行範囲だけを、予報を描いた帯で差し替える。
    長さは変わらない (行バイト数 x 帯高さ 分を置換するだけ)。
    adj の weather が OFF、または wx が None なら data をそのまま返す。"""
    if not adj.get("weather") or wx is None:
        return data
    pw, _ph = PANELS[panel]
    y0, y1 = weather_strip_rows(panel, adj)
    strip = render_weather_strip(panel, adj, wx)
    packed = dither_pack(strip, panel, method="none", strength=0)
    rowbytes = pw // 2
    assert len(packed) == (y1 - y0) * rowbytes, len(packed)
    return data[: y0 * rowbytes] + packed + data[y1 * rowbytes:]


# ---------------- 天気ファイル (v1.18: ESP32側合成) ----------------
# ファームウェア v2.11 以上の端末は、写真とは別に届く「天気ファイル」を
# 専用名 /weather.bin で保管し、描画直前に写真の帯の行へ上書き合成する。
# v1.22: サーバー側差し替え (apply_weather_patch / apply_band_patch で
# 帯を合成した写真を送る方式) は廃止した。変換時点の古い予報が表示
# され続ける問題があったためで、帯は常に端末側で合成する方式に
# 一本化した。apply_*_patch と weather_file_composite は、調整WebUIの
# プレビュー (端末で合成した後の見た目を示すシミュレーション) と
# 検証のために残す (配信には使わない)。
# 天気ファイルの形式 (全てリトルエンディアン):
#   0..3   マジック "EWX1"
#   4      形式版数 (=1)
#   5      パネル種別 (0=gdep073e01, 1=gdeb0709e01)
#   6      帯位置 (0=下端, 1=上端。回転帯では viewer 座標の上下)
#   7      回転フラグ (v1.31): 0=従来 (パネル座標の全幅行)、
#          1=回転帯 (帯は viewer 座標で組まれ、サーバー回転 -90 度)、
#          2=回転帯 (同 +90 度)。回転帯の行バイト数は viewer 幅
#          (= パネル高さpx) の半分。FW v2.22+ が回転合成に対応し、
#          旧ファームは行バイト数不一致で帯を無効化する (写真のみ
#          正常表示になる)
#   8..9   帯の高さ (行数) u16
#   10..11 1行のバイト数 u16
#   12..15 予報の生成時刻 (UNIX時間) u32
#   16..   帯の行バイト列 (1行バイト数 x 行数)。量子化は
#          apply_weather_patch と同じ (帯画像を method=none でパック)
WEATHER_FILE_MAGIC = b"EWX1"
WEATHER_FILE_VERSION = 1
WEATHER_FILE_HEADER = 16
WEATHER_PANEL_CODE = {"gdep073e01": 0, "gdeb0709e01": 1}
WEATHER_CODE_PANEL = {v: k for k, v in WEATHER_PANEL_CODE.items()}
WEATHER_FRESH_SEC = 6 * 3600  # 予報の有効期限の既定 (6時間)。v1.30 からは
# adj の weather_valid_hours が正で、マニフェスト経由で端末 (FW v2.21+)
# へも伝わる。サーバー側の生成時刻の前進間隔は weather_refresh_sec
# (有効期限 - 1時間) を使う
BAND_EXPIRE_GEN = 1  # 帯消去用の生成時刻 (UNIX時間で 1970-01-01)。
# ファームウェアは生成時刻 + WEATHER_FRESH_SEC を過ぎた帯ファイルを
# 古いものとして合成しない (wxPrepare / wxAgeSec)。受信時には生成
# 時刻を検証しないため、過去の生成時刻の帯ファイルを送れば、端末は
# 次の描画から帯を出さなくなる。全面モード (band_overlay) で帯を
# 消すときに、無地で写真の端を覆う代わりに使う (v1.24)
WEATHER_DEVICE_MIN_FW = "2.11"  # デバイス側合成に対応する最小FW版数
DEVICE_WEATHER_NAME = "device_weather.json"
WEATHER_LOC_CACHE_NAME = "weather_loc_cache.json"
WEATHER_SENT_NAME = "weather_sent.json"
HEARTBEATS_NAME = "heartbeats.json"
FEED_DEVICES_NAME = "feed_devices.json"


def _ver_tuple(v) -> tuple:
    """'2.11' のような版数文字列を比較用タプルにする。"""
    try:
        return tuple(int(x) for x in str(v).strip().split(".") if x != "")
    except Exception:
        return ()


def fw_device_side(fw) -> bool:
    """FW版数がデバイス側合成 (v2.11+) に対応するか。"""
    t = _ver_tuple(fw)
    return bool(t) and t >= _ver_tuple(WEATHER_DEVICE_MIN_FW)


def _strip_file_pack(panel: str, adj: dict, strip: Image.Image,
                     generated: int | None = None,
                     rot: int = 0) -> bytes:
    """帯画像 → 帯ファイル (EWX1 ヘッダ + 帯の行バイト列)。帯の描画・
    量子化は apply_weather_patch と同じ経路を使うため、デバイス側合成
    の結果はサーバー側差し替えとバイト一致する。rot が 1/2 のときは
    回転帯 (v1.31): strip は viewer 座標で組まれており、位置は viewer
    の上下、行バイト数は viewer 幅の半分になる。"""
    pw, _ph = PANELS[panel]
    packed = dither_pack(strip, panel, method="none", strength=0)
    gen = int(generated if generated is not None else time.time())
    hdr = bytearray()
    hdr += WEATHER_FILE_MAGIC
    hdr.append(WEATHER_FILE_VERSION)
    hdr.append(WEATHER_PANEL_CODE[panel])
    if rot:
        rowbytes = strip.width // 2
        height = strip.height
        assert len(packed) == height * rowbytes, len(packed)
        hdr.append(1 if adj.get("weather_pos") == "top" else 0)
        hdr.append(rot)
    else:
        y0, y1 = weather_strip_rows(panel, adj)
        rowbytes = pw // 2
        height = y1 - y0
        assert len(packed) == height * rowbytes, len(packed)
        hdr.append(1 if y0 == 0 else 0)
        hdr.append(0)
    hdr += height.to_bytes(2, "little")
    hdr += rowbytes.to_bytes(2, "little")
    hdr += (gen & 0xFFFFFFFF).to_bytes(4, "little")
    return bytes(hdr) + packed


def weather_file_build(panel: str, adj: dict, wx: dict | None,
                       generated: int | None = None,
                       orientation: str | None = None,
                       portrait_rotate: int = -90) -> bytes | None:
    """天気ファイル (ヘッダ + 帯の行バイト列) を作る。wx が None なら
    None を返す。generated は予報の生成時刻 (UNIX時間)。省略時は
    現在時刻。複数バリエーション選択時は生成時刻からローテー
    ションで選ぶ (v1.30.1)。orientation がパネル本来の向きと異なる
    場合は回転帯 (viewer 座標) で作る (v1.31)。"""
    if wx is None or panel not in WEATHER_PANEL_CODE:
        return None
    gen = int(generated if generated is not None else time.time())
    adj = _weather_adj_at(adj, gen)
    rot = band_rotation(panel, orientation, portrait_rotate)
    width = band_viewer_width(panel) if rot else None
    strip = render_weather_strip(panel, adj, wx, width=width)
    return _strip_file_pack(panel, adj, strip, gen, rot=rot)


def weather_file_parse(data: bytes) -> dict | None:
    """天気ファイルを検証して {panel, pos, height, rowbytes, generated,
    rot, body} を返す。ヘッダ不正・サイズ不一致なら None。rot は回転
    フラグ (v1.31): 0=従来形式、1/2=回転帯 (viewer 座標)。"""
    if not data or len(data) < WEATHER_FILE_HEADER:
        return None
    if data[:4] != WEATHER_FILE_MAGIC or data[4] != WEATHER_FILE_VERSION:
        return None
    panel = WEATHER_CODE_PANEL.get(data[5])
    if panel is None:
        return None
    height = int.from_bytes(data[8:10], "little")
    rowbytes = int.from_bytes(data[10:12], "little")
    rot = data[7]
    pw, ph = PANELS[panel]
    if rot == 0:
        if rowbytes != pw // 2 or height <= 0 or height > ph:
            return None
    elif rot in (1, 2):
        # 回転帯: 行バイト数は viewer 幅 (= パネル高さpx) の半分、
        # 高さ (帯の厚み) はパネル幅以下
        if rowbytes != ph // 2 or height <= 0 or height > pw:
            return None
    else:
        return None
    if len(data) != WEATHER_FILE_HEADER + height * rowbytes:
        return None
    return {"panel": panel, "pos": "top" if data[6] == 1 else "bottom",
            "height": height, "rowbytes": rowbytes, "rot": rot,
            "generated": int.from_bytes(data[12:16], "little"),
            "body": data[WEATHER_FILE_HEADER:]}


def weather_file_composite(data: bytes, wfile: bytes) -> bytes:
    """ファームウェア v2.11 の上書き合成をホスト側で再現する。
    天気ファイルの帯の行を写真binの同じ行範囲へ上書きする。パネルが
    写真と一致しない天気ファイルは合成しない (data をそのまま返す)。
    回転帯 (v1.31) は FW v2.22 の写像と同じく、viewer 座標の帯を
    回転しながらパネル座標の側面列へ書き込む。"""
    info = weather_file_parse(wfile)
    if info is None:
        return data
    pw, ph = PANELS[info["panel"]]
    if len(data) != pw * ph // 2:
        return data
    rowbytes = info["rowbytes"]
    if not info.get("rot"):
        y0 = 0 if info["pos"] == "top" else ph - info["height"]
        start = y0 * rowbytes
        return data[:start] + info["body"] + data[start + len(info["body"]):]
    body = info["body"]
    height = info["height"]
    vw, vh = ph, pw  # viewer 幅・高さ (回転帯はパネルと縦横が入れ替わる)
    off = 0 if info["pos"] == "top" else vh - height
    out = bytearray(data)
    half = pw // 2
    for vyl in range(height):
        vy = off + vyl
        srow = vyl * rowbytes
        for vx in range(vw):
            b = body[srow + (vx >> 1)]
            code = (b >> 4) if vx % 2 == 0 else (b & 0x0F)
            if info["rot"] == 1:   # サーバー回転 -90 度
                px, py = vh - 1 - vy, vx
            else:                  # サーバー回転 +90 度
                px, py = vy, vw - 1 - vx
            idx = py * half + (px >> 1)
            if px % 2 == 0:
                out[idx] = (out[idx] & 0x0F) | (code << 4)
            else:
                out[idx] = (out[idx] & 0xF0) | code
    return bytes(out)


# ---------------- メッセージボード (v1.21) ----------------
# 天気の帯の代わりに任意の文字を表示する。messages.json に「文字・表示
# 期間 (開始/終了)・対象端末・天気マージ可否」を複数登録でき、調整値
# msg_board が ON の間、期間中のメッセージが天気より優先される (期間が
# 終われば天気に戻る)。帯の位置・背景・高さは天気帯の設定を共有する。
# 配信経路も天気と同じ: 帯ファイル (EWX1、中身が帯だけ異なる) を
# FW v2.11+ かつ帯表示 ON の端末にだけ送り、端末側で合成する
# (v1.22 でサーバー側差し替えは廃止。pull は /feed/weather/ 経路)。
# 端末側の鮮度は「生成時刻 + WEATHER_FRESH_SEC (6時間)」のため、内容が
# 同じでも生成時刻が古くなると帯が消える。生成時刻は strip_generated
# で WEATHER_REFRESH_SEC (5時間) 刻みに進め、帯ファイルだけを再送・
# 再公開して鮮度を切らさない。
MESSAGES_NAME = "messages.json"
MESSAGE_TEXT_MAX = 100
WEATHER_REFRESH_SEC = 5 * 3600


def weather_valid_hours(adj: dict | None) -> int:
    """予報の有効期限 (時間)。adj の weather_valid_hours (既定6、
    範囲1〜72)。マニフェスト経由で端末へ伝え、端末側の鮮度判定も
    この値に従う (v1.30 / FW v2.21。マニフェストに無い・旧ファーム
    では従来の6時間)。"""
    try:
        v = int((adj or {}).get("weather_valid_hours", 6) or 6)
    except (TypeError, ValueError):
        v = 6
    return min(72, max(1, v))


def weather_refresh_sec(adj: dict | None) -> int:
    """生成時刻の前進間隔 (秒)。有効期限 - 1時間 (下限30分)。"""
    return max(1800, (weather_valid_hours(adj) - 1) * 3600)


def strip_generated(base: int, now: int | None = None,
                    refresh_sec: int | None = None) -> int:
    """帯ファイルの生成時刻を決める。base (予報の取得時刻やメッセージ
    の開始時刻) を基本にし、base が refresh_sec (既定は
    WEATHER_REFRESH_SEC) より古い場合は base から refresh_sec 刻み
    で進めた時刻を返す。内容が同じでも生成時刻だけが決定的に更新
    されるため、再送・再公開の判定 (前回と同じ生成時刻なら送らない)
    が安定する。v1.30: refresh_sec を渡すと有効期限に連動する。"""
    now = int(time.time()) if now is None else int(now)
    step = int(refresh_sec) if refresh_sec else WEATHER_REFRESH_SEC
    gen = int(base or 0) or now
    if now - gen > step:
        gen += ((now - gen) // step) * step
    return gen


def sanitize_messages(values) -> list:
    """messages.json の内容を検証して正規化する。項目は
    {id, text, start, end, devices, enabled, merge_weather}。
    start/end は UNIX時間 (秒)。devices は端末キーのリストで、
    空リストは全端末を意味する。不正な項目は落とす。"""
    out = []
    if not isinstance(values, list):
        return out
    for m in values:
        if not isinstance(m, dict):
            continue
        text = str(m.get("text") or "").strip()
        if not text:
            continue
        try:
            start = int(float(m.get("start")))
            end = int(float(m.get("end")))
        except (TypeError, ValueError):
            continue
        if end <= start:
            continue
        devs = m.get("devices")
        if isinstance(devs, str):
            devs = [devs]
        if not isinstance(devs, list):
            devs = []
        devs = [str(d).strip() for d in devs if str(d).strip()]
        out.append({
            "id": str(m.get("id") or ""),
            "text": text[:MESSAGE_TEXT_MAX],
            "start": start, "end": end,
            "devices": devs,
            "enabled": bool(m.get("enabled", True)),
            "merge_weather": bool(m.get("merge_weather", False)),
        })
    return out


def load_messages(path) -> list:
    """データ置き場の messages.json を読む (毎サイクル読み直す)。"""
    try:
        return sanitize_messages(load_json_file(path, []))
    except Exception:
        return []


def active_message(messages, keys=None, now=None) -> dict | None:
    """現在有効なメッセージを返す。期間内 (start <= now < end) かつ
    enabled なもののうち、対象端末に合うものを選び、複数あれば開始
    日時が最も新しいものを優先する。keys は端末キー (送信先エントリ /
    ハートビート名 / デバイスID) の候補で、メッセージの devices が
    空 (全端末) なら常に合う。keys=None は「全端末対象のメッセージ
    だけ」を対象にする (調整WebUIのメインプレビュー用)。"""
    now = int(time.time()) if now is None else int(now)
    keyset = None if keys is None else {str(k) for k in keys if k}
    best = None
    for m in messages or []:
        if not m.get("enabled", True):
            continue
        if not (m["start"] <= now < m["end"]):
            continue
        devs = m.get("devices") or []
        if devs:
            if keyset is None or not (keyset & set(devs)):
                continue
        if best is None or m["start"] > best["start"]:
            best = m
    return best


def _wrap_lines(dr, text: str, font, max_w: int, max_lines: int = 2):
    """text を max_w に収まるよう最大 max_lines 行に貪欲に詰める。
    全文が収まれば行のリスト、収まらなければ None。"""
    lines = []
    rest = text
    while rest and len(lines) < max_lines:
        lo, hi = 0, len(rest)
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if dr.textlength(rest[:mid], font=font) <= max_w:
                lo = mid
            else:
                hi = mid - 1
        if lo == 0:
            return None
        lines.append(rest[:lo])
        rest = rest[lo:]
    return None if rest else lines


def _draw_message(dr, text: str, fg, x0: int, y0: int, w: int, h: int):
    """メッセージ文字を (x0, y0, w, h) の箱に最大2行・中央寄せで描く。
    入り切らない場合はフォントを自動縮小し、最小サイズでも収まら
    なければ末尾を「…」で切り詰める。色は帯の文字色 (黒/白) のみ。"""
    text = " ".join(str(text or "").split())
    if not text or w <= 0 or h <= 0:
        return
    size = max(8, int(h * 0.52))
    lines = None
    while True:
        font = _load_font_cjk(size)
        lines = _wrap_lines(dr, text, font, w - 16)
        if lines or size <= 8:
            break
        size = max(8, int(size * 0.9))
    if lines is None:
        # 最小サイズでも収まらない: 1行目を可能なだけ入れ、残りを
        # 2行目に「…」付きで切り詰める
        font = _load_font_cjk(8)
        first = _wrap_lines(dr, text, font, w - 16, max_lines=1)
        if not first:
            return
        rest = text[len(first[0]):]
        while rest and dr.textlength(rest + "…", font=font) > w - 16:
            rest = rest[:-1]
        lines = [first[0], (rest + "…") if rest else "…"]
    bb = dr.textbbox((0, 0), "Hg", font=font)
    lh = max(1, int((bb[3] - bb[1]) * 1.18))
    total_h = lh * len(lines)
    ty = y0 + (h - total_h) // 2 - bb[1]
    for i, line in enumerate(lines):
        lw = dr.textlength(line, font=font)
        dr.text((x0 + (w - lw) / 2, ty + i * lh), line, font=font, fill=fg, stroke_width=1, stroke_fill=fg)


def render_message_strip(panel: str, adj: dict, text: str,
                         height: int | None = None,
                         width: int | None = None) -> Image.Image:
    """メッセージだけの帯画像 (パネル幅 x 帯高さ)。位置・背景は天気帯の
    設定 (weather_pos / weather_bg) を共有する。height を指定すると
    帯高さの代わりにその高さで描く (マージ表示用)。width を指定すると
    その幅で描く (回転帯を viewer 座標で組むとき、v1.31)。"""
    pw = int(width) if width else PANELS[panel][0]
    sh = height or weather_strip_height(panel, adj)
    bg, fg = weather_colors(adj)
    img = Image.new("RGB", (pw, sh), bg)
    dr = ImageDraw.Draw(img)
    _draw_message(dr, text, fg, 0, 0, pw, sh)
    return img


def render_band_strip(panel: str, adj: dict, wx: dict | None = None,
                      msg: dict | None = None,
                      width: int | None = None) -> Image.Image:
    """帯画像の決定版。msg (有効なメッセージ) があれば天気より優先
    する。msg の merge_weather が ON で wx もあれば両方を描く:
    高い帯 (160px) はメッセージ行と天気行の2段、低い帯 (48px) は
    メッセージを左・天気を右の横並び (どちらも自動縮小の枠内)。
    msg も wx も無ければ土台 (無地)。width を指定するとその幅で描く
    (回転帯を viewer 座標で組むとき、v1.31)。"""
    pw = int(width) if width else PANELS[panel][0]
    sh = weather_strip_height(panel, adj)
    bg, fg = weather_colors(adj)
    if msg is None:
        return render_weather_strip(panel, adj, wx, width=pw)
    text = str(msg.get("text") or "")
    days = (wx or {}).get("days") or []
    if not (msg.get("merge_weather") and days):
        return render_message_strip(panel, adj, text, width=pw)
    img = Image.new("RGB", (pw, sh), bg)
    dr = ImageDraw.Draw(img)
    if sh >= 100:
        # 2段: 上段にメッセージ、下段に天気
        msg_h = int(sh * 0.54)
        _draw_message(dr, text, fg, 0, 0, pw, msg_h)
        _draw_weather_styled(dr, pw, sh - msg_h, wx, adj, 0, msg_h, fg)
    else:
        # 横並び: 左にメッセージ、右に天気 (幅は文字量で按分し、
        # どちらも箱の中で自動縮小する)
        font = _load_font_cjk(max(8, int(sh * 0.52)))
        need = dr.textlength(" ".join(text.split()), font=font) + 24
        msg_w = int(min(max(need, pw * 0.25), pw * 0.55))
        _draw_message(dr, text, fg, 0, 0, msg_w, sh)
        _draw_weather_styled(dr, pw - msg_w, sh, wx, adj, msg_w, 0, fg)
    return img


def apply_band_patch(data: bytes, panel: str, adj: dict,
                     wx: dict | None = None,
                     msg: dict | None = None) -> bytes:
    """基礎bin の帯の行範囲だけを、帯画像 (メッセージ優先) で差し
    替える。msg があれば天気の ON/OFF によらず差し替え、無ければ
    従来の天気パッチと同じ扱い (apply_weather_patch に委ねる)。"""
    if msg is None:
        return apply_weather_patch(data, panel, adj, wx)
    pw, _ph = PANELS[panel]
    y0, y1 = weather_strip_rows(panel, adj)
    strip = render_band_strip(panel, adj, wx=wx, msg=msg)
    packed = dither_pack(strip, panel, method="none", strength=0)
    rowbytes = pw // 2
    assert len(packed) == (y1 - y0) * rowbytes, len(packed)
    return data[: y0 * rowbytes] + packed + data[y1 * rowbytes:]


def _weather_adj_at(adj: dict, generated) -> dict:
    """配信する帯用に、生成時刻から選んだバリエーションを
    weather_style へ固定した adj のコピーを返す (v1.30.1 の
    ローテーション)。単一選択では選出結果は従来の指定と同一に
    なるため、従来動作と変わらない。"""
    out = dict(adj or {})
    out["weather_style"] = weather_style_at(out, generated)
    return out


def band_file_build(panel: str, adj: dict, wx: dict | None = None,
                    msg: dict | None = None,
                    generated: int | None = None,
                    blank: bool = False,
                    orientation: str | None = None,
                    portrait_rotate: int = -90) -> bytes | None:
    """帯ファイル (EWX1) を作る。形式は天気ファイルと同一で、中身の
    帯だけが render_band_strip の結果になる (msg があれば天気より
    優先、merge_weather が ON なら両方)。blank=True は無地の帯
    (メッセージ期間の終了後に端末側の帯を消すため)。内容が何も
    無ければ None。複数バリエーション選択時は生成時刻から
    ローテーションで選ぶ (v1.30.1)。orientation がパネル本来の
    向きと異なる場合は回転帯 (viewer 座標) で作る (v1.31)。"""
    if panel not in WEATHER_PANEL_CODE:
        return None
    gen = int(generated if generated is not None else time.time())
    adj = _weather_adj_at(adj, gen)
    rot = band_rotation(panel, orientation, portrait_rotate)
    width = band_viewer_width(panel) if rot else None
    if msg is not None or wx is not None:
        strip = render_band_strip(panel, adj, wx=wx, msg=msg, width=width)
    elif blank:
        strip = render_weather_strip(panel, adj, None, width=width)
    else:
        return None
    return _strip_file_pack(panel, adj, strip, gen, rot=rot)


def band_expire_file_build(panel: str, adj: dict,
                           orientation: str | None = None,
                           portrait_rotate: int = -90) -> bytes | None:
    """帯を消すための帯ファイル (v1.24)。中身は無地だが生成時刻が
    BAND_EXPIRE_GEN (過去) のため、端末は鮮度切れとして合成しない。
    全面モード (band_overlay) で帯を消すときに使う (無地の帯ファイル
    で写真の端を覆わないため)。端末の時計が無効な間は受信からの
    経過で鮮度が判定されるため、その間だけ無地が表示されることが
    ある (時計が有効になれば、または再起動後に消える)。"""
    return band_file_build(panel, adj, blank=True,
                           generated=BAND_EXPIRE_GEN,
                           orientation=orientation,
                           portrait_rotate=portrait_rotate)


def current_weather_at(lat: float, lon: float,
                       cache_path, max_age=None) -> tuple[dict | None, int]:
    """地域 (緯度経度) ごとの天気取得。キャッシュは地域ごとに分ける
    (weather_loc_cache.json: {key: {fetched, data}})。戻り値は
    (天気データ, 取得時刻)。取得失敗時は前回キャッシュ、それも
    無ければ (None, 0)。max_age (秒) を渡すと、キャッシュの鮮度判定に
    WEATHER_CACHE_TTL の代わりに使う (v1.34: 帯の Pull 経路では古い
    キャッシュのまま帯を作らないよう、短い上限で再取得を試みる)。
    再取得に失敗したときは従来通り前回キャッシュへフォールバック
    する。"""
    key = f"{lat:.2f},{lon:.2f}"
    cache = load_json_file(cache_path, {})
    if not isinstance(cache, dict):
        cache = {}
    entry = cache.get(key) or {}
    now = time.time()
    ttl = WEATHER_CACHE_TTL if max_age is None else max_age
    if entry.get("data") and now - float(entry.get("fetched", 0)) < ttl:
        return entry["data"], int(float(entry.get("fetched", 0)))
    # v1.28: 取得失敗 (HTTPエラー・データ無し) は例外になるため、ここで
    # 捕捉して前回キャッシュへ落とす (従来は例外が呼び出し側まで伝播し、
    # キャッシュがあっても帯ファイルが返らなかった)。
    try:
        wx = fetch_weather_openmeteo(lat, lon)
    except Exception as e:
        print(f"  weather fetch FAILED ({key}): {e}", file=sys.stderr)
        wx = None
    if wx is not None:
        cache[key] = {"fetched": now, "data": wx}
        try:
            atomic_write_text(cache_path,
                              json.dumps(cache, ensure_ascii=False))
        except Exception:
            pass
        return wx, int(now)
    if entry.get("data"):
        return entry["data"], int(float(entry.get("fetched", 0)))
    return None, 0


def forward_geocode(address: str, cache_path=None):
    """住所文字列 → (緯度, 経度)。Nominatim の前方検索を使い、結果は
    geocode_cache.json に "addr:<住所>" キーでキャッシュする
    (逆引きと共有し、実リクエストは1秒以上間隔を空ける)。"""
    addr = (address or "").strip()
    if not addr:
        return None
    key = "addr:" + addr
    cache = {}
    if cache_path is not None:
        cache = load_json_file(cache_path, {})
        if not isinstance(cache, dict):
            cache = {}
        hit = cache.get(key)
        if isinstance(hit, list) and len(hit) == 2:
            return float(hit[0]), float(hit[1])
    try:
        with _GEO_LOCK:
            wait = 1.1 - (time.time() - _GEO_LAST_TS[0])
            if wait > 0:
                time.sleep(wait)
            r = requests.get(
                "https://nominatim.openstreetmap.org/search",
                params={"q": addr, "format": "json", "limit": 1},
                headers={"User-Agent": "epd-bridge/1.0 (personal use)"},
                timeout=10)
            _GEO_LAST_TS[0] = time.time()
        r.raise_for_status()
        rows = r.json()
        if not rows:
            return None
        lat, lon = float(rows[0]["lat"]), float(rows[0]["lon"])
    except Exception:
        return None
    if cache_path is not None:
        cache[key] = [lat, lon]
        try:
            atomic_write_text(cache_path,
                              json.dumps(cache, ensure_ascii=False))
        except Exception:
            pass
    return lat, lon


def parse_gsi_candidates(payload) -> list:
    """国土地理院 住所検索 API の応答 (GeoJSON) → 候補リスト
    [{label, lat, lon, source}]。座標は [経度, 緯度] の順で入っている。"""
    out = []
    feats = payload.get("features") if isinstance(payload, dict) else None
    for f in feats or []:
        try:
            coords = (f.get("geometry") or {}).get("coordinates") or []
            title = str((f.get("properties") or {}).get("title")
                        or "").strip()
            lon, lat = float(coords[0]), float(coords[1])
        except Exception:
            continue
        if title:
            out.append({"label": title, "lat": lat, "lon": lon,
                        "source": "gsi"})
    return out


def parse_nominatim_candidates(payload) -> list:
    """Nominatim 前方検索の応答 → 候補リスト [{label, lat, lon, source}]。"""
    out = []
    for row in payload or []:
        try:
            label = str(row.get("display_name") or "").strip()
            lat, lon = float(row["lat"]), float(row["lon"])
        except Exception:
            continue
        if label:
            out.append({"label": label, "lat": lat, "lon": lon,
                        "source": "nominatim"})
    return out


def geocode_candidates(address: str, limit: int = 5) -> list:
    """住所 → 候補 (地名・緯度経度) のリスト (v1.49)。日本の住所は
    国土地理院の住所検索 API (キーレス) を優先し、候補が無ければ
    Nominatim にフォールバックする。失敗時は空リスト (例外にしない)。"""
    addr = (address or "").strip()
    if not addr:
        return []
    headers = {"User-Agent": "epd-bridge/1.0 (personal use)"}
    try:
        r = requests.get(
            "https://msearch.gsi.go.jp/address-search/AddressSearch",
            params={"q": addr}, headers=headers, timeout=10)
        r.raise_for_status()
        cands = parse_gsi_candidates(r.json())
        if cands:
            return cands[:limit]
    except Exception:
        pass
    try:
        with _GEO_LOCK:
            wait = 1.1 - (time.time() - _GEO_LAST_TS[0])
            if wait > 0:
                time.sleep(wait)
            r = requests.get(
                "https://nominatim.openstreetmap.org/search",
                params={"q": addr, "format": "json", "limit": limit},
                headers=headers, timeout=10)
            _GEO_LAST_TS[0] = time.time()
        r.raise_for_status()
        return parse_nominatim_candidates(r.json())[:limit]
    except Exception:
        return []


def weather_test_summary(wx: dict) -> str:
    """fetch_weather_openmeteo の結果 → 取得確認用の短いサマリ。
    例: 「今日: 晴れ 最高25℃ / 最低17℃ 降水確率10% / 明日: 曇り …」"""
    parts = []
    for d in (wx or {}).get("days") or []:
        s = f"{d.get('label') or ''}: {d.get('text') or '—'}"
        if d.get("tmax") is not None and d.get("tmin") is not None:
            s += f" 最高{d['tmax']}℃ / 最低{d['tmin']}℃"
        if d.get("pop") is not None:
            s += f" 降水確率{d['pop']}%"
        parts.append(s)
        if len(parts) >= 2:
            break
    return " / ".join(parts)


def sanitize_device_weather(values) -> dict:
    """デバイス別 天気の地域設定を検証する。
    {デバイスキー: {"address": 住所文字列, "lat": 緯度|None,
    "lon": 経度|None}} の形だけを残す。"""
    out = {}
    if not isinstance(values, dict):
        return out
    for key, ent in values.items():
        key = str(key).strip()
        if not key or not isinstance(ent, dict):
            continue
        addr = str(ent.get("address") or "").strip()[:200]
        lat = lon = None
        try:
            if ent.get("lat") is not None:
                lat = float(ent["lat"])
            if ent.get("lon") is not None:
                lon = float(ent["lon"])
        except Exception:
            lat = lon = None
        if lat is not None and not (-90.0 <= lat <= 90.0):
            lat = None
        if lon is not None and not (-180.0 <= lon <= 180.0):
            lon = None
        if lat is None or lon is None:
            lat = lon = None
        if addr or lat is not None:
            out[key] = {"address": addr, "lat": lat, "lon": lon}
    return out


def load_device_weather(path) -> dict:
    """データ置き場の device_weather.json を読む (毎サイクル読み直す)。"""
    try:
        return sanitize_device_weather(load_json_file(path, {}))
    except Exception:
        return {}


def device_weather_entry(dev_weather: dict, keys) -> dict | None:
    """候補キー (送信先エントリ / ハートビート名 / デバイスID) の順に
    デバイス別地域設定を探す。"""
    for k in keys:
        if k and k in dev_weather:
            return dev_weather[k]
    return None


# ---------------- 端末ごとの帯表示 ON/OFF (v1.22) ----------------
# 帯は常に ESP32 側で合成する方式に一本化した (サーバー側合成は廃止)。
# 帯を表示するかどうかは端末ごとに選べる。保存先はデータ置き場の
# band_devices.json で、OFF の端末だけを {キー: {"band": false}} の
# 形で記録する (未記録 = ON = 従来動作)。キーはデバイス別地域設定と
# 同じ候補 (送信先エントリ / ハートビート名 / デバイスID)。
BAND_DEVICES_NAME = "band_devices.json"


def sanitize_band_devices(values) -> dict:
    """band_devices.json の内容を検証して正規化する。OFF の端末
    ({キー: {"band": false}}、または {キー: false}) だけを残す。
    ON の指定は既定と同じなので記録しない。"""
    out = {}
    if not isinstance(values, dict):
        return out
    for key, ent in values.items():
        key = str(key).strip()
        if not key:
            continue
        if isinstance(ent, dict):
            off = ent.get("band") is False
        else:
            off = ent is False
        if off:
            out[key] = {"band": False}
    return out


def load_band_devices(path) -> dict:
    """データ置き場の band_devices.json を読む (毎サイクル読み直す)。"""
    try:
        return sanitize_band_devices(load_json_file(path, {}))
    except Exception:
        return {}


def band_enabled(band_devices: dict, keys) -> bool:
    """端末キー候補のいずれかが OFF に記録されていれば帯を表示
    しない (False)。未記録は ON (True)。"""
    for k in keys:
        if k and k in (band_devices or {}):
            return False
    return True


# ---------------- デバイス別 表示設定 (v1.32) ----------------
# 端末ごとに表示まわりの設定を上書きする仕組み。保存先はデータ置き場の
# device_settings.json で、{キー: {項目: 値, "_rev": int,
# "_src": "server"|"device"}} の形。キーは他のデバイス別設定と同じ候補
# (送信先エントリ / ハートビート名 / デバイスID / 登録の拠点名) で、
# device_alias_keys の別名集合と照合する。キーが無い項目は全体設定に
# 従う。_rev / _src は⑧の競合判定用メタキー (サーバーUI保存と端末側
# 変更のどちらが新しいかを _rev の大小で決める)。
DEVICE_SETTINGS_NAME = "device_settings.json"
DEVICE_SETTINGS_LOCK = threading.Lock()  # ハートビート取り込みとUI保存の排他用

DEVICE_SETTINGS_CHOICES = {
    "orientation": ("landscape", "portrait"),
    "aspect": ("all", "portrait", "landscape"),
    "fit": ("blur", "fit", "crop"),
    "weather_pos": ("top", "bottom"),
    "weather_bg": ("white", "black"),
    "weather_style": ("arrow", "ampm", "hourly", "weekly"),
    # v1.85: 帯レイアウト (large_top = 降水確率なし・日付と気温を
    # 同じ大きさに拡大して上下中央配置。勝浦向け)
    "band_layout": ("standard", "large_top"),
}
DEVICE_SETTINGS_INT_RANGES = {
    "band_height": (50, 200),
    "date_size": (10, 120),
    "date_outline": (0, 12),
    "brightness": (-100, 100),
}
# パラメータ系 (convert_to_bin の引数・候補フィルタに効く) と
# adj 系 (端末の変換用 adj に上書きする) の振り分け
DEVICE_SETTINGS_PARAM_KEYS = ("orientation", "rotate", "aspect", "fit")
DEVICE_SETTINGS_ADJ_KEYS = ("weather_pos", "weather_bg", "weather_style",
                            "band_height", "band_layout", "date_stamp",
                            "date_size", "date_outline", "brightness")


def sanitize_device_settings(values) -> dict:
    """device_settings.json の内容を検証して正規化する。許可項目と
    範囲だけを残し、不正な項目は落とす。album は http/https で始まる
    文字列のみ受理する (⑧の端末側指定の検証)。"""
    out = {}
    if not isinstance(values, dict):
        return out
    for key, ent in values.items():
        key = str(key).strip()
        if not key or not isinstance(ent, dict):
            continue
        clean = {}
        for k, choices in DEVICE_SETTINGS_CHOICES.items():
            if ent.get(k) in choices:
                clean[k] = ent[k]
        rot = ent.get("rotate")
        if isinstance(rot, int) and not isinstance(rot, bool) \
                and rot in (-90, 90):
            clean["rotate"] = rot
        for k, (lo, hi) in DEVICE_SETTINGS_INT_RANGES.items():
            v = ent.get(k)
            if isinstance(v, int) and not isinstance(v, bool) \
                    and lo <= v <= hi:
                clean[k] = v
        if isinstance(ent.get("date_stamp"), bool):
            clean["date_stamp"] = ent["date_stamp"]
        # v1.36 (F10): 宅外公開トグル (端末別設定からも変更できる)
        if isinstance(ent.get("wan_public"), bool):
            clean["wan_public"] = ent["wan_public"]
        album = ent.get("album")
        if isinstance(album, str):
            album = album.strip()
            if album.startswith(("http://", "https://")) \
                    and len(album) <= 500:
                clean["album"] = album
        rev = ent.get("_rev")
        if isinstance(rev, int) and not isinstance(rev, bool) and rev >= 0:
            clean["_rev"] = rev
        if ent.get("_src") in ("server", "device"):
            clean["_src"] = ent["_src"]
        if clean:
            out[key] = clean
    return out


def load_device_settings(path) -> dict:
    """データ置き場の device_settings.json を読む (毎サイクル読み直す)。"""
    try:
        return sanitize_device_settings(load_json_file(path, {}))
    except Exception:
        return {}


def save_device_settings(path, data: dict):
    # v1.35 (S5): 原子書き込み + 直前の正常な内容を .bak に残す
    atomic_write_text(path, json.dumps(data, ensure_ascii=False, indent=1),
                      backup=True)


def device_settings_match(store, keys):
    """候補キーの順に device_settings を探し、(マッチしたキー,
    エントリ) を返す。無ければ (None, None)。"""
    for k in keys:
        if k and k in (store or {}):
            return k, store[k]
    return None, None


def device_settings_values(entry) -> dict:
    """エントリからメタキー (_rev / _src) を除いた項目 dict を返す。"""
    if not isinstance(entry, dict):
        return {}
    return {k: v for k, v in entry.items() if not k.startswith("_")}


def device_settings_context(store, key, heartbeats, devices=None,
                            entries=None, *, adj, fit, orientation,
                            rotate, aspect, panels, videos) -> dict:
    """配送文脈キー (Push エントリ / プル device_id) → デバイス別設定を
    適用した実効設定を返す (v1.32、⑦)。
    戻り値: {values, adj_overrides, adj, fit, orientation, rotate,
    aspect, setting_key, has, entry_key}。values は解決済みの上書き
    (メタキーなし)、adj は全体 adj に adj 系上書きを重ねたもの、
    setting_key は実効値から組み立てたキー (上書きが無ければ全体の
    キーと一致する)。has は変換に効く上書き (パラメータ系・adj 系)
    があるかどうか (album だけの上書きでは変換は分けない)。"""
    keys = device_alias_keys(key, heartbeats, devices, entries)
    entry_key, ent = device_settings_match(store, keys)
    values = device_settings_values(ent)
    adj_ov = {k: values[k] for k in DEVICE_SETTINGS_ADJ_KEYS if k in values}
    d_adj = dict(adj)
    for k, v in adj_ov.items():
        if k == "weather_style":
            # 帯の表示スタイルは単一選択を weather_styles (複数選択の
            # 正形式) の1要素として流す
            d_adj["weather_style"] = v
            d_adj["weather_styles"] = [v]
        else:
            d_adj[k] = v
    d_fit = values.get("fit", fit)
    d_ori = values.get("orientation", orientation)
    d_rot = values.get("rotate", rotate)
    d_asp = values.get("aspect", aspect)
    skey = make_setting_key(d_adj, d_fit, d_ori, videos, d_asp, panels,
                            portrait_rotate=d_rot, dv_overrides=adj_ov)
    has = any(k in values for k in
              DEVICE_SETTINGS_PARAM_KEYS + DEVICE_SETTINGS_ADJ_KEYS)
    return {"values": values, "adj_overrides": adj_ov, "adj": d_adj,
            "fit": d_fit, "orientation": d_ori, "rotate": d_rot,
            "aspect": d_asp, "setting_key": skey, "has": has,
            "entry_key": entry_key}


def device_variant_suffix(device_id: str) -> str:
    """プル変種ファイル名の接尾辞に使う短縮ハッシュ (device_id 由来、
    6字)。bridge 本体 (変種の生成) とランナー (一覧の出し分け) で
    同じ値を得るための単一の出所。"""
    return hashlib.md5(str(device_id).encode()).hexdigest()[:6]


def device_id_for_entry(entry, url, reg_records, heartbeats) -> str:
    """Push 送信先エントリに対応する device_id を引く (登録レコード
    優先、次にハートビート)。引けなければ空文字 (v1.40.5)。"""
    for rec in reg_records or []:
        if not isinstance(rec, dict) or not rec.get("device_id"):
            continue
        if device_entry(rec) == entry or \
                str(rec.get("url") or "").rstrip("/") == \
                str(url or "").rstrip("/"):
            return str(rec["device_id"])
    _name, data = heartbeat_for_entry(entry, heartbeats or {})
    if isinstance(data, dict) and data.get("device_id"):
        return str(data["device_id"])
    return ""


def push_name_for(stem: str, panel: str, device_id: str) -> str:
    """Push の送信ファイル名 (v1.40.5)。

    プル変種を受ける端末 (device_id が引ける送信先) へは変種名で
    送る。従来は端末別変換した内容を標準名で送っていたため、プルで
    受けた変種と合わせて同一写真が端末に2枚保存されていた。名前を
    変種に統一すると、後から来た方が同名で上書きされ1枚に収まる。
    """
    suffix = f"_dv{device_variant_suffix(device_id)}" if device_id else ""
    return f"{stem}_{PANEL_SUFFIX[panel]}{suffix}.bin"


# ---------------- ⑧ 端末側変更の取り込み (v1.32) ----------------
def adopt_device_srv(settings_store, albums_store, device_id, srv_rev,
                     srv_values):
    """端末がハートビートで申告した srv (サーバー設定の写し) を
    device_settings ストアへ取り込む純関数 (v1.32、⑧)。
    保存済み _rev より srv_rev が大きいときだけ採用し、対象エントリの
    項目を srv 値 (sanitize 済み) で置き換え、_rev=srv_rev、
    _src="device" とする。album は device_settings の album 項目と
    して持つため albums_store は変更しない (解決時に album が
    デバイス別アルバムより優先される)。device_id はエントリキーを
    そのまま渡すこと (別名キーで既存エントリがある場合は呼び出し側
    がそのキーへ解決してから渡す。apply_heartbeat_srv 参照)。
    入力ストアは変更しない。戻り値は
    (new_settings_store, new_albums_store, adopted)。"""
    settings_store = settings_store \
        if isinstance(settings_store, dict) else {}
    if not isinstance(device_id, str) or not device_id \
            or "/" in device_id or "\\" in device_id:
        return settings_store, albums_store, False
    if isinstance(srv_rev, bool) or not isinstance(srv_rev, int):
        return settings_store, albums_store, False
    cur = settings_store.get(device_id)
    cur_rev = 0
    if isinstance(cur, dict):
        try:
            cur_rev = int(cur.get("_rev") or 0)
        except Exception:
            cur_rev = 0
    if srv_rev <= cur_rev:
        return settings_store, albums_store, False
    clean = sanitize_device_settings(
        {device_id: srv_values if isinstance(srv_values, dict) else {}})
    new_entry = dict(clean.get(device_id) or {})
    new_entry["_rev"] = srv_rev
    new_entry["_src"] = "device"
    new_store = {k: (dict(v) if isinstance(v, dict) else v)
                 for k, v in settings_store.items()}
    new_store[device_id] = new_entry
    return new_store, albums_store, True


def srv_payload(store, key, heartbeats, devices=None, entries=None):
    """端末へ返す srv ペイロード {"rev": int, "values": {...}}。
    key (デバイスID等) から別名解決して device_settings のエントリを
    引き、メタキーを除いた解決済み値を返す。エントリが無ければ
    rev 0・空 values。"""
    keys = device_alias_keys(key, heartbeats, devices, entries)
    _mk, ent = device_settings_match(store, keys)
    if not isinstance(ent, dict):
        return {"rev": 0, "values": {}}
    try:
        rev = int(ent.get("_rev") or 0)
    except Exception:
        rev = 0
    return {"rev": rev, "values": device_settings_values(ent)}


def apply_heartbeat_srv(data_dir, payload, entries=None):
    """ハートビート payload の srv / srv_rev を device_settings.json
    へ取り込み、応答用の srv ペイロードを返す配線ヘルパー (v1.32、⑧)。
    ハートビート受信ハンドラ (調整WebUI) から1回呼ぶ想定。
    エントリキーは device_id を第一候補とし、既存エントリが別名キー
    で存在すればそちらを更新する。payload に device_id が無ければ
    None を返す。"""
    if not isinstance(payload, dict):
        return None
    device_id = str(payload.get("device_id") or "")
    if not device_id or "/" in device_id or "\\" in device_id:
        return None
    data_dir = Path(data_dir)
    with DEVICE_SETTINGS_LOCK:
        hbs = load_heartbeats(data_dir / HEARTBEATS_NAME)
        devices = load_devices(data_dir / DEVICES_NAME)
        store = load_device_settings(data_dir / DEVICE_SETTINGS_NAME)
        keys = device_alias_keys(device_id, hbs, devices, entries)
        # v1.50: ストア内にだけ存在するキー (http の URL キー等) も、
        # 別名解決で同一端末にたどれるものは統合対象に含める
        for sk in list(store):
            if sk not in keys:
                sk_aliases = device_alias_keys(sk, hbs, devices, entries)
                if device_id in sk_aliases or set(sk_aliases) & set(keys):
                    keys.append(sk)
        target = device_id
        for k in keys:
            if k in store:
                target = k
                break
        # v1.50: 別名キーに分かれた既存エントリが複数あれば実統合する。
        # 勝ちは既存の優先規則どおり rev の大きい方、同 rev なら
        # サーバー保存側 (_src="server")、それも同点なら別名の候補順。
        # 負けたエントリは落とし、勝ちを target として保存し直す。
        present = [k for k in keys if k in store]
        if len(present) > 1:
            def _srv_rank(k):
                ent = store.get(k)
                r = 0
                if isinstance(ent, dict):
                    try:
                        r = int(ent.get("_rev") or 0)
                    except Exception:
                        r = 0
                return (r, 1 if isinstance(ent, dict)
                        and ent.get("_src") == "server" else 0)

            winner = present[0]
            for k in present[1:]:
                if _srv_rank(k) > _srv_rank(winner):
                    winner = k
            # 統合先キーは adopt_device_srv の検証 ("/" を含むキーは
            # 不可) に通るものにする: 既存キーのうち "/" を含まない
            # 最初のもの、無ければ device_id。勝ちエントリの値は移す。
            safe = [k for k in present
                    if "/" not in k and "\\" not in k]
            target = safe[0] if safe else device_id
            win_ent = store[winner]
            store = {k: v for k, v in store.items()
                     if k not in present}
            store[target] = win_ent
            save_device_settings(
                data_dir / DEVICE_SETTINGS_NAME, store)
        srv = payload.get("srv")
        if isinstance(srv, dict) and "srv_rev" in payload:
            new_store, _alb, adopted = adopt_device_srv(
                store, {}, target, payload.get("srv_rev"), srv)
            if adopted:
                save_device_settings(
                    data_dir / DEVICE_SETTINGS_NAME, new_store)
                store = new_store
                print(f"  srv: 端末側の変更を取り込みました "
                      f"({target} rev {payload.get('srv_rev')})")
        return srv_payload(store, device_id, hbs, devices, entries)


# ---------------- デバイス登録 (v1.25) ----------------
# 調整WebUIの「デバイス登録」で管理するデバイスの一覧。保存先は
# データ置き場の devices.json で、bridge / WebUI が毎サイクル・毎表示で
# 読み直す (再起動なしで反映)。レコードは
#   {"name": 拠点名, "kind": "push"|"pull", "panel": パネル種別,
#    "url": Push先URL (pushのみ), "device_id": デバイスID (pullは必須、
#    v1.32 から push も任意で持てる = 同一端末のプル側との結線用)}
# Push の登録デバイスは配信対象に含める (ESP32_URL / --esp32 の指定との
# 和集合)。拠点名は画面表示 (配信先などの表示名) にも使う。
DEVICES_NAME = "devices.json"
DEVICE_KINDS = ("push", "pull")


def device_entry(rec) -> str:
    """登録レコード (push) -> esp32エントリ文字列 'URL' または
    'URL|パネル' (パネルが既定の gdep073e01 ならサフィックスなし。
    ESP32_URL の記法と同じ規則)。"""
    url = str((rec or {}).get("url") or "").rstrip("/")
    panel = str((rec or {}).get("panel") or "gdep073e01")
    return url if panel == "gdep073e01" else f"{url}|{panel}"


def validate_devices(values) -> list:
    """devices.json の内容を検証して正規化する。不正な場合は理由つきの
    ValueError を送出する (WebUIの保存で理由を表示するため)。"""
    if values is None:
        return []
    if not isinstance(values, list):
        raise ValueError("デバイス一覧の形式が不正です")
    out, names, push_urls, pull_ids = [], set(), set(), set()
    for ent in values:
        if not isinstance(ent, dict):
            raise ValueError("デバイスの形式が不正です")
        name = str(ent.get("name") or "").strip()
        if not name:
            raise ValueError("拠点名が入力されていません")
        if name in names:
            raise ValueError(f"拠点名が重複しています: {name}")
        kind = str(ent.get("kind") or "").strip()
        if kind not in DEVICE_KINDS:
            raise ValueError(f"種別が不正です: {name}")
        panel = str(ent.get("panel") or "gdep073e01").strip()
        if panel not in PANELS:
            raise ValueError(f"パネル種別が不正です: {name}")
        rec = {"name": name, "kind": kind, "panel": panel}
        if kind == "push":
            url = str(ent.get("url") or "").strip().rstrip("/")
            if "|" in url:  # 'URL|パネル' の貼り付けも受け付ける
                u, p = url.rsplit("|", 1)
                if p in PANELS:
                    url, panel = u.rstrip("/"), p
                    rec["panel"] = panel
            parsed = urlsplit(url)
            if parsed.scheme not in ("http", "https") or not parsed.hostname:
                raise ValueError(f"URLの形式が不正です: {name} ({url})")
            if url.lower() in push_urls:
                raise ValueError(f"URLが重複しています: {url}")
            push_urls.add(url.lower())
            rec["url"] = url
            # v1.32: Push 先にも任意でデバイスIDを持てる (同じ物理端末の
            # プル側と同一端末として結線するため)。検証は pull と同じ
            # 形式 (空でない・空白なし)。pull 側との重複は同一端末の
            # 指標なので許可する。
            did = str(ent.get("device_id") or "").strip()
            if did:
                if any(c.isspace() for c in did):
                    raise ValueError(f"デバイスIDが不正です: {name}")
                rec["device_id"] = did
        else:
            did = str(ent.get("device_id") or "").strip()
            if not did or any(c.isspace() for c in did):
                raise ValueError(f"デバイスIDが不正です: {name}")
            if did in pull_ids:
                raise ValueError(f"デバイスIDが重複しています: {did}")
            pull_ids.add(did)
            rec["device_id"] = did
        names.add(name)
        out.append(rec)
    return out


def sanitize_devices(values) -> list:
    """検証して正規化する (不正な内容は空として扱う読み取り用)。"""
    try:
        return validate_devices(values)
    except Exception:
        return []


def load_devices(path) -> list:
    """データ置き場の devices.json を読む (毎サイクル読み直す)。"""
    try:
        return sanitize_devices(load_json_file(path, []))
    except Exception:
        return []


def registered_push_entries(devices) -> list:
    """登録デバイス (push) の esp32エントリ文字列の一覧。"""
    return [device_entry(r) for r in devices or []
            if (r or {}).get("kind") == "push"]


def device_latlon(entry: dict | None, adj: dict, geo_cache_path=None):
    """デバイス別地域設定 → (緯度, 経度)。緯度経度が無く住所だけの
    場合は前方ジオコーディングで解決する (キャッシュ経由)。解決
    できない場合は全体設定 (調整値の weather_lat/lon) に落ちる。"""
    if entry:
        if entry.get("lat") is not None and entry.get("lon") is not None:
            return float(entry["lat"]), float(entry["lon"])
        if entry.get("address"):
            got = forward_geocode(entry["address"], geo_cache_path)
            if got:
                return got
    return (float(adj.get("weather_lat", WEATHER_DEFAULT_LAT)),
            float(adj.get("weather_lon", WEATHER_DEFAULT_LON)))


def load_heartbeats(path) -> dict:
    """調整WebUIが記録した heartbeats.json を読む
    ({名前: {received_at, ip, data}})"""
    d = load_json_file(path, {})
    return d if isinstance(d, dict) else {}


# ---------------- 遠隔設定配信 (v1.29、FW v2.20) ----------------
# pull型端末へサーバーから設定を配る仕組み。device_configs.json に
# 端末ごとの {version, config, sha256, applied_*} を保持し、フィード
# サーバーが GET /devcfg/<device_id>.json で配信、端末が POST
# /devcfg_ack で適用結果を返す。sha256 は「版数 + ':' + config の
# 正規化JSON」に対するもので、端末は受信した config 部分のバイト列
# そのままで検証する (並び替え・再整形をしない)。
DEVCFG_NAME = "device_configs.json"
DEVCFG_LOCK = threading.Lock()  # フィード配信・ack・調整WebUI予約の排他用

# 遠隔設定で扱えるキーと型。Wi-Fi は絶対に含めない (端末の接続手段
# そのものを遠隔で壊さないため)。night_start/night_end は 0時からの分。
DEVCFG_SCHEMA = {
    "plurl": str, "plurl2": str, "pull_min": int,
    "hburl": str, "hburl2": str, "hb_min": int,
    "ota_en": bool, "ota_url": str, "ota_hours": int,
    # v1.67: FW v2.86 の3本柱化に合わせた新項目と、FW v2.68 で
    # 入っていた log_persist (スキーマ未収載だった)
    "plurl3": str, "hburl3": str,
    "ota_url2": str, "ota_url3": str, "log_persist": bool,
    "night_en": bool, "night_start": int, "night_end": int,
    "rot_min": int,
    "led_bright": int, "led_colors": str, "led_night_off": bool,
    "led_access": bool, "led_access_color": int,
    # v1.36 (F10): 宅外公開トグル。False のとき端末は宅内 (プライベート
    # /リンクローカル) からの WebServer アクセスだけを受け付ける
    "wan_public": bool,
    # v1.36.5: 帯の取得待ち (FW v2.50)。帯の再取得に失敗した端末が、
    # 帯が取れるまで表示更新を見送る間の一時停止対象と上限。
    # 既定値は端末側 (Preferences) の既定と一致: feed=True /
    # hb=False / ota=True / cap=180分 / fallback=0 (そのままの予報)
    "band_wait_pause_feed": bool, "band_wait_pause_hb": bool,
    "band_wait_pause_ota": bool, "band_wait_cap_min": int,
    "band_wait_fallback": int,
    # v1.70: FW v2.88 の写真プル時間帯分離 (時間帯の外は帯のみ)
    "photo_en": bool, "photo_start": int, "photo_end": int,
    # v1.74: FW v2.92 の写真プル分離 (帯とは別の取得間隔と1日あたりの新規上限)
    "photo_min": int, "day_max": int,
    # v1.75: FW v2.93 の確認間隔 (devcfg/証明書確認の両方に適用)
    "cfg_min": int,
}
DEVCFG_INT_RANGES = {
    "pull_min": (1, 1440), "hb_min": (1, 1440), "ota_hours": (1, 168),
    "night_start": (0, 1439), "night_end": (0, 1439),
    "rot_min": (1, 1440), "led_bright": (0, 4), "led_access_color": (0, 7),
    "band_wait_cap_min": (30, 1440), "band_wait_fallback": (0, 1),
    "photo_start": (0, 1439), "photo_end": (0, 1439),
    "photo_min": (1, 1440), "day_max": (0, 50),  # v1.74: FW v2.92
    "cfg_min": (5, 1440),  # v1.75: FW v2.93
}


def devcfg_canonical(config: dict) -> str:
    """config の正規化JSON (キー整列・空白なし)。配信本文と sha256 の
    算出はどちらもこの文字列をそのまま使う。"""
    return json.dumps(config or {}, sort_keys=True,
                      separators=(",", ":"), ensure_ascii=False)


def devcfg_sha256(version: int, config: dict) -> str:
    body = f"{int(version)}:" + devcfg_canonical(config)
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def devcfg_public(entry: dict, srv: dict | None = None) -> dict:
    """端末へ返す /devcfg/<id>.json の内容。config は正規化JSONの
    バイト列をそのまま埋め込む (端末側の検証と一致させるため、
    ここで再ダンプした文字列を使う)。
    v1.32: srv ({"rev", "values"}) が渡されれば併せて含める (⑧の
    サーバー→端末方向の写し。sha256 は version+config のみが対象で
    srv は含まない)。"""
    version = int(entry.get("version") or 0)
    config = entry.get("config") or {}
    out = {"version": version, "config": config,
           "sha256": devcfg_sha256(version, config)}
    if srv is not None:
        out["srv"] = srv
    return out


def devcfg_body(entry: dict, srv: dict | None = None) -> bytes:
    """配信本文。config 部分は devcfg_canonical の文字列をそのまま
    埋め込む (json.dumps に任せると並びが変わり得るため手で組む)。
    v1.32: srv が渡されれば末尾に "srv" を追加する (sha256 の対象外)。"""
    version = int(entry.get("version") or 0)
    canon = devcfg_canonical(entry.get("config") or {})
    sha = hashlib.sha256(f"{version}:{canon}".encode("utf-8")).hexdigest()
    body = ('{"version":%d,"config":%s,"sha256":"%s"'
            % (version, canon, sha))
    if srv is not None:
        body += ',"srv":' + devcfg_canonical(srv)
    return (body + "}").encode("utf-8")


def load_device_configs(path) -> dict:
    """device_configs.json を読む ({device_id: entry})。"""
    d = load_json_file(path, {})
    return d if isinstance(d, dict) else {}


def save_device_configs(path, data: dict):
    # v1.35 (S5): 原子書き込み + 直前の正常な内容を .bak に残す
    atomic_write_text(path, json.dumps(data, ensure_ascii=False, indent=1),
                      backup=True)


# ---------------- 証明書自動更新 (v1.39、FW v2.72) ----------------
# Pull 型の証明書更新。Altare サーバーが ACME (DNS-01) の注文を回し、
# 端末は /cert/<device_id>.json をポーリングして次の行動を受け取る:
#   {"action":"csr"}                 鍵+CSR を作って /cert_ack で送る
#   {"action":"set_txt","txt": "..."} DuckDNS の TXT を設定して ack
#   {"action":"install","fullchain_b64": ...}  証明書を入れて ack
# DuckDNS トークンは端末の外に出ない (TXT 設定は端末自身が行う)。
# 状態は cert_jobs.json に保持し、発行実績は cert_status.json に残す。
# 有効化は環境変数: ACME_ENABLED=1, ACME_DIRECTORY (既定は本番 LE)、
# ACME_CONTACT (任意)、ACME_RENEW_DAYS (既定45)。
# 対象端末は ACME_DEVICES="端末ID=証明書の名前,..." のカンマ区切りで
# 複数指定できる (v1.47)。未設定の場合は従来の単一ペア
# ACME_CERT_NAME + ACME_DEVICE_ID にフォールバックする。
# ステージング directory のときは install を端末へ渡さない (dry-run)。
CERT_JOBS_NAME = "cert_jobs.json"
CERT_STATUS_NAME = "cert_status.json"
CERT_ACCOUNT_KEY_NAME = "acme_account_key.pem"
CERT_LOCK = threading.Lock()
_CERT_THREADS: dict = {}


def _cert_parse_devices(raw) -> list:
    """ACME_DEVICES の "端末ID=名前,端末ID=名前" を対象リストへ変換。

    形式が不正な要素は黙って捨てる (1要素の typo で全対象が落ち
    ないように)。同一 device_id は最初の要素を優先する。
    """
    out = []
    seen = set()
    for part in (raw or "").split(","):
        part = part.strip()
        if not part or "=" not in part:
            continue
        did, name = part.split("=", 1)
        did, name = did.strip(), name.strip()
        if not did or not name or did in seen:
            continue
        seen.add(did)
        out.append({"device_id": did, "name": name})
    return out


def cert_config() -> dict:
    d = os.environ.get("ACME_DIRECTORY", "").strip()
    staging = "acme-staging" in d
    targets = _cert_parse_devices(os.environ.get("ACME_DEVICES", ""))
    if not targets:
        name = os.environ.get("ACME_CERT_NAME", "").strip()
        device_id = os.environ.get("ACME_DEVICE_ID", "").strip()
        if name and device_id:
            targets = [{"device_id": device_id, "name": name}]
    first = targets[0] if targets else {"device_id": "", "name": ""}
    return {
        "enabled": os.environ.get("ACME_ENABLED", "") == "1",
        # name / device_id は先頭対象 (旧来の単一前提コードとの互換用)
        "name": first["name"],
        "device_id": first["device_id"],
        "targets": targets,
        "directory": d or "https://acme-v02.api.letsencrypt.org/directory",
        "staging": staging,
        "contact": os.environ.get("ACME_CONTACT", "").strip(),
        "renew_days": int(os.environ.get("ACME_RENEW_DAYS", "45") or "45"),
    }


def cert_target_name(cfg, device_id):
    """対象リストから device_id に対応する証明書名を返す。

    対象外なら None。
    """
    for t in cfg.get("targets") or []:
        if t.get("device_id") == device_id:
            return t.get("name") or None
    return None


def cert_load(path, name, default):
    d = load_json_file(Path(path) / name, default)
    return d if isinstance(d, type(default)) else default


def cert_save(path, name, data):
    atomic_write_text(Path(path) / name,
                      json.dumps(data, ensure_ascii=False, indent=1),
                      backup=True)


def cert_job_for(path, device_id):
    jobs = cert_load(path, CERT_JOBS_NAME, {})
    job = jobs.get(device_id)
    return job if isinstance(job, dict) else None


def cert_set_job(path, device_id, job):
    with CERT_LOCK:
        jobs = cert_load(path, CERT_JOBS_NAME, {})
        if job is None:
            jobs.pop(device_id, None)
        else:
            jobs[device_id] = job
        cert_save(path, CERT_JOBS_NAME, jobs)


def cert_public(path, device_id):
    """端末の GET /cert/<id>.json へ返す内容 (無ければ None=404)。"""
    job = cert_job_for(path, device_id)
    if not job:
        return None
    st = job.get("state")
    if st == "need_csr":
        return {"action": "csr"}
    if st == "wait_txt":
        return {"action": "set_txt", "txt": job.get("txt", "")}
    if st == "ready":
        # PEM は base64 で渡す (端末の簡易 JSON 読みはエスケープされた
        # 改行を扱えないため)
        import base64 as _b64
        return {"action": "install",
                "fullchain_b64": _b64.b64encode(
                    job.get("fullchain", "").encode("ascii")
                ).decode("ascii")}
    return None


def _cert_client(path, cfg):
    import acme_client
    key_path = Path(path) / CERT_ACCOUNT_KEY_NAME
    # v1.40.2: メモリ保持フォールバック経由で読む。ディスク直読みでは
    # ENOSPC 時に保持中の鍵が見えず、呼び出しごとに新規アカウントを
    # 作ってしまい、注文したアカウントと finalize のアカウントが
    # 食い違って ACME に拒否される。
    try:
        key_pem = read_text_with_fallback(key_path) or None
    except Exception:
        key_pem = None
    client = acme_client.AcmeClient(
        cfg["directory"], account_key_pem=key_pem,
        contact=(f"mailto:{cfg['contact']}" if cfg["contact"] else None))
    if key_pem is None:
        atomic_write_text(key_path, client.account_key_pem())
        try:
            os.chmod(key_path, 0o600)
        except Exception:
            pass
    if client.find_account() is None:
        client.ensure_account()
    return client


def _cert_fail(path, device_id, job, error):
    job["state"] = "failed"
    job["error"] = str(error)[:300]
    job["failed_at"] = int(time.time())
    cert_set_job(path, device_id, job)
    print(f"[cert] job failed for {device_id}: {error}")


def _cert_thread_alive(device_id):
    t = _CERT_THREADS.get(device_id)
    return bool(t and t.is_alive())


# ---- v1.40.2: cryptography 非依存の PEM/DER 最小処理 ----
# Altare ノードのディスク枯渇で cryptography を pip 導入できないため、
# CSR は armor を剥がして DER 化するだけ、証明書は有効期限だけを
# DER から読み取る。署名・検証は一切しない (検証は LE と端末が担う)。

def _pem_to_der(pem: str) -> bytes:
    """PEM 文字列を DER バイト列へ変換する (armor を剥がすだけ)。"""
    import base64 as _b64
    body = "".join(ln.strip() for ln in pem.strip().splitlines()
                   if ln and not ln.startswith("-----"))
    return _b64.b64decode(body)


def _der_read_tlv(buf, pos):
    tag = buf[pos]
    pos += 1
    first = buf[pos]
    pos += 1
    if first & 0x80:
        n = first & 0x7F
        length = int.from_bytes(buf[pos:pos + n], "big")
        pos += n
    else:
        length = first
    return tag, pos, length, pos + length


def _der_children_of(buf, start, end):
    out = []
    pos = start
    while pos < end:
        tag, cs, ln, nxt = _der_read_tlv(buf, pos)
        out.append((tag, cs, ln))
        pos = nxt
    return out


def _der_time_to_iso(raw: str) -> str:
    raw = raw.strip().rstrip("Z")
    if len(raw) <= 12:  # UTCTime YYMMDDHHMM[SS]
        yy = int(raw[0:2])
        year = 2000 + yy if yy < 50 else 1900 + yy
        rest = raw[2:]
    else:               # GeneralizedTime YYYYMMDDHHMMSS
        year = int(raw[0:4])
        rest = raw[4:]
    mo, dd, hh, mm = (int(rest[0:2]), int(rest[2:4]),
                      int(rest[4:6]), int(rest[6:8]))
    ss = int(rest[8:10]) if len(rest) >= 10 else 0
    return f"{year:04d}-{mo:02d}-{dd:02d}T{hh:02d}:{mm:02d}:{ss:02d}Z"


def _cert_not_after_from_pem(pem_chain: str) -> str:
    """PEM チェーン先頭の証明書から notAfter を ISO 文字列で返す。"""
    first = pem_chain.split("-----END CERTIFICATE-----")[0] \
        + "-----END CERTIFICATE-----"
    der = _pem_to_der(first)
    _tag, cs, ln, _ = _der_read_tlv(der, 0)          # Certificate SEQ
    top = _der_children_of(der, cs, cs + ln)
    _ttag, tcs, tln = top[0]                          # tbsCertificate SEQ
    fields = _der_children_of(der, tcs, tcs + tln)
    i = 1 if fields[0][0] == 0xA0 else 0              # [0] version (任意)
    _vtag, vcs, vln = fields[i + 3]                   # validity SEQ
    times = _der_children_of(der, vcs, vcs + vln)
    _ntag, ncs, nln = times[1]                        # notAfter
    return _der_time_to_iso(der[ncs:ncs + nln].decode("ascii"))


def _cert_run_order(path, device_id, job):
    """CSR 受領後: 注文を作り TXT 値を job に置く (別スレッド)。"""
    cfg = cert_config()
    try:
        client = _cert_client(path, cfg)
        # v1.47: 注文する名前は対象端末のものを引く (ジョブ作成時に
        # 記録した名前を優先し、無ければ対象リストから解決する)
        name = (job.get("name") or cert_target_name(cfg, device_id)
                or cfg["name"])
        order = client.new_order(name)
        ch = client.dns01_challenge(order)
        job["order_url"] = order.get("_url")
        job["finalize_url"] = order.get("finalize")
        job["authz_url"] = ch["authz_url"]
        job["challenge_url"] = ch["challenge_url"]
        job["txt"] = ch["txt_value"]
        if ch.get("already_valid"):
            # v1.40.7: LE の認証済みキャッシュが有効な間は DNS-01 の
            # TXT 設定が不要 (txt_value は空で返る)。wait_txt へ進めると
            # 端末が空の TXT を設定しようとして失敗するため、検証・
            # 発行スレッドへ直接進める。
            job["state"] = "validating"
            cert_set_job(path, device_id, job)
            print(f"[cert] authorization already valid for {device_id}, "
                  f"skipping TXT")
            t = threading.Thread(target=_cert_run_finalize,
                                 args=(path, device_id, dict(job)),
                                 daemon=True)
            _CERT_THREADS[device_id] = t
            t.start()
            return
        job["state"] = "wait_txt"
        cert_set_job(path, device_id, job)
        print(f"[cert] order created for {device_id}, TXT ready")
    except Exception as e:
        _cert_fail(path, device_id, job, e)


def _cert_trim_chain(pem: str, keep: int = 3) -> str:
    """配布チェーンを先頭 keep 枚に切り詰める (v1.40.4)。

    LE の既定チェーンはリーフ+中間+ルート+クロス署名ルートの4枚で
    約4.8KB あり、端末の NVS (20KB 分割、他用途と共用) への保存が
    失敗した (2026-11-29 本番初回 install: 保存に失敗)。末尾の
    クロス署名ルートは代替トラストパス用で配信には不要なため落とす。
    """
    blocks = [b for b in pem.split("\n\n") if "BEGIN CERTIFICATE" in b]
    if len(blocks) <= keep:
        return pem
    return "\n\n".join(blocks[:keep]) + "\n"


def _cert_run_finalize(path, device_id, job):
    """TXT 設定 ack 後: 検証→確定→証明書取得 (別スレッド)。"""
    cfg = cert_config()
    try:
        # DuckDNS の伝播待ち (TTL 60s 実績。LE 側でも再試行される)
        time.sleep(45)
        client = _cert_client(path, cfg)
        client.respond_and_validate(job["challenge_url"],
                                    job["authz_url"])
        order = {"finalize": job["finalize_url"], "_url": job["order_url"]}
        order = client.finalize(order, _pem_to_der(job["csr_pem"]))
        pem = client.download_fullchain(order)
        not_after = _cert_not_after_from_pem(pem)
        if cfg["staging"]:
            job["state"] = "dryrun_done"
            job["not_after"] = not_after
            cert_set_job(path, device_id, job)
            status = cert_load(path, CERT_STATUS_NAME, {})
            status[device_id] = {"dryrun_ok_at": int(time.time()),
                                 "staging_not_after": not_after}
            cert_save(path, CERT_STATUS_NAME, status)
            print(f"[cert] staging dry-run OK for {device_id} "
                  f"(not_after {not_after})")
            return
        job["fullchain"] = _cert_trim_chain(pem)
        job["not_after"] = not_after
        job["state"] = "ready"
        cert_set_job(path, device_id, job)
        print(f"[cert] certificate ready for {device_id} "
              f"(not_after {not_after})")
    except Exception as e:
        _cert_fail(path, device_id, job, e)


def cert_handle_ack(path, device_id, payload) -> dict:
    """端末の POST /cert_ack を処理する。{ok} か {ok:False,error}。"""
    cfg = cert_config()
    if not cfg["enabled"]:
        return {"ok": False, "error": "disabled"}
    job = cert_job_for(path, device_id)
    if not job:
        return {"ok": False, "error": "no job"}
    action = str(payload.get("action") or "")
    ok = payload.get("ok", True)
    if payload.get("error"):
        _cert_fail(path, device_id, job,
                   f"device: {str(payload['error'])[:200]}")
        return {"ok": True}
    if action == "csr" and job.get("state") == "need_csr":
        csr_pem = str(payload.get("csr") or "")
        if "BEGIN CERTIFICATE REQUEST" not in csr_pem:
            return {"ok": False, "error": "bad csr"}
        job["csr_pem"] = csr_pem
        job["state"] = "ordering"
        cert_set_job(path, device_id, job)
        if not _cert_thread_alive(device_id):
            t = threading.Thread(target=_cert_run_order,
                                 args=(path, device_id, dict(job)),
                                 daemon=True)
            _CERT_THREADS[device_id] = t
            t.start()
        return {"ok": True}
    if action == "set_txt" and job.get("state") == "wait_txt":
        if ok is False:
            _cert_fail(path, device_id, job, "device txt set failed")
            return {"ok": True}
        job["state"] = "validating"
        cert_set_job(path, device_id, job)
        if not _cert_thread_alive(device_id):
            t = threading.Thread(target=_cert_run_finalize,
                                 args=(path, device_id, dict(job)),
                                 daemon=True)
            _CERT_THREADS[device_id] = t
            t.start()
        return {"ok": True}
    if action == "install" and job.get("state") == "ready":
        if ok is False:
            _cert_fail(path, device_id, job, "device install failed")
            return {"ok": True}
        status = cert_load(path, CERT_STATUS_NAME, {})
        status[device_id] = {"not_after": job.get("not_after", ""),
                             "issued_at": int(time.time())}
        cert_save(path, CERT_STATUS_NAME, status)
        cert_set_job(path, device_id, None)
        print(f"[cert] installed on {device_id}, "
              f"not_after {job.get('not_after')}")
        return {"ok": True}
    return {"ok": False, "error": "unexpected ack"}


def cert_request_job(path, device_id):
    """端末の POST /cert_request を処理する (v1.40.6、手動取得)。

    ACME が有効で対象端末が一致すれば、進行中ジョブが無いときに
    新規ジョブを作る。failed ジョブは作り直す (cert_tick の24時間
    待ちを手動では適用しない)。{ok} か {ok:False,error} を返す。
    """
    cfg = cert_config()
    if not cfg["enabled"]:
        return {"ok": False, "error": "disabled"}
    if not cfg["targets"]:
        return {"ok": False, "error": "not configured"}
    name = cert_target_name(cfg, device_id)
    if name is None:
        return {"ok": False, "error": "device mismatch"}
    job = cert_job_for(path, device_id)
    if job and job.get("state") != "failed":
        return {"ok": True, "state": job.get("state"), "existing": True}
    cert_set_job(path, device_id,
                 {"state": "need_csr", "created_at": int(time.time()),
                  "manual": True, "name": name})
    print(f"[cert] manual renewal job created for {device_id}")
    return {"ok": True, "state": "need_csr"}


def cert_tick(path):
    """定期呼び出し: 対象端末を巡回し、更新期限が近い (または実績
    不明) 端末に job を作る (v1.47: 複数対象対応)。

    failed の job は作り直さない (1日1回まで。呼び出し側の周期で
    failed_at から24時間経過後にだけ再作成する)。この扱いは
    端末ごとに独立している。
    """
    cfg = cert_config()
    if not cfg["enabled"]:
        return
    for target in cfg["targets"]:
        _cert_tick_one(path, cfg, target)


def _cert_tick_one(path, cfg, target):
    device_id = target["device_id"]
    job = cert_job_for(path, device_id)
    if job:
        if job.get("state") == "failed":
            if int(time.time()) - int(job.get("failed_at") or 0) < 86400:
                return
            cert_set_job(path, device_id, None)
        else:
            # dryrun_done を含め、進行中/完了済みの job がある間は
            # 作り直さない (従来どおり)
            return
    status = cert_load(path, CERT_STATUS_NAME, {})
    rec = status.get(device_id) or {}
    not_after = rec.get("not_after") or ""
    if not_after:
        try:
            exp = time.mktime(time.strptime(not_after, "%Y-%m-%dT%H:%M:%SZ"))
            exp -= time.timezone  # strptime はローカル解釈、値は UTC
            if exp - time.time() > cfg["renew_days"] * 86400:
                return
        except Exception:
            pass
    cert_set_job(path, device_id,
                 {"state": "need_csr", "created_at": int(time.time()),
                  "name": target["name"]})
    print(f"[cert] renewal job created for {device_id} "
          f"(not_after record: {not_after or 'none'})")


def devcfg_clean_config(req) -> dict:
    """予約リクエストの config を検証して正規化する。不正なら理由つき
    ValueError。未知キーは捨て、型と範囲を DEVCFG_SCHEMA で縛る。
    URL系の空文字は「クリア」として保持する (plurl2 の解除など)。"""
    if not isinstance(req, dict):
        raise ValueError("config が不正です")
    out = {}
    for key, val in req.items():
        typ = DEVCFG_SCHEMA.get(key)
        if typ is None:
            continue
        if typ is bool:
            if not isinstance(val, bool):
                raise ValueError(f"{key} は真偽値で指定してください")
            out[key] = val
        elif typ is int:
            if isinstance(val, bool) or not isinstance(val, int):
                raise ValueError(f"{key} は整数で指定してください")
            lo, hi = DEVCFG_INT_RANGES[key]
            if not (lo <= val <= hi):
                raise ValueError(f"{key} は {lo}〜{hi} で指定してください")
            out[key] = val
        else:
            if not isinstance(val, str):
                raise ValueError(f"{key} は文字列で指定してください")
            val = val.strip()
            if len(val) > 300:
                raise ValueError(f"{key} が長すぎます")
            if key.startswith(("plurl", "hburl", "ota_url")):
                if val and not (val.startswith("http://")
                                or val.startswith("https://")):
                    raise ValueError(f"{key} は http(s):// で始めてください")
            out[key] = val
    if not out:
        raise ValueError("変更する項目がありません")
    return out


def hb_stale_devices(heartbeats: dict, now: float, hours: float) -> list:
    """ハートビートが hours 時間を超えて途絶えている端末を
    [(名前, 最終受信epoch)] で返す (途絶アラート用、v1.29)。
    受信記録が無い/壊れている端末は対象にしない。"""
    limit = float(hours) * 3600.0
    out = []
    for name, rec in (heartbeats or {}).items():
        try:
            at = float((rec or {}).get("received_at") or 0)
        except Exception:
            at = 0
        if at > 0 and now - at > limit:
            out.append((name, at))
    return out



def heartbeat_for_entry(entry: str, heartbeats: dict):
    """Push送信先エントリに対応するハートビートを探す。今すぐ配信と
    同じ「ハートビートのIPアドレス → 送信先」の対応付けを使う。
    戻り値は (ハートビート名, data) または (None, {})。"""
    host = ""
    try:
        host = urlsplit(entry if "//" in entry else "//" + entry).hostname or ""
    except Exception:
        host = ""
    if not host:
        return None, {}
    for name, rec in (heartbeats or {}).items():
        if not isinstance(rec, dict):
            continue
        data = rec.get("data") or {}
        ips = {str(rec.get("ip") or ""), str(data.get("ipv4") or ""),
               str(data.get("ipv6") or "")}
        if host in ips:
            return name, data
    return None, {}


def heartbeat_name_for_device_id(device_id: str, heartbeats: dict):
    """デバイスID (epd-XXXXXX) からハートビート名を引く (v2.11 の
    ハートビートには device_id が含まれる)。"""
    if not device_id:
        return None
    for name, rec in (heartbeats or {}).items():
        if isinstance(rec, dict) and (rec.get("data") or {}).get("device_id") == device_id:
            return name
    return None


# ---------------- デバイス名の復号と別名解決 (v1.27) ----------------
# 端末は設定値から組み立てた URL のパスに拠点名 (日本語あり) を含める。
# FW v2.18 以降は非ASCIIをパーセント符号化して送るため、サーバー側は
# 復号して照合する。旧ファームが UTF-8 の生バイトで送った場合は
# http.server が latin-1 として読むため文字化けするので、その形も
# 修復して受け付ける (受け側の互換)。

def decode_path_name(raw: str) -> str:
    """URLパスから取り出した名前を復号する。パーセント符号化されて
    いれば unquote し、符号化されていない生の UTF-8 (latin-1 経由の
    文字化け) なら修復する。ASCII名はそのまま。"""
    s = str(raw or "")
    if "%" in s:
        s = unquote(s)
    elif any(ord(c) > 127 for c in s):
        try:
            fixed = s.encode("latin-1").decode("utf-8")
            if fixed != s:
                s = fixed
        except Exception:
            pass
    return s


def valid_heartbeat_name(name: str) -> bool:
    """ハートビート名の検証 (v1.27 で日本語を許可)。パス区切りや
    制御文字は受け付けない。長さは 64 文字まで (旧検証と同等)。"""
    if not name or len(name) > 64 or name in (".", ".."):
        return False
    return all(c not in "/\\" and 0x20 <= ord(c) != 0x7f
               for c in name)


def _url_host_key(u) -> str:
    """URL / Push エントリ文字列 → 照合用のホストキー (v1.50)。
    scheme (http / https)、既定ポート (80/443)、末尾スラッシュ、
    パネルサフィックス (|panel) を同一視し、"host" または
    "host:port" (非既定ポートのときだけ) を返す。URL とみなせない
    文字列 (端末名など) は "" を返す。"""
    s = str(u or "").strip().rstrip("/")
    if not s:
        return ""
    s = s.split("|", 1)[0].strip()
    if "://" not in s:
        if " " in s or "." not in s:
            return ""
        s = "//" + s
    try:
        p = urlsplit(s)
        host = (p.hostname or "").lower()
        port = p.port
    except Exception:
        return ""
    if not host:
        return ""
    if port and port not in (80, 443):
        return f"{host}:{port}"
    return host


def device_alias_keys(key, heartbeats: dict, devices=None,
                      entries=None) -> list:
    """物理端末の別名キー一覧 (候補順、重複なし)。

    同じ端末でも、問い合わせや保存の経路によってキーが異なる
    (Push送信先エントリ / ハートビート名 / デバイスID / デバイス登録の
    拠点名)。デバイスID (ハートビートやプルで送られる epd-XXXXXX) を
    軸に、登録とハートビートを相互に引き当て、同一端末の既知の識別子
    をすべて候補として返す。デバイス別設定 (帯表示・天気の地域・
    メッセージ・アルバム) の照合はこの候補全体に対して行うことで、
    どの識別子で問い合わせても同じ端末の設定にたどり着ける。
    key 自身を先頭にし、続いてハートビート名 (受信が新しい順)、
    デバイスID、登録の拠点名、Push エントリ / URL の順に並べる。"""
    out = []

    def add(v):
        v = str(v or "").strip()
        if v and v not in out:
            out.append(v)

    add(key)
    hbs = heartbeats or {}
    # デバイスIDを確定する
    did = ""
    k = str(key or "")
    if k in hbs:
        did = str(((hbs.get(k) or {}).get("data") or {}).get("device_id")
                  or "")
    if not did:
        for _n, rec in hbs.items():
            if isinstance(rec, dict) and \
                    (rec.get("data") or {}).get("device_id") == k and k:
                did = k
                break
    reg = devices or []
    rec_by_name = {}
    for rec in reg:
        if isinstance(rec, dict) and rec.get("name"):
            rec_by_name[rec["name"]] = rec
    if not did and k:
        # v1.32: キー自体が登録レコード (push/pull) の device_id なら
        # それがデバイスID (ハートビートが無い端末でも結線できる)
        for rec in reg:
            if isinstance(rec, dict) and rec.get("device_id") == k:
                did = k
                break
    if not did:
        # v1.32: Push レコードに device_id があれば、名前・エントリ・
        # URL のどれがキーでもそれをデバイスIDとして採用する
        for rec in reg:
            if isinstance(rec, dict) and rec.get("kind") == "push" \
                    and rec.get("device_id") \
                    and k in (rec.get("name"), device_entry(rec),
                              str(rec.get("url") or "")):
                did = str(rec["device_id"])
                break
    if not did and k in rec_by_name \
            and rec_by_name[k].get("kind") == "pull":
        did = str(rec_by_name[k].get("device_id") or "")
    if not did and k in rec_by_name \
            and rec_by_name[k].get("kind") == "push":
        # 登録名 (Push) → エントリ → ハートビート (IP対応付け) → ID
        _n, data = heartbeat_for_entry(
            device_entry(rec_by_name[k]), hbs)
        if data:
            did = str(data.get("device_id") or "")
    if not did and entries:
        # Push エントリ → ハートビート (IP対応付け) → デバイスID
        _n, data = heartbeat_for_entry(k, hbs)
        if data:
            did = str(data.get("device_id") or "")
    if not did:
        # v1.50: キーが URL の場合、ホストが一致する Push 登録から
        # デバイスIDを引く (http/https の違いは同一視する。登録が
        # https なのに http の URL キーで設定が保存され、別端末の
        # ように分かれてしまう問題への対処)
        hk = _url_host_key(k)
        if hk:
            for rec in reg:
                if isinstance(rec, dict) and rec.get("kind") == "push" \
                        and rec.get("device_id") \
                        and _url_host_key(rec.get("url")) == hk:
                    did = str(rec["device_id"])
                    break
    # 同じデバイスIDを持つハートビート名 (受信が新しい順)
    if did:
        named = [(str((rec or {}).get("received_at") or 0), name)
                 for name, rec in hbs.items()
                 if isinstance(rec, dict)
                 and (rec.get("data") or {}).get("device_id") == did]
        for _at, name in sorted(named, reverse=True):
            add(name)
        add(did)
    # ハートビート名そのものがキーで、IP対応付けできる Push 先も別名
    if k in hbs:
        data = (hbs.get(k) or {}).get("data") or {}
        ips = {str((hbs.get(k) or {}).get("ip") or ""),
               str(data.get("ipv4") or ""), str(data.get("ipv6") or "")}
        for e in entries or []:
            try:
                host = urlsplit(
                    e if "//" in e else "//" + e).hostname or ""
            except Exception:
                host = ""
            if host and host in ips:
                add(e)
    # デバイス登録との相互引き当て
    for rec in reg:
        if not isinstance(rec, dict):
            continue
        match = (rec.get("name") in out
                 or (did and rec.get("device_id") == did)
                 or (rec.get("kind") == "push"
                     and (device_entry(rec) in out
                          or str(rec.get("url") or "") in out)))
        if not match and did and rec.get("kind") == "push":
            # エントリに対応するハートビートのデバイスIDが一致すれば
            # 同じ端末の登録とみなす (登録名やエントリがキーでなくても
            # ハートビート名・デバイスIDから登録へたどれるように)
            _n, _d = heartbeat_for_entry(device_entry(rec), hbs)
            if _d and str(_d.get("device_id") or "") == did:
                match = True
        if not match and rec.get("kind") == "push":
            # v1.50: URL のホストが一致すれば同一端末の登録とみなす
            # (http/https の違いは同一視)
            hk = _url_host_key(rec.get("url"))
            if hk and any(_url_host_key(a) == hk for a in out):
                match = True
        if match:
            add(rec.get("name"))
            if rec.get("kind") == "push":
                add(device_entry(rec))
                add(rec.get("url"))
            else:
                add(rec.get("device_id"))
    # Push エントリがキーなら対応するハートビート名も別名にする
    if entries is None or k in (entries or []):
        name, data = heartbeat_for_entry(k, hbs)
        if name:
            add(name)
            if data.get("device_id"):
                add(data.get("device_id"))
    # v1.50: URL キーとホストが一致するエントリ (scheme 違い) も別名
    hk = _url_host_key(k)
    if hk:
        for e in entries or []:
            if _url_host_key(e) == hk:
                add(e)
    return out


# ---------------- 端末別トークン (v1.38、#6) ----------------
# マスター秘密 = 共通トークン (サーバー .env の API_TOKEN)。端末別
# トークンは HMAC-SHA256(key=マスター, msg=device_id) の hex で、
# サーバーは検証のたびに導出するため端末別秘密の保存は不要。
# 移行は段階制: A=サーバー両対応＋ハートビート応答で配布 (本版)、
# B=端末が受領して切替 (FW v2.65)、C=サーバー→端末の送信を導出へ
# (PUSH_DEVICE_TOKEN=derived)、D=端末向けエンドポイントのマスター
# 受理を停止 (DEVICE_AUTH_DERIVED_ONLY=1)。既定はどちらも現行動作。

def device_token(master, device_id) -> str:
    """端末別トークンを導出する。マスターが短い/空、または
    device_id が空なら "" を返す (fail-closed)。"""
    master = str(master or "")
    device_id = str(device_id or "")
    if len(master) < 16 or not device_id:
        return ""
    return hmac.new(master.encode("utf-8"), device_id.encode("utf-8"),
                    hashlib.sha256).hexdigest()


def derived_only() -> bool:
    """段階D フラグ: DEVICE_AUTH_DERIVED_ONLY=1 のとき True。"""
    return os.environ.get("DEVICE_AUTH_DERIVED_ONLY", "").strip() == "1"


def peer_role_config() -> str:
    """主系/待機系の指定 (v1.46)。環境変数 PEER_ROLE の値:
    "primary" = このサーバーを主系にする、"standby" = 待機系にする、
    それ以外 (未設定含む) は "auto" = 従来どおりの役割 (単体版は主系、
    報告側は待機系+フェイルオーバー)。両サーバーで一貫して設定する
    前提で、報告+キューの枠組みの中で役割だけを決める。"""
    v = os.environ.get("PEER_ROLE", "").strip().lower()
    return v if v in ("primary", "standby") else "auto"


def push_uses_derived() -> bool:
    """段階C フラグ: PUSH_DEVICE_TOKEN=derived のとき True。"""
    return os.environ.get(
        "PUSH_DEVICE_TOKEN", "").strip().lower() == "derived"


def peer_extra_headers(raw: str) -> dict:
    """連携先への呼び出しに追加するヘッダ (v1.40.12)。

    PEER_AUTH_HEADER / peer_auth_header に "Name: Value" 形式で1つだけ
    指定する。HA の Ingress 経由で連携先へ届く場合に、HA の長期
    アクセストークンを Authorization: Bearer ... として付ける用途。
    不正な形式なら空 dict (追加なし)。"""
    raw = (raw or "").strip()
    if ":" not in raw:
        return {}
    name, value = raw.split(":", 1)
    name, value = name.strip(), value.strip()
    return {name: value} if name and value else {}


def notify_webhook_url() -> str:
    """通知 Webhook の URL (v1.45 で汎用化)。環境変数
    NOTIFY_WEBHOOK_URL を優先し、未設定なら従来の
    DISCORD_WEBHOOK_URL にフォールバックする (互換維持)。"""
    return (os.environ.get("NOTIFY_WEBHOOK_URL", "").strip()
            or os.environ.get("DISCORD_WEBHOOK_URL", "").strip())


def webhook_payload(url: str, text: str) -> dict:
    """通知先に応じたペイロード (v1.45)。Discord の Webhook には
    従来どおり {"content": ...} を、それ以外の汎用 Webhook には
    text / content / event を含む JSON を返す。"""
    u = (url or "").lower()
    if "discord.com" in u or "discordapp.com" in u:
        return {"content": text}
    return {"text": text, "content": text, "event": "epd-bridge"}


def discord_notify(webhook_url: str, text: str) -> bool:
    """通知 Webhook へ投稿する (v1.42、v1.45 で汎用化)。引数の URL が
    空なら環境変数 (NOTIFY_WEBHOOK_URL → DISCORD_WEBHOOK_URL) から
    解決する。URL 未設定や失敗時は False を返すだけで、呼び出し元の
    処理は止めない。"""
    url = (webhook_url or "").strip() or notify_webhook_url()
    if not url:
        return False
    try:
        r = requests.post(url, json=webhook_payload(url, text),
                          timeout=10)
        return r.status_code in (200, 204)
    except Exception:
        return False


# v1.45: 汎用名の別名 (呼び出し側は従来名のままでも動作する)
notify_webhook = discord_notify


def load_feed_devices(path) -> dict:
    """feed_devices.json ({デバイスID: 最終フィード接触 epoch}) を読む
    (v1.53)。フィードサーバー (run_standalone / run_addon) が認証済み
    フィードアクセス (list.txt・ファイル取得など) のたびに記録する。
    値が数値でないエントリは落とし、読めなければ {} を返す。"""
    raw = load_json_file(path, {})
    if not isinstance(raw, dict):
        return {}
    out = {}
    for k, v in raw.items():
        try:
            out[str(k)] = float(v)
        except (TypeError, ValueError):
            continue
    return out


def pulled_within(last_pull, now, window_sec) -> bool:
    """最終 Pull 時刻が判定窓 (window_sec 秒) 内なら True (v1.53)。
    Pull の記録が無い (None / 0) 端末は False = Push する側に倒す。"""
    if not last_pull:
        return False
    try:
        return (float(now) - float(last_pull)) <= float(window_sec)
    except (TypeError, ValueError):
        return False


def push_pull_gate(entries, feed_map, window_sec, now, heartbeats,
                   devices=None) -> set:
    """自動 Push を見送るエントリ (raw) の集合を返す (v1.53)。

    Push は Pull の保険という位置づけにし、判定窓 (配信サイクルの
    間隔) 以内に Pull が来ている端末へは自動サイクルの写真 Push を
    しない。エントリのデバイスIDを引き当て、feed_devices.json の
    最終フィード接触が窓内なら見送り対象にする。デバイスIDが
    引けない / Pull 記録が無いエントリは対象外 (従来どおり Push)。"""
    skip = set()
    if not feed_map:
        return skip
    all_entries = [e[0] for e in entries]
    for raw, _url, _panel in entries:
        did = resolve_device_id(raw, heartbeats, devices, all_entries)
        if did and pulled_within(feed_map.get(did), now, window_sec):
            skip.add(raw)
    return skip


def resolve_device_id(key, heartbeats, devices=None, entries=None) -> str:
    """キー (Push エントリ / URL / ハートビート名 / デバイスID /
    登録の拠点名) からデバイスIDを引く。device_alias_keys の
    デバイスID確定ロジックと同じ引き当てで、ID だけを返す。
    引けなければ ""。"""
    hbs = heartbeats or {}
    k = str(key or "")
    did = ""
    if k in hbs:
        did = str(((hbs.get(k) or {}).get("data") or {}).get("device_id")
                  or "")
    if not did:
        for _n, rec in hbs.items():
            if isinstance(rec, dict) and \
                    (rec.get("data") or {}).get("device_id") == k and k:
                did = k
                break
    reg = devices or []
    rec_by_name = {}
    for rec in reg:
        if isinstance(rec, dict) and rec.get("name"):
            rec_by_name[rec["name"]] = rec
    if not did and k:
        for rec in reg:
            if isinstance(rec, dict) and rec.get("device_id") == k:
                did = k
                break
    if not did:
        for rec in reg:
            if isinstance(rec, dict) and rec.get("kind") == "push" \
                    and rec.get("device_id") \
                    and k in (rec.get("name"), device_entry(rec),
                              str(rec.get("url") or "")):
                did = str(rec["device_id"])
                break
    if not did and k in rec_by_name \
            and rec_by_name[k].get("kind") == "pull":
        did = str(rec_by_name[k].get("device_id") or "")
    if not did and k in rec_by_name \
            and rec_by_name[k].get("kind") == "push":
        _n, data = heartbeat_for_entry(
            device_entry(rec_by_name[k]), hbs)
        if data:
            did = str(data.get("device_id") or "")
    if not did and entries:
        _n, data = heartbeat_for_entry(k, hbs)
        if data:
            did = str(data.get("device_id") or "")
    return did


def push_weather_to_esp32(esp32: str, data: bytes, token: str = "") -> int:
    """天気ファイルだけを端末の /weather へ送る (ファームウェア
    v2.11+)。端末側で検証され、/weather.bin として保管される。"""
    url = esp32.rstrip("/") + "/weather"
    headers = {"X-API-Token": token} if token else {}
    files = {"weather": ("weather.bin", data, "application/octet-stream")}
    return _post_push_with_retry(url, files, headers, 60)


def _stamp_on(canvas: Image.Image, panel: str, adj: dict,
              stamp_text: str, strip_on: bool) -> Image.Image:
    """撮影日・場所スタンプをキャンバス (現在の座標系) へ描く。
    帯と重ならないよう、帯の高さぶん上下を避ける。"""
    avoid_top = (weather_strip_height(panel, adj)
                 if strip_on and adj.get("weather_pos") == "top" else 0)
    avoid_bottom = (weather_strip_height(panel, adj)
                    if strip_on and adj.get("weather_pos") != "top" else 0)
    return draw_date_stamp(canvas, stamp_text, adj,
                           avoid_top=avoid_top, avoid_bottom=avoid_bottom)


def convert_to_bin(img: Image.Image, fit: str = "blur",
                   orientation: str = "landscape", portrait_rotate: int = -90,
                   panel: str = "gdep073e01", adj: dict | None = None,
                   stamp_text: str | None = None,
                   report: dict | None = None) -> bytes:
    pw, ph = PANELS[panel]
    img = ImageOps.exif_transpose(img).convert("RGB")
    adj = adj or {}
    # v1.32: 帯を重ねない (reserve) 構成では、写真を帯を除いた小矩形の
    # 中央に配置する。従来は全面の中央に配置して帯の土台を上から塗って
    # いたため、帯の高さ分だけ上下の余白がずれていた。小矩形は viewer
    # 座標 (回転前) で組み、帯位置に応じてオフセットして全面キャンバス
    # へ貼る。下地は帯の背景色で初期化する (土台塗りは後段でも従来
    # どおり行う)。reserve でない構成 (帯なし / 重ねる ON) は従来と
    # バイト一致。
    reserve_pre = bool(adj.get("weather") or adj.get("msg_board")) \
        and not adj.get("band_overlay")
    vw, vh = (pw, ph) if orientation == PANEL_NATIVE[panel] else (ph, pw)
    if reserve_pre:
        sh = weather_strip_height(panel, adj)
        sub = compose(img, vw, vh - sh, fit)
        bg, _fg = weather_colors(adj)
        canvas = Image.new("RGB", (vw, vh), bg)
        canvas.paste(sub,
                     (0, sh if adj.get("weather_pos") == "top" else 0))
    else:
        canvas = compose(img, vw, vh, fit)
    if orientation != PANEL_NATIVE[panel]:
        canvas = canvas.rotate(portrait_rotate, expand=True)  # パネル座標へ回転
    assert canvas.size == (pw, ph), canvas.size
    # 自動モード (v1.14): 組み立て後・色調整前のキャンバスを解析して決める
    adj = resolve_adj(canvas, adj, report)
    canvas = adjust_image(canvas,
                          brightness=int(adj.get("brightness", 0)),
                          contrast=float(adj.get("contrast", 1.0)),
                          saturation=float(adj.get("saturation", 1.0)),
                          gamma=float(adj.get("gamma", 1.0)))
    strip_on = bool(adj.get("weather") or adj.get("msg_board"))
    reserve = strip_on and not adj.get("band_overlay")
    has_stamp = bool(stamp_text
                     and (adj.get("date_stamp") or adj.get("date_place")))
    if orientation != PANEL_NATIVE[panel] and (reserve or has_stamp):
        # パネル本来と違う向き (縦設置など、v1.31): 帯の土台と日付
        # スタンプは回転前の viewer 座標で描く。従来は回転後のパネル
        # 座標で描いていたため、帯が側面に横向きで出てスタンプも
        # 横向きになっていた。±90 度回転は画素の並べ替えのみで劣化
        # しないため、viewer 座標へ戻して描いてから再び回転する。
        canvas = canvas.rotate(-portrait_rotate, expand=True)
        if reserve:
            sh = weather_strip_height(panel, adj)
            vh = canvas.height
            y0, y1 = ((0, sh) if adj.get("weather_pos") == "top"
                      else (vh - sh, vh))
            bg, _fg = weather_colors(adj)
            ImageDraw.Draw(canvas).rectangle(
                [0, y0, canvas.width - 1, y1 - 1], fill=bg)
        if has_stamp:
            canvas = _stamp_on(canvas, panel, adj, stamp_text, strip_on)
        canvas = canvas.rotate(portrait_rotate, expand=True)
        assert canvas.size == (pw, ph), canvas.size
        return dither_pack(canvas, panel,
                           method=adj.get("dither", "floyd"),
                           strength=float(adj.get("strength", 1.0)))
    if reserve:
        # 帯 (v1.17天気 / v1.21メッセージボード): 変換では土台 (無地)
        # だけを用意する。内容は配信直前に帯の行範囲だけ差し替える
        # band_overlay (v1.24) が ON のときは土台を予約せず、写真を
        # 全面にする (帯は端末側で写真の端に重なって表示される)
        y0, y1 = weather_strip_rows(panel, adj)
        bg, _fg = weather_colors(adj)
        ImageDraw.Draw(canvas).rectangle([0, y0, pw - 1, y1 - 1], fill=bg)
    if has_stamp:
        # 撮影日・場所は帯と重ならない位置に描く
        canvas = _stamp_on(canvas, panel, adj, stamp_text, strip_on)
    return dither_pack(canvas, panel,
                       method=adj.get("dither", "floyd"),
                       strength=float(adj.get("strength", 1.0)))

ADJUST_KEYS = ("dither", "strength", "brightness", "contrast", "saturation", "gamma", "fit",
               "date_stamp", "date_pos", "date_size", "date_color",
               "date_outline_color", "date_outline", "auto",
               "auto_bright_offset", "auto_factor", "auto_use_dither",
               "auto_use_brightness", "auto_use_contrast",
               "auto_use_saturation", "auto_use_gamma",
               "date_place", "weather", "weather_pos", "weather_bg",
               "weather_lat", "weather_lon", "msg_board", "band_overlay",
               "band_height", "weather_style", "weather_styles",
               "weather_valid_hours")


def make_setting_key(adj: dict, fit: str, orientation: str, videos: str,
                     aspect: str, panels, portrait_rotate: int = -90,
                     dv_overrides: dict | None = None) -> str:
    """state キーの設定部分を組み立てる (bridge.main と調整WebUIの
    _setting_key で同じ文字列になるよう、ここを正とする)。
    手動モードでは adj 全体のハッシュが入るため、date_place や weather の
    切り替えもキーに反映される。自動モードではハッシュを使わない代わりに、
    場所・天気 (ON/OFF・帯位置・帯背景) のフラグを明示的に付ける。
    portrait_rotate は既定 (-90) のときは従来キーと同一になるよう付けず、
    それ以外の値のときだけ末尾に付け足す (v1.19)。
    band_overlay (v1.24) も同じ考え方で、手動モードでは OFF のとき
    ハッシュ対象から除き (従来キーと同一)、ON のときだけ含める。
    自動モードでは帯が使われる構成で ON のときだけ "o" を付ける。
    v1.32: 帯を使う構成 (weather または msg_board) かつ band_overlay
    OFF のときだけ末尾に "|c1" を付ける (帯を除いた領域への中央配置
    で変換結果が変わるため。帯なし・重ねる ON のキーは従来と一致)。
    dv_overrides (デバイス別設定の adj 系上書き、v1.32) は自動モード
    でのみ使い、上書きがある端末のキー末尾に "|dv" + 上書き dict の
    ハッシュ8字を付けて分離する (手動モードでは実効 adj のハッシュで
    自然に分かれるため付けない)。"""
    head = f"{fit}|{orientation}|{videos}|{aspect}|{'+'.join(panels)}"
    if portrait_rotate != -90:
        head += f"|r{portrait_rotate}"
    # v1.32: 帯あり・重ねない構成は変換結果が変わるため "|c1" で分離
    c1 = "|c1" if (adj.get("weather") or adj.get("msg_board")) \
        and not adj.get("band_overlay") else ""
    if adj.get("auto"):
        ov = ""
        if adj.get("date_place") or adj.get("weather") or adj.get("msg_board"):
            ov = f"|ov{1 if adj.get('date_place') else 0}"
            if adj.get("weather") or adj.get("msg_board"):
                # 帯の位置・背景は天気とメッセージボードで共有する。
                # メッセージボードのマスター ON は末尾の "m" で表す
                # (v1.21)。天気だけ ON の従来キーは変わらない
                ov += "1" + ("t" if adj.get("weather_pos") == "top" else "b")
                ov += "k" if adj.get("weather_bg") == "black" else "w"
                if adj.get("msg_board"):
                    ov += "m"
                if adj.get("band_overlay"):
                    # 帯を写真に重ねる (土台を予約しない) v1.24。
                    # 帯が使われる構成のときだけ付ける (帯なし構成の
                    # 従来キーは変えない)
                    ov += "o"
                # 帯サイズ (v1.30): 土台の高さが変わるため、帯が使わ
                # れる構成で既定 (100%) 以外のときだけ付ける
                try:
                    _bhp = int(adj.get("band_height", 100) or 100)
                except (TypeError, ValueError):
                    _bhp = 100
                if _bhp != 100:
                    ov += f"h{_bhp}"
            else:
                ov += "0"
        # 自動調整のユーザー調整 (加減・強さ・項目トグル) もキーに含める
        tun = auto_tuning(adj)
        bits = "".join("1" if tun["use"][k] else "0"
                       for k in AUTO_TOGGLE_KEYS)
        ov += f"|t{tun['offset']:+d}x{tun['factor']:.2f}b{bits}"
        key = f"{head}|auto{AUTO_VERSION}{ov}" + c1
        if dv_overrides:
            dvh = hashlib.md5(json.dumps(
                dv_overrides, sort_keys=True).encode()).hexdigest()[:8]
            key += f"|dv{dvh}"
        return key
    hashed = adj
    if not (adj.get("band_overlay")
            and (adj.get("weather") or adj.get("msg_board"))):
        # band_overlay が OFF (または未指定)、もしくは帯自体が使われ
        # ない構成のときはハッシュ対象から除き、v1.23 以前のキーと
        # 同一にする (v1.24)
        hashed = {k: v for k, v in adj.items() if k != "band_overlay"}
    # weather_style / weather_styles / weather_valid_hours (v1.30 /
    # v1.30.1) は写真の変換結果に影響しない (帯は端末側合成) ため、
    # 常にハッシュ対象から除く。
    # band_height は既定 (100) のときだけ除き、従来キーと同一にする
    hashed = {k: v for k, v in hashed.items()
              if k not in ("weather_style", "weather_styles",
                           "weather_valid_hours")}
    try:
        _bhp = int(hashed.get("band_height", 100) or 100)
    except (TypeError, ValueError):
        _bhp = 100
    if _bhp == 100:
        hashed = {k: v for k, v in hashed.items() if k != "band_height"}
    adj_hash = hashlib.md5(
        json.dumps(hashed, sort_keys=True).encode()).hexdigest()[:8]
    return f"{head}|adj{adj_hash}" + c1

def load_adjust_file(path: str | None, base: dict) -> dict:
    """調整JSON (WebUIが保存) を base に重ねる。無い/壊れている場合は base のまま。"""
    adj = dict(base)
    if path:
        # v1.35 (S5): .bak からの復旧つきで読む
        saved = load_json_file(path, None)
        if isinstance(saved, dict):
            for k in ADJUST_KEYS:
                if k in saved:
                    adj[k] = saved[k]
    return adj

def render_preview(data: bytes, panel: str = "gdep073e01") -> Image.Image:
    """bin -> 確認用PNG (パネル表示の再現)"""
    w, h = PANELS[panel]
    img = Image.new("RGB", (w, h))
    px = img.load()
    for i, b in enumerate(data):
        for sub, code in enumerate((b >> 4, b & 0xF)):
            pix = i * 2 + sub
            px[pix % w, pix // w] = CODE_TO_RGB.get(code, (255, 0, 255))
    return img

# ---------------- 送信 ----------------

def push_batch_to_esp32(esp32: str, datas: list[bytes], token: str = "",
                        names: list | None = None):
    """複数枚を1回の multipart POST で送る。
    ファーム側は「1リクエストで複数ファイル」の時は即描画せず保存だけ行う仕様なので、
    電子ペーパーを何度もリフレッシュせずにまとめて取り込める。
    names を渡すとそのファイル名で送る (v1.33、②: 撮影日時ベースの
    名前に統一)。無い分は従来のミリ秒名にする。"""
    url = esp32.rstrip("/") + "/upload"
    headers = {"X-API-Token": token} if token else {}
    base = int(time.time() * 1000)
    files = [("update", ((names[i] if names and i < len(names) and names[i]
                          else f"{base + i}.bin"),
                         d, "application/octet-stream"))
             for i, d in enumerate(datas)]
    r = requests.post(url, files=files, headers=headers, timeout=300)
    r.raise_for_status()
    return r.status_code

def _post_push_with_retry(url, files, headers, timeout):
    """端末の HTTPS プロキシ経由の multipart 送信は、端末側 WebServer の
    解釈待ちで断続的に 502 になることがある (v1.40.10 で実測: 同じ送信が
    数回に1回失敗する)。502/503/504 と接続エラーに限り、5秒おいて
    最大3回まで試す。送信先での保存はファイル名単位の上書きなので、
    再試行しても二重にはならない。"""
    last_exc = None
    for attempt in range(3):
        try:
            r = requests.post(url, files=files, headers=headers,
                              timeout=timeout)
            if r.status_code in (502, 503, 504) and attempt < 2:
                time.sleep(5)
                continue
            r.raise_for_status()
            return r.status_code
        except requests.ConnectionError as e:
            last_exc = e
            if attempt < 2:
                time.sleep(5)
    raise last_exc


def push_to_esp32(esp32: str, data: bytes, direct: bool = False, token: str = "",
                  name: str = ""):
    # IPv6は http://[2400:xxxx::xxxx] の形で渡す
    url = esp32.rstrip("/") + ("/api/draw" if direct else "/upload")
    if not name:
        name = f"{int(time.time()*1000)}.bin"
    headers = {"X-API-Token": token} if token else {}
    return _post_push_with_retry(
        url, {"update": (name, data, "application/octet-stream")},
        headers, 120)

# ---------------- 共有アルバム (非公式) ----------------
# 初期HTMLの AF_initDataCallback (ds:1) 構造:
#   data[1] = 1ページ目のアイテム (最大300件で打ち止め)
#   data[2] = 次ページカーソル (空なら終端)
#   data[3][0] = アルバムID, data[3][19] = 共有キー, data[3][21] = 総件数 (動画含む)
# 続きは batchexecute RPC "snAcKc" で取得する (Web UI自身が使う未公開プロトコル):
#   POST https://photos.google.com/_/PhotosUi/data/batchexecute?rpcids=snAcKc
#   f.req = [[["snAcKc", "[\"album-id\",\"page-token\",null,\"share-key\"]", null, "generic"]]]
#   レスポンスの wrb.fr エントリの文字列ペイロードを再デコードすると [null, items, cursor, meta]
# アイテム構造: [id, [url, width, height, ...], ..., metadata]
#   metadata (item[9]) にキー "76647426" があれば動画
MEDIA_RE = re.compile(
    r'\["(AF1Qip[A-Za-z0-9_\-]+)",\["(https://lh3\.googleusercontent\.com/pw/[^"]+)",(\d+),(\d+)'
)

def _extract_balanced(s: str, start: int):
    """s[start]=='[' から対応する ']' までを切り出す (文字列リテラル考慮)"""
    depth = 0; in_str = False; esc = False
    for i in range(start, len(s)):
        c = s[i]
        if in_str:
            if esc: esc = False
            elif c == "\\": esc = True
            elif c == '"': in_str = False
        else:
            if c == '"': in_str = True
            elif c == '[': depth += 1
            elif c == ']':
                depth -= 1
                if depth == 0:
                    return s[start:i + 1]
    return None

def _item_to_dict(it) -> dict | None:
    try:
        meta = it[9] if len(it) > 9 else {}
        ts_vals = [it[i] for i in (2, 5) if len(it) > i and isinstance(it[i], int)]
        return {
            "id": it[0], "url": it[1][0], "w": int(it[1][1]), "h": int(it[1][2]),
            "is_video": isinstance(meta, dict) and "76647426" in meta,
            "ts": max(ts_vals) if ts_vals else 0,  # 撮影/追加時刻 (ms) — 新しい順の判定用
        }
    except Exception:
        return None

def _fetch_next_page(session, album_id: str, cursor: str, share_key: str, share_url: str):
    payload = json.dumps([album_id, cursor, None, share_key], separators=(",", ":"))
    freq = [[["snAcKc", payload, None, "generic"]]]
    last_err = None
    for _ in range(2):  # タイムアウト等で1回だけリトライ
        try:
            r = session.post(
                "https://photos.google.com/_/PhotosUi/data/batchexecute?rpcids=snAcKc",
                data={"f.req": json.dumps(freq, separators=(",", ":"))},
                headers={"Referer": share_url}, timeout=(10, 90))
            r.raise_for_status()
            m = re.search(r'\["wrb\.fr","snAcKc",', r.text)
            if not m:
                raise ValueError("snAcKc entry not found in response")
            entry = json.loads(_extract_balanced(r.text, r.text.index("[", m.start())))
            return json.loads(entry[2])
        except Exception as e:
            last_err = e
    raise last_err

def fetch_shared_album(url: str) -> list[dict]:
    """共有アルバムの全件を取得する (初期HTML + batchexecute で全ページ)"""
    session = requests.Session()
    session.headers.update({"User-Agent": "Mozilla/5.0"})
    r = session.get(url, timeout=30)
    r.raise_for_status()
    html = r.text
    share_url = r.url

    # --- 1ページ目: ds:1 の data を構造ごとパース ---
    items, seen = [], set()
    album_id = share_key = cursor = None
    total_meta = None
    try:
        blocks = html.split("AF_initDataCallback(")
        ds1 = next(b for b in blocks[1:] if b.startswith("{key: 'ds:1'"))
        di = ds1.index("data:") + len("data:")
        data = json.loads(_extract_balanced(ds1, ds1.index("[", di)))
        for it in data[1]:
            d = _item_to_dict(it)
            if d and d["id"] not in seen:
                seen.add(d["id"]); items.append(d)
        cursor = data[2] if len(data) > 2 else None
        meta = data[3]
        album_id, share_key = meta[0], meta[19]
        total_meta = meta[21] if len(meta) > 21 else None
        print(f"album total (meta): {total_meta}, page 1: {len(items)} items")
    except Exception as e:
        # フォールバック: 従来の正規表現抽出 (1ページ目のみ・動画判定は近似)
        print(f"ds:1 parse failed ({e}); falling back to regex (first page only)")
        matches = list(MEDIA_RE.finditer(html))
        for i, m in enumerate(matches):
            if m.group(1) in seen:
                continue
            seen.add(m.group(1))
            seg_end = matches[i + 1].start() if i + 1 < len(matches) else len(html)
            items.append({"id": m.group(1), "url": m.group(2),
                          "w": int(m.group(3)), "h": int(m.group(4)),
                          "is_video": "76647426" in html[m.start():seg_end], "ts": 0})
        return items

    # --- 2ページ目以降: カーソルが尽きるまで ---
    page = 1
    while cursor:
        inner = _fetch_next_page(session, album_id, cursor, share_key, share_url)
        page += 1
        new_items = inner[1] if len(inner) > 1 else []
        added = 0
        for it in new_items:
            d = _item_to_dict(it)
            if d and d["id"] not in seen:
                seen.add(d["id"]); items.append(d); added += 1
        next_cursor = inner[2] if len(inner) > 2 and isinstance(inner[2], str) else None
        print(f"page {page}: +{added} items (total {len(items)})")
        if next_cursor == cursor:
            print("warning: cursor repeated; stopping pagination")
            break
        cursor = next_cursor
    if total_meta and len(items) != total_meta:
        print(f"note: fetched {len(items)} of meta total {total_meta} "
              f"(gap {total_meta - len(items)}: counted by Google but not delivered to link viewers)")
    return items

def video_frame_from_file(path: Path) -> Image.Image | None:
    """フォルダ内の動画ファイルから ffmpeg で1秒地点のフレームを取る (無ければ None)"""
    try:
        r = subprocess.run(
            ["ffmpeg", "-v", "error", "-ss", "1", "-i", str(path),
             "-frames:v", "1", "-f", "image2pipe", "-vcodec", "png", "-"],
            capture_output=True, timeout=60)
        if r.returncode == 0 and r.stdout:
            return Image.open(BytesIO(r.stdout))
    except Exception:
        pass
    return None

# ---------------- main ----------------

def burst_filter(cands: list, window_sec: int):
    """連射の除外: 撮影時刻順に見て、最後に「残した」写真から window_sec 秒
    以内の候補を落とす (連射は1枚だけ残す)。cands は
    (key, kind, ref, ts_ms, ...) のリスト。ts<=0 (時刻不明) は判定できない
    ので常に残す。戻り値: (残した候補, 除外数)。"""
    if window_sec <= 0:
        return cands, 0
    win_ms = window_sec * 1000
    last_kept = None
    drop = set()
    for c in sorted((c for c in cands if c[3] and c[3] > 0), key=lambda c: c[3]):
        if last_kept is not None and c[3] - last_kept <= win_ms:
            drop.add(c[0])
        else:
            last_kept = c[3]
    if not drop:
        return cands, 0
    return [c for c in cands if c[0] not in drop], len(drop)


def load_state(path: Path) -> set:
    # v1.35 (S5): 本体が壊れていたら .bak から復旧する
    d = load_json_file(path, None)
    return set(d) if isinstance(d, list) else set()

def save_state(path: Path, s: set):
    # v1.35 (S5): 原子書き込み + 直前の正常な内容を .bak に残す
    atomic_write_text(path, json.dumps(sorted(s)), backup=True)

def peer_base_key(key: str) -> str:
    """state キーから端末プレフィックス (esp32エントリ + '||') を除いた
    基本キー (写真ID|設定キー) を返す。サーバー間連携 (v1.13) では
    配信方式の違いを吸収するため基本キーでキーをやり取りする。"""
    key = str(key)
    return key.split("||", 1)[1] if "||" in key else key


# ---- 通信履歴 (v1.44) ----
# 端末との通信イベント (ハートビート受信・Push・プル取得/ack・連携操作)
# をデータフォルダの comms.json に端末キー単位で記録する。調整WebUIの
# /history 画面が表示する。書き込みはベストエフォート (失敗しても本処理
# は止めない)。1端末あたり最新 COMMS_MAX_PER_DEVICE 件だけを保持する。
COMMS_NAME = "comms.json"
COMMS_MAX_PER_DEVICE = 200
_comms_lock = threading.Lock()


def comms_load(data_dir) -> dict:
    d = load_json_file(Path(data_dir) / COMMS_NAME, None)
    if not isinstance(d, dict):
        return {}
    return {str(k): [e for e in v if isinstance(e, dict)]
            for k, v in d.items() if isinstance(v, list)}


def comms_forget(data_dir, keys) -> int:
    """通信履歴から指定キー (端末の別名キー群) の記録を消し、消えた
    キー数を返す (v1.50、デバイスの把握記録の削除用)。"""
    keys = {str(k) for k in (keys or ()) if str(k)}
    if not keys:
        return 0
    with _comms_lock:
        d = comms_load(data_dir)
        n = 0
        for k in list(d):
            if k in keys:
                del d[k]
                n += 1
        if n:
            atomic_write_text(Path(data_dir) / COMMS_NAME,
                              json.dumps(d, ensure_ascii=False))
        return n


def comms_record(data_dir, device, kind, ok=True, detail=""):
    device = str(device or "unknown")[:80]
    ev = {"ts": time.time(), "kind": str(kind)[:32],
          "ok": bool(ok), "detail": str(detail)[:200]}
    try:
        with _comms_lock:
            d = comms_load(data_dir)
            lst = d.setdefault(device, [])
            lst.append(ev)
            del lst[:-COMMS_MAX_PER_DEVICE]
            atomic_write_text(Path(data_dir) / COMMS_NAME,
                              json.dumps(d, ensure_ascii=False))
    except Exception:
        pass


# ---- 運用設定 (v1.16、調整WebUIの「運用設定」) ----
# アドオン構成 (Supervisor管理) はWebUIから変更できないため、よく変える
# 項目だけをデータフォルダの ops_settings.json に置き、bridge が毎サイクル
# 読み直して CLI引数/env の値より優先する。範囲・選択肢はアドオン
# config.yaml の schema に合わせる。未設定 (キー自体が無い) 項目は従来値。
# v1.19: aspect / fit / orientation / portrait_rotate (変換系) と
# alert_after_failures / alert_notify_service (失敗通知) を追加。変換系は
# setting_key に含まれるため、変更すると再変換・再送される。alert 系は
# bridge 本体ではなくランナー (run_addon / run_standalone) の監視ループが
# 同じ ops_settings.json を読み直して判定に反映する。
OPS_INT_RANGES = {"interval_minutes": (5, 10080), "limit_per_cycle": (1, 49),
                  "newest_per_cycle": (0, 20), "random_per_cycle": (0, 20),
                  "burst_window_sec": (0, 3600), "portrait_rotate": (-90, 90),
                  "alert_after_failures": (0, 20),
                  # v1.57: 未配信スプールの総量上限 (ファイル数、0=無制限)
                  "spool_limit": (0, 10000)}
OPS_CHOICES = {"mode": ("new", "mix"),
               "delivery_mode": ("push", "pull", "both"),
               "aspect": ("all", "portrait", "landscape"),
               "fit": ("blur", "fit", "crop"),
               "orientation": ("landscape", "portrait")}
OPS_STRINGS = {"alert_notify_service": 200}
OPS_KEYS = (tuple(OPS_INT_RANGES) + tuple(OPS_CHOICES)
            + tuple(OPS_STRINGS) + ("panels",))


def sanitize_ops(values) -> dict:
    """運用設定の dict を検証して正規化する。不正なキー・値は落とす
    (保存時の検証にも使うため、例外は出さない)。"""
    out = {}
    if not isinstance(values, dict):
        return out
    for k, (lo, hi) in OPS_INT_RANGES.items():
        if k in values:
            try:
                out[k] = min(hi, max(lo, int(values[k])))
            except (TypeError, ValueError):
                pass
    for k, choices in OPS_CHOICES.items():
        if values.get(k) in choices:
            out[k] = values[k]
    for k, maxlen in OPS_STRINGS.items():
        if isinstance(values.get(k), str):
            out[k] = values[k].strip()[:maxlen]
    if "panels" in values:
        v = values["panels"]
        if isinstance(v, str):
            v = re.split(r"[,\n]", v)
        if isinstance(v, (list, tuple)):
            chosen = [p for p in PANELS if p in v]
            if chosen:
                out["panels"] = chosen
    return out


def load_ops_settings(path) -> dict:
    """ops_settings.json を読み、検証済みの dict を返す。読めなければ {}。"""
    try:
        return sanitize_ops(load_json_file(path, {}))
    except Exception:
        return {}


# ---- デバイス別アルバム (v1.17、調整WebUIの「デバイス別アルバム」) ----
# データ置き場の device_albums.json に、Push 送信先の esp32エントリ文字列
# (例 "http://192.168.1.50" や "http://...|gdeb0709e01") をキーとして、
# その端末専用のアルバム (共有URL / フォルダパスを混在可) を記録する。
# bridge は毎サイクル読み直し、指定のある端末にはそのアルバムの写真だけ
# を送る。未指定の端末と pull は既定のアルバムを使う。
DEVICE_ALBUMS_NAME = "device_albums.json"


def sanitize_device_albums(values) -> dict:
    """デバイス別アルバムの dict を検証して正規化する。値は文字列
    (カンマ/改行区切り) でもリストでもよい。空の指定は落とす。"""
    out = {}
    if not isinstance(values, dict):
        return out
    for k, v in values.items():
        key = str(k).strip()
        if not key:
            continue
        if isinstance(v, str):
            v = re.split(r"[,\n]", v)
        if isinstance(v, (list, tuple)):
            srcs = [str(s).strip() for s in v if str(s).strip()]
            if srcs:
                out[key] = srcs
    return out


def load_device_albums(path) -> dict:
    """device_albums.json を読み、検証済みの dict を返す。読めなければ {}。"""
    try:
        return sanitize_device_albums(load_json_file(path, {}))
    except Exception:
        return {}


ALBUM_CACHE_NAME = "album_cache.json"


def _album_cache_ttl_sec() -> float:
    """一覧キャッシュの有効期間 (環境変数 ALBUM_CACHE_HOURS、既定12h)。"""
    try:
        return max(0.0, float(os.environ.get("ALBUM_CACHE_HOURS", "12"))) \
            * 3600.0
    except Exception:
        return 12 * 3600.0


def fetch_album_items_cached(urls, cache_dir):
    """共有アルバム一覧をキャッシュ付きで取得する (v1.40.3)。

    一覧取得は全ページ走査で重い (約3,700件) ため、取得結果
    (id/url/ts 等) を album_cache.json に保存し、TTL 内は再取得
    しない。実画像のダウンロードはキャッシュ内の URL で行える。
    戻り値: (items, source) — source は fetch / cache / cache-stale。
    取得が全滅しキャッシュも無い場合は RuntimeError (従来どおり
    呼び出し側がサイクルを中止する)。取得全滅でもキャッシュが
    あれば古い一覧で継続する。
    """
    cache_path = Path(cache_dir) / ALBUM_CACHE_NAME
    cached = None
    try:
        data = json.loads(read_text_with_fallback(cache_path))
        if data.get("urls") == list(urls) and data.get("items"):
            cached = data
    except Exception:
        cached = None
    ttl = _album_cache_ttl_sec()
    if cached and ttl > 0 and \
            time.time() - float(cached.get("fetched_at", 0)) < ttl:
        return cached["items"], "cache"
    items, seen_ids, errors = [], set(), 0
    for u in urls:
        try:
            for it in fetch_shared_album(u):
                if it["id"] in seen_ids:
                    continue
                seen_ids.add(it["id"])
                items.append(it)
        except Exception as e:
            errors += 1
            print(f"  album fetch FAILED ({u[:60]}...): {e}",
                  file=sys.stderr)
    if errors and errors == len(urls):
        if cached:
            print("  album fetch failed; using stale cache "
                  f"({len(cached['items'])} items)", file=sys.stderr)
            return cached["items"], "cache-stale"
        raise RuntimeError("all album fetches failed")
    try:
        atomic_write_text(cache_path, json.dumps(
            {"fetched_at": int(time.time()), "urls": list(urls),
             "items": items}, ensure_ascii=False))
    except Exception as e:
        print(f"  album cache save failed: {e}", file=sys.stderr)
    return items, "fetch"


def device_album_items(sources) -> list:
    """アルバムソース (共有URL / フォルダパスを混在可) から候補アイテムを
    集める。戻り値: [(photo_id, kind, ref, ts_ms, w, h, is_video), ...]
    (photo_id で重複排除)。kind は main の load_image と同じ規則:
    image / video_poster (共有アルバムの動画) / video_file (フォルダの動画)。"""
    items, seen = [], set()
    for src in sources or []:
        src = str(src).strip()
        if not src:
            continue
        if src.startswith("http://") or src.startswith("https://"):
            for it in fetch_shared_album(src):
                if it["id"] in seen:
                    continue
                seen.add(it["id"])
                kind = "video_poster" if it["is_video"] else "image"
                items.append((it["id"], kind, it["url"], it.get("ts", 0),
                              it.get("w"), it.get("h"), it["is_video"]))
        elif Path(src).is_dir():
            for p in sorted(Path(src).glob("*")):
                suf = p.suffix.lower()
                if suf in (".jpg", ".jpeg", ".png", ".webp", ".bmp"):
                    pid = hashlib.md5(p.read_bytes()).hexdigest()
                    if pid in seen:
                        continue
                    seen.add(pid)
                    try:
                        with Image.open(p) as _im:
                            _w, _h = _im.size
                            _ts = exif_ts_ms(_im)
                    except Exception:
                        _w = _h = None
                        _ts = 0
                    items.append((pid, "image", str(p),
                                  _ts or int(p.stat().st_mtime * 1000),
                                  _w, _h, False))
                elif suf in (".mp4", ".mov", ".m4v", ".webm"):
                    pid = hashlib.md5(p.read_bytes()).hexdigest()
                    if pid in seen:
                        continue
                    seen.add(pid)
                    items.append((pid, "video_file", str(p),
                                  int(p.stat().st_mtime * 1000),
                                  None, None, True))
        else:
            print(f"  device album: ソースを解釈できません: {src[:80]}",
                  file=sys.stderr)
    return items


# =====================================================================
# GAS ミラー (v1.56): スプールを Google Apps Script のフィード面
# (Drive フォルダ) へ複製し、GAS 経由の Pull を主系にできるように
# する。ランナーが gas_mirror_loop をスレッドで回し、tick が毎分、
# (1) GAS の acks_pending を回収してフィード ack と同じ意味論で
# 適用し (期待台数がそろったらスプールから削除)、(2) スプールの
# .bin 集合と favorites.txt を GAS 側フォルダへ一致させる。
# 有効化は環境変数 GAS_MIRROR=1 + GAS_FEED_URL (ウェブアプリの
# /exec URL) + GAS_ADMIN_SECRET (GAS の gasAdminInit が発行する
# 合言葉)。有効化は配信サーバー 1 台だけにすること (複数台が書くと
# フォルダを取り合う)。待機系でもスプールは連携ミラーで保たれる
# ため役割に関係なく回すが、運用設定の delivery_mode が push のみ
# の間は写真の一致を止める (スプールが配信対象でないため)。
# =====================================================================

GAS_ACK_STATE_NAME = "gas_ack_state.json"
GAS_CONTACT_NAME = "gas_feed_contact.json"
GAS_STATUS_NAME = "gas_status.json"
_GAS_DV_RE = re.compile(r"_dv([0-9a-f]{6})\.bin$")


def spool_bin_count(out_dir) -> int:
    """スプールにある未配信 .bin の総数 (実体 + メモリ保持分)。
    v1.57 の変換上限 (spool_limit) の判定に使う。"""
    names = set()
    try:
        for f in Path(out_dir).iterdir():
            if f.is_file() and _SPOOL_BIN_RE.search(f.name):
                names.add(f.name)
    except OSError:
        pass
    for name, _size, _mt in mem_blobs_under(out_dir):
        if _SPOOL_BIN_RE.search(name):
            names.add(name)
    return len(names)


def _gas_config():
    """GAS ミラーの設定 (環境変数)。未設定なら None。"""
    if os.environ.get("GAS_MIRROR", "").strip() not in ("1", "true", "on"):
        return None
    url = os.environ.get("GAS_FEED_URL", "").strip()
    secret = os.environ.get("GAS_ADMIN_SECRET", "").strip()
    if not url or not secret:
        return None
    return url.rstrip("/"), secret


def _gas_env_int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, "") or default)
    except ValueError:
        return default


def _gas_admin(url, secret, action, timeout=120, **kw):
    """GAS の管理ルートを呼ぶ。失敗時は None (次回 tick で再試行)。"""
    payload = {"secret": secret, "action": action}
    payload.update(kw)
    try:
        r = requests.post(url + "?epd=admin", json=payload,
                          timeout=timeout)
    except Exception as e:
        print(f"  gas: admin {action} 送信失敗: {e}", file=sys.stderr)
        return None
    if r.status_code != 200:
        print(f"  gas: admin {action} が HTTP {r.status_code} でした",
              file=sys.stderr)
        return None
    try:
        j = r.json()
    except Exception:
        print(f"  gas: admin {action} の応答が JSON ではありません",
              file=sys.stderr)
        return None
    if not j.get("ok"):
        print(f"  gas: admin {action} が拒否されました: "
              f"{j.get('error')}", file=sys.stderr)
        return None
    return j


def _gas_save_json(path, obj) -> None:
    tmp = Path(str(path) + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def _gas_note_contact(data_dir: Path, last_activity_ms) -> None:
    """GAS 側の最終アクセス (端末の生存) をファイルに残す。ランナー
    の死活監視が、フィードへの直アクセスと併せて参照する。"""
    try:
        ts = float(last_activity_ms or 0) / 1000.0
    except (TypeError, ValueError):
        return
    if ts <= 0:
        return
    path = data_dir / GAS_CONTACT_NAME
    try:
        cur = load_json_file(path, {}) or {}
        if float(cur.get("ts") or 0) >= ts:
            return
    except Exception:
        pass
    try:
        _gas_save_json(path, {"ts": ts})
    except Exception:
        pass


def _gas_favorites_body(data_dir: Path) -> bytes:
    """GAS の favorites.txt 本文。ランナーの /feed/favorites.txt と
    同じ生成規則 (favorites.json + 旧名の読み替え)。"""
    fav_path = data_dir / "favorites.json"
    try:
        names = json.loads(read_text_with_fallback(fav_path))
        names = [str(n) for n in names if isinstance(n, str)]
    except Exception:
        names = []
    index = load_photo_index(data_dir / PHOTO_INDEX_NAME)
    if index:
        names = remap_favorite_names(names, index)
    lines = sorted(n for n in names
                   if n.endswith(".bin") and "/" not in n
                   and "\\" not in n)
    return ("\n".join(lines) + ("\n" if lines else "")).encode()


def _gas_tag_map(data_dir: Path) -> dict:
    """dv タグ (6字) -> device_id。ハートビート記録から引く。"""
    m = {}
    try:
        hbs = load_heartbeats(data_dir / HEARTBEATS_NAME)
        for ent in (hbs or {}).values():
            did = str(((ent or {}).get("data") or {}).get("device_id")
                      or "")
            if did:
                m[device_variant_suffix(did)] = did
    except Exception:
        pass
    return m


def _gas_apply_acks(data_dir: Path, spool_dir: Path, acks) -> None:
    """GAS から回収した ack をフィード ack と同じ意味論で適用する。
    変種ファイルは期待 1 台、汎用ファイルは環境変数
    PULL_EXPECTED_DEVICES(_GDEB) (既定 1)。そろったらスプールの
    実体とプレビューを消し、通信履歴に pull_ack を残す。"""
    if not acks:
        return
    state_path = data_dir / GAS_ACK_STATE_NAME
    state = load_json_file(state_path, {}) or {}
    if not isinstance(state, dict):
        state = {}
    tag_map = _gas_tag_map(data_dir)
    changed = False
    for a in acks:
        if not isinstance(a, dict):
            continue
        name = str(a.get("n") or "")
        if not name or "/" in name or "\\" in name \
                or not _SPOOL_BIN_RE.search(name):
            continue
        scope = str(a.get("s") or "")
        m = _GAS_DV_RE.search(name)
        dev = ""
        if m:
            dev = tag_map.get(m.group(1), "")
        if not dev and scope:
            dev = tag_map.get(scope, "")
        if not dev:
            dev = "unknown"
        if m:
            expected = 1
        elif name.endswith("_gdeb.bin"):
            expected = _gas_env_int("PULL_EXPECTED_DEVICES_GDEB", 1)
        else:
            expected = _gas_env_int("PULL_EXPECTED_DEVICES", 1)
        got = state.setdefault(name, [])
        if dev not in got:
            got.append(dev)
        if len(got) < expected:
            changed = True
            print(f"  gas: ack {name} from {dev} "
                  f"({len(got)}/{expected})")
            continue
        state.pop(name, None)
        changed = True
        target = spool_dir / name
        mem_blob_drop(target)
        try:
            target.unlink()
        except OSError:
            pass
        preview = spool_dir / (name[:-4] + "_preview.png")
        try:
            if preview.is_file():
                preview.unlink()
        except OSError:
            pass
        comms_record(data_dir, dev, "pull_ack", True, name)
        print(f"  gas: ack {name} (removed)")
    if changed:
        try:
            _gas_save_json(state_path, state)
        except Exception as e:
            print(f"  gas: ack 状態の保存に失敗: {e}", file=sys.stderr)


def _gas_desired(spool_dir: Path) -> dict:
    """ミラー対象 (名前 -> パス)。ディスクのスプール実体とメモリ
    保持分 (mem_blobs) の和集合。メモリ分のパスも同じ場所を指す
    (実体の読み出しは fetch_bytes_with_fallback が面倒を見る)。"""
    desired = {}
    if spool_dir is None:
        return desired
    try:
        for f in spool_dir.iterdir():
            if f.is_file() and _SPOOL_BIN_RE.search(f.name):
                desired[f.name] = f
    except OSError:
        pass
    for name, _size, _mt in mem_blobs_under(spool_dir):
        if _SPOOL_BIN_RE.search(name):
            desired.setdefault(name, spool_dir / name)
    return desired


def _gas_owner_scope() -> str:
    """GAS_MIRROR_OWNER: all=従来どおり全件 (既定) / dv=変種版
    (_dv付き) だけを担当し、標準版と favorites.txt には触れない。
    HA (all) と Hoody (dv) のように複数サーバーが同じ GAS フォルダを
    ミラーしても、互いの担当分を消し合わないための分担 (v1.78)。
    exclude-dv<タグ>=その端末の変種版以外すべて (v1.82)。
    dv<タグ> / exclude-dv<タグ> ともカンマ区切りで複数タグ可 (v1.82.1)。"""
    v = os.environ.get("GAS_MIRROR_OWNER", "").strip().lower()
    if v in ("all", "dv"):
        return v
    # dv<タグ>[,dv<タグ>...] / exclude-dv<タグ>[,dv<タグ>...]
    # exclude- はその端末群の変種版以外すべてを担当。HA (all) が自分の
    # スプールに無い他サーバー担当の変種版を消す競合回避 (v1.82)。
    body = v[len("exclude-"):] if v.startswith("exclude-") else v
    tags = [t.strip() for t in body.split(",")]
    if tags and all(len(t) == 8 and t.startswith("dv")
                    and all(c in "0123456789abcdef" for c in t[2:])
                    for t in tags):
        return ("exclude-" if v.startswith("exclude-") else "") + ",".join(tags)
    return "all"


def _gas_in_scope(name: str, scope: str) -> bool:
    # dv<タグ> はその端末の変種版だけ (他端末の変種版を消さない)。
    # 素の dv は全変種版 (単一発行者時代の互換)。
    # カンマ区切りの複数タグにも対応 (v1.82.1)。
    if scope.startswith("exclude-"):
        return not any(name.endswith("_" + t + ".bin")
                       for t in scope[len("exclude-"):].split(","))
    if scope.startswith("dv") and scope != "dv":
        return any(name.endswith("_" + t + ".bin") for t in scope.split(","))
    if scope == "dv":
        return "_dv" in name
    return True


GAS_PUT_MAX_PER_TICK = 30  # v1.57 (A): 1 tick の put 上限


def _gas_write_status(data_dir: Path, **fields) -> None:
    """ミラーの状態を gas_status.json に残す (v1.57、B/C)。
    管理画面の表示と失敗通知が参照する。fail_since は失敗が
    続く間は保持し、成功で消す。"""
    path = data_dir / GAS_STATUS_NAME
    prev = load_json_file(path, {}) or {}
    if not isinstance(prev, dict):
        prev = {}
    st = dict(prev)
    st.update(fields)
    st["ts"] = time.time()
    if st.get("ok"):
        st["fail_since"] = None
        st["error"] = ""
    elif not prev.get("fail_since"):
        st["fail_since"] = st["ts"]
    else:
        st["fail_since"] = prev["fail_since"]
    try:
        _gas_save_json(path, st)
    except Exception:
        pass


def gas_mirror_tick(data_dir: Path, spool_dir, ops_path=None) -> None:
    cfg = _gas_config()
    if cfg is None or spool_dir is None:
        return
    url, secret = cfg
    lst = _gas_admin(url, secret, "list", timeout=240)  # v1.73.0: 一覧だけ余裕を持たせる
    if lst is None:
        _gas_write_status(data_dir, ok=False,
                          error="GAS に到達できないか合言葉が違います")
        return
    _gas_note_contact(data_dir, lst.get("last_activity"))
    remote = {}
    for f in lst.get("files") or []:
        if isinstance(f, dict) and f.get("name"):
            remote[str(f["name"])] = f

    # ack は写真の一致より先に適用する (配信済みを消してから差分を
    # 取ると、消えた分の再アップロードが起きない)。
    acks_n = 0
    res = _gas_admin(url, secret, "acks")
    if res is not None:
        _gas_note_contact(data_dir, res.get("last_activity"))
        pending = res.get("acks") or []
        acks_n = len(pending)
        _gas_apply_acks(data_dir, spool_dir, pending)

    remote_bins = [n for n in remote if _SPOOL_BIN_RE.search(n)]
    status = {"ok": True, "remote_bins": len(remote_bins),
              "remote_files": len(remote), "acks_drained": acks_n,
              "activity": lst.get("activity") or {},
              "last_activity": lst.get("last_activity") or 0,
              "puts": 0, "deletes": 0, "puts_pending": 0}

    ops = load_ops_settings(ops_path) if ops_path else {}
    if ops.get("delivery_mode") == "push":
        # Pull を使わない構成では写真を一致させない
        _gas_write_status(data_dir, **status)
        _gas_comms_summary(data_dir, status)
        return

    scope = _gas_owner_scope()
    desired = {n: p for n, p in _gas_desired(spool_dir).items()
               if _gas_in_scope(n, scope)}
    remote_bins = [n for n in remote_bins if _gas_in_scope(n, scope)]

    # v1.57 (A): 削除は put より先に行う (大量の put が残って
    # いても、配信済みの削除が後ろに並ばないように)。
    # 削除は「対象が 1 件以上ある」ときだけ行う (スプールパスの
    # 誤設定でフォルダを空にする事故を防ぐ)。
    if desired or not remote_bins:
        for name in remote_bins:
            if name not in desired:
                if _gas_admin(url, secret, "delete", name=name):
                    status["deletes"] += 1
                    status.setdefault("first_del", name)
                    print(f"  gas: delete {name}")

    fav = _gas_favorites_body(data_dir) if scope == "all" else None
    r = remote.get("favorites.txt")
    if fav is not None and (not r or str(r.get("md5") or "") != hashlib.md5(fav).hexdigest()):
        if _gas_admin(url, secret, "put", name="favorites.txt",
                      data_b64=base64.b64encode(fav).decode("ascii")):
            print("  gas: put favorites.txt")

    # put は 1 tick あたり上限まで (残りは次の tick で続きを送る)。
    todo = []
    for name in sorted(desired):
        r = remote.get(name)
        data = fetch_bytes_with_fallback(desired[name])
        if data is None:
            continue
        md5 = hashlib.md5(data).hexdigest()
        if r and str(r.get("md5") or "") == md5:
            continue
        todo.append((name, data))
    status["puts_pending"] = max(0, len(todo) - GAS_PUT_MAX_PER_TICK)
    for name, data in todo[:GAS_PUT_MAX_PER_TICK]:
        if _gas_admin(url, secret, "put", name=name,
                      data_b64=base64.b64encode(data).decode("ascii")):
            status["puts"] += 1
            status.setdefault("first_put", name)
            print(f"  gas: put {name} ({len(data)} bytes)")
    # v1.81.0: 端末別帯設定 (位置・向き・回転・地点) を GAS の
    # wxconfig へ同期する。変わったときだけ GAS 側で保存される。
    try:
        devs = {}
        ds = load_json_file(data_dir / "device_settings.json", {}) or {}
        dw = load_device_weather(data_dir / DEVICE_WEATHER_NAME)
        for name, entry in (ds.items() if isinstance(ds, dict) else []):
            if not isinstance(entry, dict):
                continue
            d = {}
            if entry.get("weather_pos") in ("top", "bottom"):
                d["pos"] = entry["weather_pos"]
            if entry.get("orientation") in ("portrait", "landscape"):
                d["orientation"] = entry["orientation"]
            if entry.get("rotate") in (-90, 90, "-90", "90"):
                d["rotate"] = int(entry["rotate"])
            if entry.get("band_layout") in ("standard", "large_top"):
                d["band_layout"] = entry["band_layout"]
            w = dw.get(name) if isinstance(dw, dict) else None
            if isinstance(w, dict):
                for k in ("lat", "lon", "label"):
                    if w.get(k) is not None:
                        d[k] = w[k]
            if d:
                devs[str(name)] = d
        if devs:
            _gas_admin(url, secret, "wx_sync", devices=devs)
    except Exception as e:
        print(f"  gas: wx_sync error: {e}")
    _gas_write_status(data_dir, **status)
    _gas_comms_summary(data_dir, status)


def _gas_comms_summary(data_dir: Path, status: dict) -> None:
    """GAS ミラーの 1 tick 分の動きを通信履歴へまとめて記録する
    (v1.62)。1 件ずつ記録すると大量同期で履歴が埋まるため、
    種別ごとに 1 行のまとめにする。記録先は擬似デバイス "GAS"。"""
    try:
        puts = int(status.get("puts") or 0)
        if puts:
            d = f"{puts}件 (例: {status.get('first_put') or ''})"
            if status.get("puts_pending"):
                d += f" / 残り {status['puts_pending']} 件"
            comms_record(data_dir, "GAS", "gas_put", True, d)
        dels = int(status.get("deletes") or 0)
        if dels:
            comms_record(data_dir, "GAS", "gas_del", True,
                         f"{dels}件 (例: {status.get('first_del') or ''})")
        acks = int(status.get("acks_drained") or 0)
        if acks:
            comms_record(data_dir, "GAS", "gas", True,
                         f"ack {acks} 件を取り込み")
    except Exception:
        pass


def gas_mirror_loop(data_dir: Path, spool_dir, ops_path=None) -> None:
    """ランナーがスレッドで回す常駐ループ (60 秒間隔)。"""
    noted = False
    notified_for = None  # 通知済みの fail_since (v1.57、C)
    prev_ok = None  # 履歴記録用: 前回見た ok (v1.62)
    while True:
        try:
            if _gas_config() is not None and not noted:
                print("[gas] GAS ミラーを有効化しました", flush=True)
                noted = True
            gas_mirror_tick(data_dir, spool_dir, ops_path)
        except Exception as e:
            print(f"[gas] tick error: {e}", flush=True)
            try:
                _gas_write_status(data_dir, ok=False, error=str(e))
            except Exception:
                pass
        # v1.57 (C): 30 分以上連続で失敗したら Webhook へ 1 回通知
        # し、復旧時にも 1 回知らせる (通知先未設定なら無害に失敗)。
        try:
            st = load_json_file(data_dir / GAS_STATUS_NAME, {}) or {}
            # v1.62: 失敗の始まりと復旧を通信履歴へも残す (状態が
            # 変わったときだけ。失敗中の毎分記録はしない)
            ok_now = st.get("ok")
            if ok_now is False and prev_ok is not False:
                comms_record(data_dir, "GAS", "gas", False,
                             str(st.get("error")
                                 or "GAS に到達できません"))
            elif ok_now is True and prev_ok is False:
                comms_record(data_dir, "GAS", "gas", True, "復旧しました")
            if ok_now is not None:
                prev_ok = ok_now
            if st.get("ok"):
                if notified_for is not None:
                    discord_notify(
                        "", "【EPD】GASミラーが復旧しました。"
                        "写真の GAS 配信を再開しています。")
                    notified_for = None
            else:
                fs = st.get("fail_since")
                if (fs and time.time() - float(fs) >= 1800
                        and notified_for != fs):
                    mins = int((time.time() - float(fs)) // 60)
                    discord_notify(
                        "", f"【EPD】GASミラーが {mins} 分以上失敗して"
                        "います。GAS 側の写真配信が止まっています"
                        f"（{st.get('error') or '到達不可'}）。"
                        "合言葉と GAS のデプロイ状態を確認してください。")
                    notified_for = fs
        except Exception:
            pass
        time.sleep(60)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", choices=["shared", "folder"], required=True)
    ap.add_argument("--url", action="append", help="共有アルバムURL (source=shared)。複数指定可 (カンマ/改行区切りも可)")
    ap.add_argument("--folder", help="写真フォルダ (source=folder)")
    ap.add_argument("--esp32", action="append", help="送信先ESP32。複数指定可 (カンマ/改行区切りも可)。例: http://192.168.1.50 (--out-dir時は省略可)")
    ap.add_argument("--direct", action="store_true", help="/api/draw へ直接描画 (保存しない)")
    ap.add_argument("--interval", type=int, default=0, help="秒。0=1回だけ, >0=繰り返しポーリング")
    ap.add_argument("--state", default="seen.json")
    ap.add_argument("--peer-url", default="",
                    help="連携先サーバーの調整WebUI URL (v1.13、二重送信防止)。"
                         "設定するとサイクル開始時に相手の配信済みキーを取得して"
                         "取り込み、自分の配信済みキーを相手へ送る。未設定なら"
                         "state と同じ場所の peer_seen.json (相手が送ってきた"
                         "キー) だけを取り込む")
    ap.add_argument("--peer-token", default="",
                    help="連携先の認証トークン (X-API-Token)。"
                         "未設定なら --token と同じ値を使う")
    ap.add_argument("--peer-auth-header", default="",
                    help="連携先への呼び出しに追加するヘッダ (\"Name: Value\"。"
                         "HA Ingress 経由の認証用、v1.40.12)")
    ap.add_argument("--delivery-role-file", default="",
                    help="役割ファイル (JSON) のパス (v1.42)。中身が "
                         "{\"role\": \"standby\"} の間は配信サイクルを休止する "
                         "(主系/待機系のフェイルオーバー用)")
    ap.add_argument("--limit", type=int, default=20, help="1回で処理する最大枚数 (既定20)")
    ap.add_argument("--spool-limit", type=int, default=0,
                    help="未配信スプールの上限 (ファイル数、0=無制限。運用設定 spool_limit が優先)")
    ap.add_argument("--out-dir", help="ESP32へ送らず .bin とプレビューPNGを保存する (動作確認用)")
    ap.add_argument("--token", default="", help="ファーム側トークン (X-API-Token)")
    ap.add_argument("--batch", action="store_true",
                    help="複数枚を1回のアップロードでまとめて送る (保存のみ・即描画しない。--direct/--out-dir 時は無効)")
    ap.add_argument("--fit", choices=["blur", "fit", "crop"], default="blur",
                    help="写真の当て方 (既定 blur=ぼかし背景で全体表示)")
    ap.add_argument("--orientation", choices=["landscape", "portrait"], default="landscape",
                    help="パネルの設置向き (既定 landscape)")
    ap.add_argument("--portrait-rotate", type=int, choices=[90, -90], default=-90,
                    help="縦設置時の回転方向。上下逆になったら反対にする (既定 -90)")
    ap.add_argument("--panel", action="append",
                    help="変換対象パネル (gdep073e01=800x480 / gdeb0709e01=1200x1600縦ネイティブ)。"
                         "複数指定・カンマ区切り可。省略時は両パネル分を変換し、ファイル名は"
                         " <写真キー>_gdep.bin / _gdeb.bin になる")
    ap.add_argument("--aspect", choices=["all", "portrait", "landscape"], default="all",
                    help="写真の向きで絞り込み (既定 all / portrait=縦長だけ / landscape=横長だけ。正方形は両方に含む)")
    ap.add_argument("--mode", choices=["new", "mix"], default="new",
                    help="new=未送信を順に (既定) / mix=最新 newest 件 + 全体からランダム random-count 件")
    ap.add_argument("--newest", type=int, default=3, help="mixモード: 最新から取る件数 (既定3)")
    ap.add_argument("--random-count", type=int, default=2, help="mixモード: ランダムに取る件数 (既定2)")
    ap.add_argument("--videos", choices=["skip", "poster"], default="skip",
                    help="動画の扱い (既定 skip / poster=代表画像を表示)")
    ap.add_argument("--burst-window-sec", type=int, default=30,
                    help="連射とみなす撮影間隔 (秒、既定30)。最後に残した写真から"
                         "この秒数以内の写真は変換候補から除外する。0で無効")
    ap.add_argument("--dither", choices=list(DITHER_METHODS), default="floyd",
                    help="ディザ方式ID (既定 floyd。誤差拡散12種/順序法25種/none、調整WebUIと共通)")
    ap.add_argument("--dither-strength", type=float, default=1.0,
                    help="誤差拡散の強さ (既定 1.0)")
    ap.add_argument("--brightness", type=int, default=0, help="明るさ -100..100 (既定 0)")
    ap.add_argument("--contrast", type=float, default=1.0, help="コントラスト倍率 (既定 1.0)")
    ap.add_argument("--saturation", type=float, default=1.0, help="彩度倍率 (既定 1.0)")
    ap.add_argument("--gamma", type=float, default=1.0, help="ガンマ (既定 1.0)")
    ap.add_argument("--adjust-file", help="調整WebUIが保存するJSON。各サイクルで読み直し、"
                    "上の調整引数より優先する (fit も含む)")
    ap.add_argument("--delivery-mode", choices=["push", "pull", "both"], default=None,
                    help="配送方式の基本値 (v1.16)。push=ESP32へ送信 / pull=--out-dir へ"
                         "スプール / both=両方。省略時は --esp32 と --out-dir の有無から決める。"
                         "運用設定 (ops_settings.json) の delivery_mode があれば毎サイクル優先される")
    ap.add_argument("--ops-file", default=None,
                    help="運用設定JSON (v1.16、調整WebUIの「運用設定」が保存する)。"
                         "省略時は --state と同じフォルダの ops_settings.json。"
                         "毎サイクル読み直し、interval/limit/mode/newest/random-count/"
                         "burst-window-sec/delivery-mode/panel/aspect/fit/orientation/"
                         "portrait-rotate より優先する (v1.19で変換系も対象に追加)")
    args = ap.parse_args()

    def _split_multi(values):
        out = []
        for v in values or []:
            for part in re.split(r"[,\n]", v):
                part = part.strip()
                if part:
                    out.append(part)
        return out

    args.urls = _split_multi(args.url)
    args.devices = _split_multi(args.esp32)
    if args.source == "shared" and not args.urls:
        ap.error("--url が必要です")
    if not args.out_dir and not args.devices:
        ap.error("--esp32 か --out-dir のどちらかが必要です")

    # 変換対象パネル (--panel の複数指定/カンマ区切りを正規化。省略時は両パネル)
    _panels = []
    for v in args.panel or []:
        for part in re.split(r"[,\n]", v):
            part = part.strip()
            if not part:
                continue
            if part not in PANELS:
                ap.error(f"未知のパネルです: {part}")
            if part not in _panels:
                _panels.append(part)
    panels = [p for p in PANELS if p in _panels] or list(PANELS)

    def parse_device(entry):
        """esp32エントリ 'URL|パネル' -> (生エントリ, URL, パネル)。
        パネルサフィックス省略時は gdep073e01。生エントリは state キーに使う
        (サフィックス無しなら従来のキーと同一になる)。"""
        if "|" in entry:
            url, panel = entry.rsplit("|", 1)
            if panel in PANELS:
                return entry, url, panel
        return entry, entry, "gdep073e01"

    base_devs = [parse_device(d) for d in args.devices]
    devs = list(base_devs)

    state_path = Path(args.state)
    ops_path = (Path(args.ops_file) if args.ops_file
                else state_path.with_name("ops_settings.json"))
    # デバイス登録 (WebUIの「デバイス登録」、v1.25)。毎サイクル読み直し、
    # 登録した Push デバイスを --esp32 指定との和集合で配信対象にする
    devices_reg_path = state_path.with_name(DEVICES_NAME)
    _prev_reg_entries = None
    # 配送方式の基本値 (CLI/env 由来)。運用設定があれば毎サイクル上書きされる
    if args.delivery_mode:
        base_delivery = args.delivery_mode
    elif args.out_dir and devs:
        base_delivery = "both"
    elif args.out_dir:
        base_delivery = "pull"
    else:
        base_delivery = "push"
    base_adj = {"dither": args.dither, "strength": args.dither_strength,
                "brightness": args.brightness, "contrast": args.contrast,
                "saturation": args.saturation, "gamma": args.gamma, "fit": args.fit}
    _prev_ops = None
    _standby_noted = False
    while True:
        # 調整ファイル (WebUIの保存値) をサイクルごとに読み直す。
        # 調整が変われば setting_key が変わり、同じ写真も変換し直して送り直す。
        adj = load_adjust_file(args.adjust_file, base_adj)
        # 運用設定 (WebUIの「運用設定」) もサイクルごとに読み直し、対象項目は
        # CLI引数/env より優先する (v1.16)。プロセス再起動なしで反映される。
        ops = load_ops_settings(ops_path)
        if ops != _prev_ops:
            print(f"  ops: 運用設定を適用します {ops if ops else '(未設定、基本値を使用)'}")
            _prev_ops = ops
        # v1.42: 待機系ゲート。役割ファイルが standby の間は配信しない
        # (主系の障害時は報告スレッドが役割を active に切り替える)
        if args.delivery_role_file:
            _role = load_json_file(args.delivery_role_file, None)
            if isinstance(_role, dict) and _role.get("role") == "standby":
                if not _standby_noted:
                    print("  role: 待機系のため配信を休止しています "
                          "(主系の障害で自動的に昇格します)")
                    _standby_noted = True
                time.sleep(60)
                continue
            _standby_noted = False
        # デバイス登録を読み直し、Push 送信先の和集合を作り直す (v1.25)
        reg_records = load_devices(devices_reg_path)
        reg_entries = registered_push_entries(reg_records)
        if reg_entries != _prev_reg_entries:
            print(f"  devices: 登録デバイスの Push 送信先 "
                  f"{reg_entries if reg_entries else '(なし)'}")
            _prev_reg_entries = reg_entries
        devs = list(base_devs)
        _known_entries = {d[0] for d in devs}
        for e in reg_entries:
            if e not in _known_entries:
                devs.append(parse_device(e))
                _known_entries.add(e)
        eff_interval = (ops["interval_minutes"] * 60
                        if "interval_minutes" in ops else args.interval)
        eff_limit = ops.get("limit_per_cycle", args.limit)
        eff_mode = ops.get("mode", args.mode)
        eff_newest = ops.get("newest_per_cycle", args.newest)
        eff_random = ops.get("random_per_cycle", args.random_count)
        eff_burst = ops.get("burst_window_sec", args.burst_window_sec)
        eff_panels = ops.get("panels") or panels
        want_delivery = ops.get("delivery_mode", base_delivery)
        eff_modes = ({"push", "pull"} if want_delivery == "both"
                     else {want_delivery})
        if not devs:
            eff_modes.discard("push")
        if not args.out_dir:
            eff_modes.discard("pull")
        if not eff_modes:  # 配送先が無い指定は基本方式に倒す
            eff_modes = ({"pull"} if args.out_dir else {"push"}) if (
                args.out_dir or devs) else set()
        do_push = "push" in eff_modes
        do_pull = "pull" in eff_modes
        eff_fit = ops.get("fit", adj.get("fit", args.fit))
        eff_orientation = ops.get("orientation", args.orientation)
        eff_rotate = ops.get("portrait_rotate", args.portrait_rotate)
        eff_aspect = ops.get("aspect", args.aspect)
        # 自動モード (v1.14): 手動調整値のハッシュではなく自動の版数を
        # キーにする。手動値を変えても再送信は走らず、自動アルゴリズム
        # の版が上がったときだけ再変換・再送信される (make_setting_key)
        setting_key = make_setting_key(adj, eff_fit, eff_orientation,
                                       args.videos, eff_aspect, eff_panels,
                                       portrait_rotate=eff_rotate)
        # デバイス別アルバム (v1.17): 毎サイクル読み直す。指定のある端末は
        # 既定アルバムの配信対象から外し、後段の個別パスで専用アルバム
        # だけを送る。pull は端末を識別できないため常に既定アルバム。
        dev_albums = load_device_albums(
            state_path.with_name(DEVICE_ALBUMS_NAME))
        # 天気パッチ (v1.17) と撮影場所 (v1.17) のキャッシュ置き場
        weather_cache_path = state_path.with_name("weather_cache.json")
        geo_cache_path = state_path.with_name("geocode_cache.json")
        wx_now = current_weather(adj, weather_cache_path)
        # デバイス側合成 (v1.18): デバイス別の地域設定とハートビートを
        # 毎サイクル読み直す。帯は常に端末側で合成する (v1.22 で
        # サーバー側差し替えを廃止したため、写真は全端末に土台のまま
        # 送る)。帯ファイルは FW v2.11+ かつ端末別の帯表示が ON の
        # 端末にだけ別に配る
        dev_weather = load_device_weather(
            state_path.with_name(DEVICE_WEATHER_NAME))
        band_devices = load_band_devices(
            state_path.with_name(BAND_DEVICES_NAME))
        # メッセージボード (v1.21): 毎サイクル読み直す。マスター
        # (調整値 msg_board) が ON の間だけ評価する
        messages = load_messages(state_path.with_name(MESSAGES_NAME))
        heartbeats = load_heartbeats(state_path.with_name(HEARTBEATS_NAME))
        # v1.27: デバイス別設定の照合は同一端末の別名キー全体で行う
        _all_entries = [d[0] for d in devs]
        # v1.53: 自動 Push の抑制 (Push は Pull の保険)。判定窓 =
        # 配信間隔 (eff_interval) 以内に Pull が来ている端末へは、
        # このサイクルの写真 Push を見送る。情報源は feed_devices.json
        # の最終フィード接触時刻。手動 Push (調整UIの「今すぐ配信」)
        # や帯・天気の Push は対象外。
        push_skip = set()
        if do_push:
            push_skip = push_pull_gate(
                devs, load_feed_devices(
                    state_path.with_name(FEED_DEVICES_NAME)),
                eff_interval, time.time(), heartbeats, reg_records)
            if push_skip:
                _win = (f"{eff_interval // 60} 分"
                        if eff_interval % 60 == 0
                        else f"{eff_interval} 秒")
                for _raw in sorted(push_skip):
                    print(f"  push を見送り: {_raw} は {_win}以内に "
                          f"pull 済み")
        # デバイス別 表示設定 (v1.32、⑦): 毎サイクル読み直す
        dev_settings = load_device_settings(
            state_path.with_name(DEVICE_SETTINGS_NAME))
        _ctx_cache = {}

        def push_tok(raw):
            """この宛先へ送るトークン (v1.38、#6 段階C)。
            PUSH_DEVICE_TOKEN=derived のとき、device_id が引ける
            宛先には導出トークンを使い、それ以外は従来どおり
            マスター (args.token)。"""
            if not push_uses_derived():
                return args.token
            did = resolve_device_id(raw, heartbeats, reg_records,
                                    _all_entries)
            if did:
                dt = device_token(args.token, did)
                if dt:
                    return dt
            return args.token

        def record_push(raw, kind, ok, detail):
            """自動 Push の結果を通信履歴へ記録する (v1.55.1)。
            これまで自動サイクルの Push はサーバーログ (print) に
            しか残らず、/history で見えるのは手動 Push だけだった。
            端末キーはデバイスIDを優先し (プル取得の記録と同じ
            キー)、引けなければ生エントリにする。履歴表示側の
            別名統合でハートビート記録とも同じ端末に寄る。
            記録はベストエフォート: 例外で配信を止めない。"""
            try:
                did = resolve_device_id(raw, heartbeats, reg_records,
                                        _all_entries)
                comms_record(state_path.parent, did or str(raw), kind,
                             ok, detail)
            except Exception:
                pass

        def push_band(raw, url, wfile, variant):
            """帯ファイルの自動 Push (v1.55.1)。結果を通信履歴へ
            記録し、戻り値と例外は従来どおり呼び出し側へ返す
            (wx_sent の更新条件は呼び出し側の HTTP 200 判定)。"""
            try:
                code = push_weather_to_esp32(url, wfile,
                                              token=push_tok(raw))
            except Exception as e:
                record_push(raw, "band", False,
                            f"帯ファイル ({variant}) 送信失敗: "
                            f"{str(e)[:100]}")
                raise
            if code == 200:
                record_push(raw, "band", True,
                            f"帯ファイル ({variant}) 送信しました "
                            f"(HTTP {code})")
            else:
                record_push(raw, "band", False,
                            f"帯ファイル ({variant}) 送信失敗 "
                            f"(HTTP {code})")
            return code

        def dev_ctx(raw):
            """配送文脈 (Push エントリ / プル device_id) の実効設定
            (デバイス別 表示設定を適用したもの)。サイクル内は
            キャッシュする。"""
            if raw not in _ctx_cache:
                _ctx_cache[raw] = device_settings_context(
                    dev_settings, raw, heartbeats, reg_records,
                    _all_entries, adj=adj, fit=eff_fit,
                    orientation=eff_orientation, rotate=eff_rotate,
                    aspect=eff_aspect, panels=eff_panels,
                    videos=args.videos)
            return _ctx_cache[raw]

        def album_sources(raw):
            """端末のデバイス別アルバム (別名キーのどれかで設定されて
            いればそれを使う)。v1.32: device_settings の album
            (⑧の端末側指定を含む) があれば最優先でそれを使う。"""
            alb = dev_ctx(raw)["values"].get("album")
            if alb:
                return [alb]
            for k in device_alias_keys(raw, heartbeats, reg_records,
                                       _all_entries):
                v = dev_albums.get(k)
                if v:
                    return v
            return None

        default_devices = [raw for raw, _u, _p in devs
                           if not album_sources(raw)
                           and not dev_ctx(raw)["has"]]
        loc_cache_path = state_path.with_name(WEATHER_LOC_CACHE_NAME)
        wx_sent_path = state_path.with_name(WEATHER_SENT_NAME)
        wx_sent = load_json_file(wx_sent_path, {})
        if not isinstance(wx_sent, dict):
            wx_sent = {}

        def dev_info(raw):
            """送信先エントリ → (ハートビート名, FW版数, デバイスID,
            デバイス側合成可否)"""
            name, data = heartbeat_for_entry(raw, heartbeats)
            fw = str(data.get("fw") or "")
            return name, fw, str(data.get("device_id") or ""), \
                fw_device_side(fw)

        def dev_wx(keys, panel):
            """端末の地域の天気 (デバイス別設定があればその地域、
            無ければ全体設定 = wx_now)。戻り値は (天気, 取得時刻)"""
            ent = device_weather_entry(dev_weather, keys)
            if ent is None:
                fetched = 0
                try:
                    c = load_json_file(weather_cache_path, None)
                    if isinstance(c, dict):
                        fetched = int(float(c.get("fetched", 0)))
                except Exception:
                    pass
                return wx_now, fetched or (int(time.time()) if wx_now else 0)
            lat, lon = device_latlon(ent, adj, geo_cache_path)
            return current_weather_at(lat, lon, loc_cache_path)

        def photo_for(raw, data, panel):
            """端末に送る写真バイト列。v1.22 でサーバー側の帯合成
            (スプライス) を廃止したため、全端末に土台のまま (帯なし)
            返す。帯は帯ファイルで別に配り、端末側で合成する。"""
            return data
        done = load_state(state_path)
        # 旧 both 構成 (プル専用プロセス) が使っていた seen_pull.json の
        # 基本キーを取り込む (v1.16 で単一プロセス化したための移行措置。
        # 調整UIの「今すぐ配信」が seen_pull.json へ書いた分もここで拾う)
        pull_state_path = state_path.with_name("seen_pull.json")
        if pull_state_path != state_path and pull_state_path.is_file():
            try:
                done |= load_state(pull_state_path)
            except Exception:
                pass
        devices = args.devices

        # v1.33 (②): 撮影日時ベースのファイル名の対応表を読み直し、
        # 旧形式名 (日時で始まらない) のスプールを移行掃除する
        photo_index_path = state_path.with_name(PHOTO_INDEX_NAME)
        photo_index = load_photo_index(photo_index_path)
        photo_index_dirty = False
        if args.out_dir:
            removed_old = cleanup_old_spool(args.out_dir)
            if removed_old:
                print(f"  spool cleanup (v1.33): 旧形式名 "
                      f"{len(removed_old)} 件を削除しました")

        def stem_for(photo_id, img, ts):
            """写真のファイル名の幹を決め、対応表へ記録する (v1.33、②)。"""
            nonlocal photo_index_dirty
            stem, dt = photo_stem(photo_id, img, ts)
            ent = {"stem": stem, "dt": dt}
            if photo_index.get(photo_id) != ent:
                photo_index[photo_id] = ent
                photo_index_dirty = True
            return stem

        def flush_photo_index():
            nonlocal photo_index_dirty
            if photo_index_dirty:
                save_photo_index(photo_index_path, photo_index)
                photo_index_dirty = False

        # ---- ピア連携 (v1.13): 相手サーバーが配信済みの写真は二重に送らない ----
        # peer_seen.json (相手が POST /api/peer/seen で送ってきたキー) と、
        # --peer-url 設定時はサイクル開始時の GET で得たキーを、基本キーで
        # done に取り込む。相手に繋がらない場合は警告だけで従来どおり送る。
        peer_url = (args.peer_url or "").rstrip("/")
        peer_token = args.peer_token or args.token
        peer_path = state_path.with_name("peer_seen.json")
        peer_keys = set()
        if peer_path.is_file():
            _pk = load_json_file(peer_path, None)
            if _pk is None:
                print("  peer: peer_seen.json の読み込みに失敗しました",
                      file=sys.stderr)
            else:
                try:
                    peer_keys = {peer_base_key(k) for k in _pk}
                except Exception as e:
                    print(f"  peer: peer_seen.json の読み込みに失敗しました: {e}",
                          file=sys.stderr)
        if peer_url:
            try:
                _ph = peer_extra_headers(
                    getattr(args, "peer_auth_header", ""))
                if peer_token:
                    _ph["X-API-Token"] = peer_token
                r = requests.get(peer_url + "/api/peer/seen",
                                 headers=_ph,
                                 timeout=5)
                if r.status_code == 200:
                    got = {peer_base_key(k) for k in r.json().get("keys", [])}
                    if got - peer_keys:
                        peer_keys |= got
                        try:
                            atomic_write_text(
                                peer_path, json.dumps(sorted(peer_keys)))
                        except Exception:
                            pass
                else:
                    print(f"  peer: 配信済みキーの取得が HTTP {r.status_code} "
                          f"でした (連携先: {peer_url})", file=sys.stderr)
            except Exception as e:
                print(f"  peer: 連携先に接続できません "
                      f"(単独で配信を続けます): {e}", file=sys.stderr)
        if peer_keys:
            n_before = len(done)
            for bk in peer_keys:
                done.add(bk)
                for raw, _url, _panel in devs:
                    done.add(f"{raw}||{bk}")
            if len(done) > n_before:
                save_state(state_path, done)
            print(f"  peer: 相手の配信済み {len(peer_keys)} 件を取り込みました "
                  f"(state に {len(done) - n_before} 件追加)")

        def is_done_all(key):
            # 今サイクルの配送方式すべてで配信済みの時だけ「送信済み」。
            # push は既定アルバム対象の全端末分のキー (デバイス別アルバムの
            # 端末は個別パスで判定する)、pull は基本キーで判定する。方式を
            # 切り替えると、未実施の方式分は次サイクルで配信される。
            if do_push and not all(f"{d}||{key}" in done
                                   for d in default_devices):
                return False
            if do_pull and key not in done:
                return False
            if not do_push and not do_pull:
                return key in done
            return True
        cand = []         # (state_key, kind, ref, ts, is_done)
        n_video_skip = 0
        if args.source == "shared":
            # v1.40.3: 一覧はキャッシュ経由 (既定12時間は再取得しない)
            try:
                album_items, album_src = fetch_album_items_cached(
                    args.urls, Path(state_path).parent)
            except RuntimeError:
                print("  全アルバムの取得に失敗しました (次のサイクルで再試行)", file=sys.stderr)
                if eff_interval <= 0:
                    raise RuntimeError("all album fetches failed")
                time.sleep(eff_interval)
                continue
            print(f"  album items: {len(album_items)} ({album_src})")
            for it in album_items:
                key = f"{it['id']}|{setting_key}"
                if it["is_video"] and args.videos == "skip":
                    if key not in done:
                        n_video_skip += 1
                    continue
                kind = "video_poster" if it["is_video"] else "image"
                cand.append((key, kind, it["url"], it.get("ts", 0), is_done_all(key), it.get("w"), it.get("h")))
        else:
            for p in sorted(Path(args.folder).glob("*")):
                suf = p.suffix.lower()
                if suf in (".jpg", ".jpeg", ".png", ".webp", ".bmp"):
                    key = f"{hashlib.md5(p.read_bytes()).hexdigest()}|{setting_key}"
                    try:
                        with Image.open(p) as _im:
                            _w, _h = _im.size
                            _ts = exif_ts_ms(_im)
                    except Exception:
                        _w = _h = None
                        _ts = 0
                    cand.append((key, "image", str(p),
                                 _ts or int(p.stat().st_mtime * 1000),
                                 is_done_all(key), _w, _h))
                elif suf in (".mp4", ".mov", ".m4v", ".webm"):
                    if args.videos == "skip":
                        n_video_skip += 1
                        continue
                    key = f"{hashlib.md5(p.read_bytes()).hexdigest()}|{setting_key}"
                    cand.append((key, "video_file", str(p), int(p.stat().st_mtime * 1000), is_done_all(key), None, None))
        if eff_aspect != "all":
            def _aspect_ok(c):
                w, h = c[5], c[6]
                if not w or not h or w == h:
                    return True  # 不明・正方形は両方に含む
                return h > w if eff_aspect == "portrait" else w > h
            before = len(cand)
            cand = [c for c in cand if _aspect_ok(c)]
            print(f"aspect filter ({eff_aspect}): {before} -> {len(cand)} items")
        cand, n_burst = burst_filter(cand, eff_burst)
        if n_burst:
            print(f"burst filter ({eff_burst}s): dropped {n_burst} items")
        unsent = [c for c in cand if not c[4]]
        transient = set()  # ランダム枠: 送信済みに記録しない (ローテーション用)
        if eff_mode == "mix":
            newest_first = sorted(unsent, key=lambda c: -c[3])
            picks = newest_first[: max(0, eff_newest)]
            picked_keys = {c[0] for c in picks}
            pool = [c for c in cand if c[0] not in picked_keys]
            k = min(max(0, eff_random), len(pool))
            rand_picks = _random.sample(pool, k) if k else []
            transient = {c[0] for c in rand_picks}
            targets = [(c[0], c[1], c[2], c[3]) for c in picks + rand_picks][: eff_limit]
            print(f"mix mode: newest {len(picks)} + random {len(rand_picks)} "
                  f"(unsent {len(unsent)} / all {len(cand)}), videos skipped: {n_video_skip}")
        else:
            targets = [(c[0], c[1], c[2], c[3]) for c in unsent][: eff_limit]
            print(f"new items: {len(unsent)} (process up to {eff_limit}), videos skipped: {n_video_skip}")
        # v1.57: 未配信スプールの総量上限 (spool_limit)。上限以上
        # 溜まっている間は新規変換 (通常・端末別・プル変種のすべて)
        # を止め、配信だけを続ける。捌ければ次のサイクルから自動で
        # 再開する。0 は無制限。
        eff_spool_limit = 0
        try:
            eff_spool_limit = int(ops.get("spool_limit",
                                          args.spool_limit) or 0)
        except (TypeError, ValueError):
            eff_spool_limit = 0
        spool_capped = False
        if eff_spool_limit > 0:
            n_spool = spool_bin_count(args.out_dir)
            if n_spool >= eff_spool_limit:
                spool_capped = True
                targets = []
                print(f"  spool limit: {n_spool} files >= "
                      f"{eff_spool_limit}; new conversions paused "
                      f"this cycle")

        def load_image(kind, src):
            if kind == "video_file":
                return video_frame_from_file(Path(src))
            if src.startswith("http"):
                if kind == "image":
                    # v1.33 (②): 撮影日時は原寸 (=d) の EXIF でのみ
                    # 読めるため、写真は原寸を取得して EXIF と画素の
                    # 両方に使う。失敗したら従来の =w1600 にフォール
                    # バックする (その場合 EXIF は無く、日時はアルバム
                    # ts で代用する)。動画ポスターは原寸が動画本体に
                    # なるため従来どおり =w1600。
                    try:
                        raw = requests.get(src + "=d", timeout=60).content
                        return Image.open(BytesIO(raw))
                    except Exception:
                        pass
                raw = requests.get(src + "=w1600", timeout=30).content
                return Image.open(BytesIO(raw))
            return Image.open(src)

        if args.batch and not args.direct and do_push and targets:
            # まとめて変換してから1回で送信 (全成功時のみ state を進める)。
            # 変換は対象パネル全部について行い、送信は端末のパネル分だけに絞る。
            # pull も有効な場合は、同じ変換結果をスプールへも書く (v1.16)。
            converted = []  # (key, panel, data)
            stems = {}  # key -> ファイル名の幹 (v1.33、②)
            for key, kind, src, ts in targets:
                try:
                    img = load_image(kind, src)
                    if img is None:
                        print(f"  SKIP (frame extraction failed): {src}"); continue
                    # v1.33 (②): スタンプの日時は EXIF の撮影日時に揃え、
                    # ファイル名も撮影日時ベースにする
                    stamp = build_stamp_text(img, exif_ts_ms(img) or ts,
                                             adj, geo_cache_path)
                    stems[key] = stem_for(key.split("|")[0], img, ts)
                    for panel in eff_panels:
                        data = convert_to_bin(img, fit=eff_fit, orientation=eff_orientation,
                                              portrait_rotate=eff_rotate, panel=panel,
                                              adj=adj, stamp_text=stamp)
                        converted.append((key, panel, data))
                    print(f"  converted {key.split('|')[0]} ({kind}) x{len(eff_panels)} panels")
                except Exception as e:
                    print(f"  FAILED {src[:80]}: {e}", file=sys.stderr)
            if converted and do_pull:
                out = Path(args.out_dir); out.mkdir(parents=True, exist_ok=True)
                spooled_keys = set()
                for key, panel, data in converted:
                    fname = f"{stems[key]}_{PANEL_SUFFIX[panel]}"
                    # v1.37: 書けなければメモリ保持 (フィードはメモリから配信)
                    store_bytes_with_fallback(out / f"{fname}.bin", data)
                    # v1.38.1: プレビューもフォールバック経由で保存
                    store_preview_with_fallback(
                        out / f"{fname}_preview.png", data, panel)
                    spooled_keys.add(key)
                for key in spooled_keys:
                    if key not in transient:
                        done.add(key)
                save_state(state_path, done)
                print(f"  spooled {len(spooled_keys)} items -> {args.out_dir}")
            if converted:
                for raw, url, dpanel in devs:
                    if raw in push_skip:
                        continue  # v1.53: 判定窓以内に Pull 済み
                    if album_sources(raw) or dev_ctx(raw)["has"]:
                        continue  # デバイス別アルバム / 表示設定の端末は個別パスで送る
                    # 写真は全端末に土台のまま送る (帯は帯ファイルで
                    # 別に配り、端末側で合成する。v1.22 でサーバー側の
                    # 帯差し替えは廃止)
                    need = [(k, photo_for(raw, d, dpanel))
                            for (k, p, d) in converted
                            if p == dpanel and (k in transient or f"{raw}||{k}" not in done)]
                    if not need:
                        print(f"  batch: {url} is up to date")
                        continue
                    names = [f"{stems[k]}_{PANEL_SUFFIX[dpanel]}.bin"
                             for k, _d in need]
                    code = None
                    last_err = None
                    for attempt in range(3):
                        try:
                            code = push_batch_to_esp32(
                                url, [d for _, d in need], token=push_tok(raw),
                                names=names)
                            break
                        except Exception as e:
                            last_err = e
                            print(f"  batch push FAILED ({url}, attempt {attempt + 1}/3): {e}", file=sys.stderr)
                            if attempt < 2:
                                print("  ESP32の描画中などの可能性があるため60秒待って再試行します", flush=True)
                                time.sleep(60)
                    if code is None:
                        print(f"  batch push を断念しました ({url})。送信済みにせず次のサイクルで再試行します", file=sys.stderr)
                        # v1.55.1: 再試行を尽くした最終失敗だけを記録
                        record_push(raw, "push", False,
                                    f"まとめ送信 {len(need)}件 送信失敗: "
                                    f"{str(last_err)[:100]}")
                    else:
                        print(f"  batch pushed {len(need)} files -> {url} HTTP {code} (stored, not drawn)")
                        # v1.55.1: 端末ごとに1件だけ記録
                        record_push(raw, "push", True,
                                    f"まとめ送信 {len(need)}件 "
                                    f"(HTTP {code}): "
                                    + ", ".join(names))
                        for k, _d in need:
                            if k not in transient:
                                done.add(f"{raw}||{k}")
                        save_state(state_path, done)
        else:
            for key, kind, src, ts in targets:
                try:
                    img = load_image(kind, src)
                    if img is None:
                        print(f"  SKIP (frame extraction failed): {src}")
                        continue
                    # v1.33 (②): スタンプは EXIF の撮影日時、ファイル名は
                    # 撮影日時ベース
                    stamp = build_stamp_text(img, exif_ts_ms(img) or ts,
                                             adj, geo_cache_path)
                    datas = {}
                    for panel in eff_panels:
                        datas[panel] = convert_to_bin(img, fit=eff_fit, orientation=eff_orientation,
                                                      portrait_rotate=eff_rotate, panel=panel,
                                                      adj=adj, stamp_text=stamp)
                    label = key.split("|")[0]
                    stem = stem_for(label, img, ts)
                    if do_pull:
                        out = Path(args.out_dir); out.mkdir(parents=True, exist_ok=True)
                        for panel in eff_panels:
                            fname = f"{stem}_{PANEL_SUFFIX[panel]}"
                            # v1.37: 書けなければメモリ保持
                            store_bytes_with_fallback(
                                out / f"{fname}.bin", datas[panel])
                            # v1.38.1: プレビューもフォールバック経由
                            store_preview_with_fallback(
                                out / f"{fname}_preview.png",
                                datas[panel], panel)
                        print(f"  saved {label} ({kind}) panels:"
                              f" {'/'.join(PANEL_SUFFIX[p] for p in eff_panels)}")
                        if key not in transient:
                            done.add(key)
                    if do_push:
                        for raw, url, dpanel in devs:
                            if raw in push_skip:
                                continue  # v1.53: 判定窓以内に Pull 済み
                            if album_sources(raw) or dev_ctx(raw)["has"]:
                                continue  # デバイス別アルバム / 表示設定の端末は個別パスで送る
                            dk = f"{raw}||{key}"
                            if key not in transient and dk in done:
                                continue
                            pname = f"{stem}_{PANEL_SUFFIX[dpanel]}.bin"
                            try:
                                code = push_to_esp32(url, photo_for(
                                    raw, datas[dpanel], dpanel),
                                    direct=args.direct, token=push_tok(raw),
                                    name=pname)
                                print(f"  pushed {label} ({kind}, {dpanel}) -> {url} HTTP {code}")
                                record_push(raw, "push", True,
                                            f"{pname} 送信しました "
                                            f"(HTTP {code})")
                                if key not in transient:
                                    done.add(dk)
                            except Exception as e:
                                record_push(raw, "push", False,
                                            f"{pname} 送信失敗: "
                                            f"{str(e)[:100]}")
                                print(f"  FAILED push to {url}: {e}", file=sys.stderr)
                    if do_pull or do_push:
                        save_state(state_path, done)
                    time.sleep(2)
                except Exception as e:
                    print(f"  FAILED {src[:80]}: {e}", file=sys.stderr)

        flush_photo_index()  # v1.33 (②): 対応表を保存する

        # ---- デバイス別 表示設定のある Push 端末の個別配信 (v1.32、⑦) ----
        # 表示設定の上書きがある送信先 (デバイス別アルバムの端末を除く)
        # は、その端末の実効設定 (設定キー・変換パラメータ・adj) で
        # 既定アルバムの候補から個別に変換して送る。候補の並び・上限・
        # mix の扱いは通常サイクルと同じ規則。seen は端末プレフィックス
        # 付きの端末別設定キーで記録する。
        if do_push and not spool_capped:
            for raw, url, dpanel in devs:
                if raw in push_skip:
                    continue  # v1.53: 判定窓以内に Pull 済み
                ctx = dev_ctx(raw)
                if not ctx["has"] or album_sources(raw):
                    continue
                # v1.40.5: 送信名はプル変種名に統一 (二重保存の防止)
                did_push = device_id_for_entry(raw, url, reg_records,
                                               heartbeats)
                cand_d = []  # (key, kind, ref, ts, is_done, w, h)
                for c in cand:
                    dkey = f"{c[0].split('|', 1)[0]}|{ctx['setting_key']}"
                    cand_d.append((dkey, c[1], c[2], c[3],
                                   f"{raw}||{dkey}" in done, c[5], c[6]))
                if ctx["aspect"] != "all":
                    def _aspect_ok_d(c, _asp=ctx["aspect"]):
                        w, h = c[5], c[6]
                        if not w or not h or w == h:
                            return True
                        return h > w if _asp == "portrait" else w > h
                    cand_d = [c for c in cand_d if _aspect_ok_d(c)]
                unsent_d = [c for c in cand_d if not c[4]]
                transient_d = set()
                if eff_mode == "mix":
                    newest_first = sorted(unsent_d, key=lambda c: -c[3])
                    picks_d = newest_first[: max(0, eff_newest)]
                    picked_d = {c[0] for c in picks_d}
                    pool_d = [c for c in cand_d if c[0] not in picked_d]
                    kd = min(max(0, eff_random), len(pool_d))
                    rand_d = _random.sample(pool_d, kd) if kd else []
                    transient_d = {c[0] for c in rand_d}
                    targets_d = [(c[0], c[1], c[2], c[3])
                                 for c in picks_d + rand_d][: eff_limit]
                else:
                    targets_d = [(c[0], c[1], c[2], c[3])
                                 for c in unsent_d][: eff_limit]
                print(f"  device settings ({raw}): unsent {len(unsent_d)} "
                      f"-> {len(targets_d)} targets")
                for key, kind, src, ts in targets_d:
                    try:
                        img = load_image(kind, src)
                        if img is None:
                            print(f"  SKIP (frame extraction failed): {src}")
                            continue
                        # v1.33 (②): スタンプは EXIF の撮影日時、送信名も
                        # 撮影日時ベース
                        stamp = build_stamp_text(img, exif_ts_ms(img) or ts,
                                                 ctx["adj"], geo_cache_path)
                        data = convert_to_bin(
                            img, fit=ctx["fit"],
                            orientation=ctx["orientation"],
                            portrait_rotate=ctx["rotate"], panel=dpanel,
                            adj=ctx["adj"], stamp_text=stamp)
                        data = photo_for(raw, data, dpanel)
                        pname = push_name_for(
                            stem_for(key.split('|')[0], img, ts),
                            dpanel, did_push)
                        try:
                            code = push_to_esp32(
                                url, data, direct=args.direct,
                                token=push_tok(raw), name=pname)
                        except Exception as e:
                            record_push(raw, "push", False,
                                        f"{pname} 送信失敗: "
                                        f"{str(e)[:100]}")
                            raise
                        record_push(raw, "push", True,
                                    f"{pname} 送信しました (HTTP {code})")
                        print(f"  device settings pushed "
                              f"{key.split('|')[0]} ({kind}, {dpanel}) "
                              f"-> {url} HTTP {code}")
                        if key not in transient_d:
                            done.add(f"{raw}||{key}")
                            save_state(state_path, done)
                        time.sleep(2)
                    except Exception as e:
                        print(f"  device settings FAILED {src[:80]}: {e}",
                              file=sys.stderr)

        # ---- プル型のデバイス別変種生成 (v1.32、⑦) ----
        # 表示設定の上書きがあるプル端末向けに、その端末の実効設定で
        # 変換した変種ファイルをスプールへ置く。ファイル名は
        # <写真キー>_<パネル接尾>_dv<device_id ハッシュ6字>.bin で、
        # 標準の一覧 (接尾 _gdep.bin / _gdeb.bin) には混ざらない。
        # フィード側は対象端末にだけ変種の一覧を返す (ランナー参照)。
        # seen は Push と同じ「端末||写真キー|端末別設定キー」形式
        # (端末部分は device_id) で記録する。1サイクル1端末あたりの
        # 生成上限は eff_limit に準じる。
        if do_pull and not spool_capped:
            pull_ids = []
            for _n, rec in heartbeats.items():
                _d = (rec or {}).get("data") or {}
                if _d.get("device_id"):
                    pull_ids.append(str(_d["device_id"]))
            for rec in reg_records:
                if rec.get("kind") == "pull" and rec.get("device_id"):
                    pull_ids.append(str(rec["device_id"]))
            try:
                _feed_ids = load_json_file(
                    state_path.with_name(FEED_DEVICES_NAME), {})
                if isinstance(_feed_ids, dict):
                    pull_ids.extend(str(k) for k in _feed_ids)
            except Exception:
                pass
            out = Path(args.out_dir)
            for did in sorted(set(pull_ids)):
                ctx = dev_ctx(did)
                if not ctx["has"]:
                    continue
                # 候補: デバイス別アルバムがあればそのアルバム、無ければ
                # 既定アルバムの候補 (cand) を使う
                cand_v = []  # (photo_id, kind, ref, ts)
                srcs_v = album_sources(did)
                if srcs_v:
                    try:
                        items_v = device_album_items(srcs_v)
                    except Exception as e:
                        print(f"  device variant album fetch FAILED "
                              f"({did}): {e}", file=sys.stderr)
                        continue
                    for pid, kind, ref, ts, w, h, is_video in items_v:
                        if is_video and args.videos == "skip":
                            continue
                        if ctx["aspect"] != "all" and w and h and w != h \
                                and (h > w) != (ctx["aspect"] == "portrait"):
                            continue
                        cand_v.append((pid, kind, ref, ts))
                else:
                    for c in cand:
                        if ctx["aspect"] != "all":
                            w, h = c[5], c[6]
                            if w and h and w != h and \
                                    (h > w) != (ctx["aspect"] == "portrait"):
                                continue
                        cand_v.append((c[0].split("|", 1)[0],
                                       c[1], c[2], c[3]))
                made = 0
                for pid, kind, src, ts in cand_v:
                    vkey = f"{pid}|{ctx['setting_key']}"
                    skey = f"{did}||{vkey}"
                    if skey in done:
                        continue
                    if made >= eff_limit:
                        break
                    try:
                        img = load_image(kind, src)
                        if img is None:
                            continue
                        # v1.33 (②): スタンプは EXIF の撮影日時、ファイル名
                        # も撮影日時ベース
                        stamp = build_stamp_text(img, exif_ts_ms(img) or ts,
                                                 ctx["adj"], geo_cache_path)
                        stem = stem_for(pid, img, ts)
                        out.mkdir(parents=True, exist_ok=True)
                        for panel in eff_panels:
                            data = convert_to_bin(
                                img, fit=ctx["fit"],
                                orientation=ctx["orientation"],
                                portrait_rotate=ctx["rotate"], panel=panel,
                                adj=ctx["adj"], stamp_text=stamp)
                            fname = (f"{stem}_{PANEL_SUFFIX[panel]}"
                                     f"_dv{device_variant_suffix(did)}")
                            # v1.37: 書けなければメモリ保持
                            store_bytes_with_fallback(
                                out / f"{fname}.bin", data)
                            # v1.38.1: プレビューもフォールバック経由
                            store_preview_with_fallback(
                                out / f"{fname}_preview.png", data, panel)
                        done.add(skey)
                        made += 1
                        print(f"  device variant {pid} ({kind}) -> {did} "
                              f"x{len(eff_panels)} panels")
                    except Exception as e:
                        print(f"  device variant FAILED {src[:80]}: {e}",
                              file=sys.stderr)
                if made:
                    save_state(state_path, done)

        flush_photo_index()  # v1.33 (②): 変種分の対応表も保存する

        # ---- デバイス別アルバムの個別配信 (v1.17) ----
        # 指定のある端末には、そのアルバムの写真だけを送る。候補の並び・
        # 除外 (動画/向き/連射)・上限・mix の扱いは通常サイクルと同じ規則。
        # 配信できたら端末プレフィックス付きキーで seen に記録するので、
        # 既定アルバム側の判定や peer 連携のキーと矛盾しない。
        if do_push:
            for raw, url, dpanel in devs:
                if raw in push_skip:
                    continue  # v1.53: 判定窓以内に Pull 済み
                sources = album_sources(raw)
                if not sources:
                    continue
                # v1.32: 表示設定の上書きがある端末は、その実効設定
                # (キー・向きフィルタ・変換パラメータ) で送る
                ctx = dev_ctx(raw)
                # v1.40.5: 送信名はプル変種名に統一 (二重保存の防止)
                did_push = device_id_for_entry(raw, url, reg_records,
                                               heartbeats)
                try:
                    items = device_album_items(sources)
                except Exception as e:
                    print(f"  device album fetch FAILED ({raw}): {e}",
                          file=sys.stderr)
                    continue
                cand2 = []  # (key, kind, ref, ts, is_done, w, h)
                n_vs = 0
                for pid, kind, ref, ts, w, h, is_video in items:
                    key = f"{pid}|{ctx['setting_key']}"
                    if is_video and args.videos == "skip":
                        n_vs += 1
                        continue
                    cand2.append((key, kind, ref, ts,
                                  f"{raw}||{key}" in done, w, h))
                if ctx["aspect"] != "all":
                    def _aspect_ok2(c, _asp=ctx["aspect"]):
                        w, h = c[5], c[6]
                        if not w or not h or w == h:
                            return True
                        return h > w if _asp == "portrait" else w > h
                    cand2 = [c for c in cand2 if _aspect_ok2(c)]
                cand2, n_b2 = burst_filter(cand2, eff_burst)
                unsent2 = [c for c in cand2 if not c[4]]
                transient2 = set()
                if eff_mode == "mix":
                    newest_first = sorted(unsent2, key=lambda c: -c[3])
                    picks2 = newest_first[: max(0, eff_newest)]
                    picked2 = {c[0] for c in picks2}
                    pool2 = [c for c in cand2 if c[0] not in picked2]
                    k2 = min(max(0, eff_random), len(pool2))
                    rand2 = _random.sample(pool2, k2) if k2 else []
                    transient2 = {c[0] for c in rand2}
                    targets2 = [(c[0], c[1], c[2], c[3])
                                for c in picks2 + rand2][: eff_limit]
                else:
                    targets2 = [(c[0], c[1], c[2], c[3])
                                for c in unsent2][: eff_limit]
                print(f"  device album ({raw}): unsent {len(unsent2)} "
                      f"-> {len(targets2)} targets, videos skipped: {n_vs}"
                      + (f", burst dropped: {n_b2}" if n_b2 else ""))
                for key, kind, src, ts in targets2:
                    try:
                        img = load_image(kind, src)
                        if img is None:
                            print(f"  SKIP (frame extraction failed): {src}")
                            continue
                        # v1.33 (②): スタンプは EXIF の撮影日時、送信名も
                        # 撮影日時ベース
                        stamp = build_stamp_text(img, exif_ts_ms(img) or ts,
                                                 ctx["adj"], geo_cache_path)
                        data = convert_to_bin(
                            img, fit=ctx["fit"],
                            orientation=ctx["orientation"],
                            portrait_rotate=ctx["rotate"],
                            panel=dpanel, adj=ctx["adj"], stamp_text=stamp)
                        data = photo_for(raw, data, dpanel)
                        pname = push_name_for(
                            stem_for(key.split('|')[0], img, ts),
                            dpanel, did_push)
                        try:
                            code = push_to_esp32(
                                url, data, direct=args.direct,
                                token=push_tok(raw), name=pname)
                        except Exception as e:
                            record_push(raw, "push", False,
                                        f"{pname} 送信失敗: "
                                        f"{str(e)[:100]}")
                            raise
                        record_push(raw, "push", True,
                                    f"{pname} 送信しました (HTTP {code})")
                        print(f"  device album pushed {key.split('|')[0]} "
                              f"({kind}, {dpanel}) -> {url} HTTP {code}")
                        if key not in transient2:
                            done.add(f"{raw}||{key}")
                            save_state(state_path, done)
                        time.sleep(2)
                    except Exception as e:
                        print(f"  device album FAILED {src[:80]}: {e}",
                              file=sys.stderr)
        # ---- 帯ファイルの単独送信 (v1.18天気 / v1.21メッセージボード /
        #      v1.22 端末別 ON/OFF) ----
        # FW v2.11+ かつ帯表示 ON の Push 端末には、帯ファイルの内容が
        # 前回送信時から変わっていれば帯ファイルだけを送る (写真は
        # 送らない)。端末は /weather.bin として保管し、描画時に写真の
        # 上へ合成する。帯の内容は端末ごとに決める: 有効なメッセージ
        # (マスターON時) があれば天気より優先し、merge_weather の
        # ときだけ天気も取り込む。天気もメッセージも無いがボードに
        # 登録がある場合は無地の帯を送り、期間終了後に端末側へ残った
        # メッセージを消す。
        # 帯表示 OFF の端末 (v1.22) には帯ファイルを送らない。端末に
        # 帯が残っている間は、無地の帯ファイルを1回送って上書きし、
        # 即座に帯が見えなくなるようにする (送信記録が無地になれば
        # 以後は送らない)。FW v2.11 未満の端末には帯自体を送らない
        # (帯の表示にはファームウェア更新が必要)。
        # 全面モード (band_overlay, v1.24) では、無地で上書きすると
        # 写真の端が覆われてしまうため、消去はどちらの経路 (帯表示
        # OFF / 期間終了後の残帯) も「生成時刻が過去の帯ファイルを
        # 1回送る」方法に替える (端末は鮮度切れとして合成しない。
        # 送信記録は body=無地のmd5, gen=BAND_EXPIRE_GEN で持ち、
        # 記録がその状態なら以後は送らない)。
        # 鮮度対策: 端末は生成時刻 + 有効期限 (既定6時間) で帯を捨てる
        # ため、内容が同じでも生成時刻が前進間隔 (有効期限 - 1時間)
        # を超えて古くなったら、生成時刻を進めた帯ファイルを再送する。送信記録は
        # weather_sent.json に {端末: {"body": 帯バイト列のmd5,
        # "gen": 生成時刻}} で持つ (v1.20 までの md5 文字列だけの記録
        # は「記録なし」として扱い、次回に1回だけ送り直す)。
        if do_push:
            for raw, url, dpanel in devs:
                name, _fw, devid, side = dev_info(raw)
                if not side:
                    continue
                keys = device_alias_keys(raw, heartbeats, reg_records,
                                       _all_entries)
                # v1.32: 表示設定の上書きがある端末は、帯ファイルも
                # その端末の実効 adj / 向きで作る (上書きが無ければ
                # 全体設定と同一内容)
                _ctxb = dev_ctx(raw)
                badj = _ctxb["adj"]
                b_ori = _ctxb["orientation"]
                b_rot = _ctxb["rotate"]
                rec = wx_sent.get(raw)
                if not isinstance(rec, dict):
                    rec = {}
                try:
                    if not band_enabled(band_devices, keys):
                        probe = band_file_build(dpanel, badj, blank=True,
                                                generated=1,
                                                orientation=b_ori, portrait_rotate=b_rot)
                        info = weather_file_parse(probe)
                        if info is None:
                            continue
                        blank_md5 = hashlib.md5(
                            info["body"]).hexdigest()
                        if badj.get("band_overlay"):
                            # 全面モード (v1.24): 無地で上書きすると
                            # 写真の端が覆われるため、生成時刻が過去
                            # (鮮度切れ) の帯ファイルを1回送って帯を
                            # 消す。端末は受信時に生成時刻を検証せず、
                            # 描画時に鮮度切れと判定して合成しない。
                            # 鮮度切れの描画では pull 更新も試みるが、
                            # 帯表示 OFF の端末にはマニフェストが無い
                            # ため帯は戻らない
                            if (rec.get("body") == blank_md5
                                    and int(rec.get("gen") or 0)
                                    == BAND_EXPIRE_GEN):
                                continue  # 消去済み (以後は送らない)
                            wfile = band_expire_file_build(
                                dpanel, badj,
                                orientation=b_ori,
                                portrait_rotate=b_rot)
                            if wfile is None:
                                continue
                            code = push_band(raw, url, wfile,
                                             "expire, band off")
                            # v1.34: 送信記録は HTTP 200 のときだけ
                            # 更新する。失敗時に記録すると再送されず、
                            # 帯が期限切れのまま消えたままになる。
                            if code == 200:
                                wx_sent[raw] = {"body": blank_md5,
                                                "gen": BAND_EXPIRE_GEN}
                                try:
                                    atomic_write_text(
                                        wx_sent_path,
                                        json.dumps(wx_sent,
                                                   ensure_ascii=False))
                                except Exception:
                                    pass
                            print(f"  band file (expire, band off) -> "
                                  f"{url} HTTP {code} "
                                  f"({len(wfile)} bytes, "
                                  f"device-side composite)"
                                  + ("" if code == 200 else
                                     " (記録せず次サイクルで再試行)"))
                            continue
                        if rec.get("body") == blank_md5:
                            continue  # 消去済み (以後は送らない)
                        gen = strip_generated(
                            int(time.time()),
                            refresh_sec=weather_refresh_sec(badj))
                        wfile = band_file_build(dpanel, badj, blank=True,
                                                generated=gen,
                                                orientation=b_ori,
                                                portrait_rotate=b_rot)
                        code = push_band(raw, url, wfile,
                                         "blank, band off")
                        # v1.34: 送信記録は HTTP 200 のときだけ更新
                        if code == 200:
                            wx_sent[raw] = {"body": blank_md5, "gen": gen}
                            try:
                                atomic_write_text(
                                    wx_sent_path,
                                    json.dumps(wx_sent,
                                               ensure_ascii=False))
                            except Exception:
                                pass
                        print(f"  band file (blank, band off) -> {url} "
                              f"HTTP {code} ({len(wfile)} bytes, "
                              f"device-side composite)"
                              + ("" if code == 200 else
                                 " (記録せず次サイクルで再試行)"))
                        continue
                    if not (badj.get("weather") or badj.get("msg_board")):
                        continue
                    msg = (active_message(messages, keys)
                           if badj.get("msg_board") else None)
                    wx = fetched = None
                    if msg is None and badj.get("weather"):
                        wx, fetched = dev_wx(keys, dpanel)
                    elif (msg is not None and msg.get("merge_weather")
                          and badj.get("weather")):
                        wx, fetched = dev_wx(keys, dpanel)
                    # 天気ONで取得に失敗しただけのときは無地を送らない
                    # (端末に残っている予報を消してしまうため)
                    blank = (msg is None and wx is None
                             and not badj.get("weather")
                             and badj.get("msg_board") and bool(messages))
                    if msg is None and wx is None and not blank:
                        continue
                    probe = band_file_build(dpanel, badj, wx=wx, msg=msg,
                                            blank=blank, generated=1,
                                            orientation=b_ori,
                                            portrait_rotate=b_rot)
                    info = weather_file_parse(probe)
                    if info is None:
                        continue
                    body_md5 = hashlib.md5(info["body"]).hexdigest()
                    rec = wx_sent.get(raw)
                    if not isinstance(rec, dict):
                        rec = {}
                    if blank and badj.get("band_overlay"):
                        # 全面モード (v1.24): 期間終了後などに端末へ
                        # 残った帯を消すときも、無地で写真の端を覆わず、
                        # 生成時刻が過去 (鮮度切れ) の帯ファイルを
                        # 1回送る。端末は描画時に鮮度切れと判定して
                        # 合成しない
                        if (rec.get("body") == body_md5
                                and int(rec.get("gen") or 0)
                                == BAND_EXPIRE_GEN):
                            continue  # 消去済み (以後は送らない)
                        wfile = band_expire_file_build(
                            dpanel, badj, orientation=b_ori,
                            portrait_rotate=b_rot)
                        if wfile is None:
                            continue
                        code = push_band(raw, url, wfile,
                                         "expire, overlay")
                        # v1.34: 送信記録は HTTP 200 のときだけ更新
                        if code == 200:
                            wx_sent[raw] = {"body": body_md5,
                                            "gen": BAND_EXPIRE_GEN}
                            try:
                                atomic_write_text(
                                    wx_sent_path,
                                    json.dumps(wx_sent,
                                               ensure_ascii=False))
                            except Exception:
                                pass
                        print(f"  band file (expire, overlay) -> {url} "
                              f"HTTP {code} ({len(wfile)} bytes, "
                              f"device-side composite)"
                              + ("" if code == 200 else
                                 " (記録せず次サイクルで再試行)"))
                        continue
                    if rec.get("body") == body_md5 and rec.get("gen"):
                        gen = strip_generated(
                            int(rec["gen"]),
                            refresh_sec=weather_refresh_sec(badj))
                    else:
                        base = int(fetched or 0)
                        if msg is not None:
                            base = max(base, int(msg["start"]))
                        gen = strip_generated(
                            base, refresh_sec=weather_refresh_sec(badj))
                    if (rec.get("body") == body_md5
                            and int(rec.get("gen") or 0) == gen):
                        continue  # 内容も生成時刻も前回と同じ (鮮度は十分)
                    wfile = band_file_build(dpanel, badj, wx=wx, msg=msg,
                                            blank=blank, generated=gen,
                                            orientation=b_ori,
                                            portrait_rotate=b_rot)
                    code = push_band(raw, url, wfile,
                                     ("message" if msg is not None else
                                      "weather" if wx is not None else
                                      "blank"))
                    # v1.34: 送信記録は HTTP 200 のときだけ更新
                    if code == 200:
                        wx_sent[raw] = {"body": body_md5, "gen": gen}
                        try:
                            atomic_write_text(
                                wx_sent_path,
                                json.dumps(wx_sent, ensure_ascii=False))
                        except Exception:
                            pass
                    kind = ("message" if msg is not None else
                            "weather" if wx is not None else "blank")
                    print(f"  band file ({kind}) -> {url} HTTP {code} "
                          f"({len(wfile)} bytes, device-side composite)"
                          + ("" if code == 200 else
                             " (記録せず次サイクルで再試行)"))
                except Exception as e:
                    print(f"  band file FAILED ({url}): {e}",
                          file=sys.stderr)
        flush_photo_index()  # v1.33 (②): サイクル末でも対応表を保存する
        if peer_url:
            # 自分の配信済みキー (基本キーに正規化) を相手へ送る。全件を送る
            # 冪等なマージなので、送信に失敗しても次サイクルで回復する。
            # 失敗は警告ログのみで、配信処理自体は止めない。
            try:
                r = requests.post(peer_url + "/api/peer/seen",
                                  json={"keys": sorted(
                                      {peer_base_key(k) for k in done})},
                                  headers={"X-API-Token": peer_token}
                                  if peer_token else {},
                                  timeout=5)
                if r.status_code != 200:
                    print(f"  peer: 配信済みキーの送信が HTTP {r.status_code} "
                          f"でした (次サイクルで再送します)", file=sys.stderr)
            except Exception as e:
                print(f"  peer: 配信済みキーの送信に失敗しました "
                      f"(次サイクルで再送します): {e}", file=sys.stderr)
        if eff_interval <= 0:
            break
        time.sleep(eff_interval)

if __name__ == "__main__":
    main()
