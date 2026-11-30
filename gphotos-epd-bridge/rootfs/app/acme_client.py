#!/usr/bin/env python3
"""最小 ACME v2 (RFC 8555) クライアント — DNS-01 専用。

EPD ブリッジの証明書自動更新 (v1.39) 用。Let's Encrypt を想定し、
アカウント鍵は EC P-256、JWS は ES256。

v1.40.2: cryptography への依存をやめ、P-256 の演算と ECDSA 署名を
純 Python で実装した。Altare ノードのディスク枯渇で pip install が
失敗し、cryptography が入れられない環境でも動かすため。HTTP は
requests を使う。鍵の保存形式は JWK (JSON)。旧形式 (PKCS8/SEC1 の
PEM) も読み取りだけ対応し、秘密スカラを取り出して使う。

TXT レコードの設定自体は行わない (DuckDNS トークンは端末だけが持つ)。
呼び出し側の状態機械が次の順で駆動する:

  1. ensure_account()          アカウント登録 (鍵はファイルに永続化)
  2. new_order(domain)         注文作成
  3. dns01_challenge(order)    TXT に書くべき値を返す
  4. (端末が TXT を設定し伝播を待つ)
  5. respond_and_validate()    チャレンジ応答 → authorization 有効化を待つ
  6. finalize(csr_der)         CSR 提出 → order valid を待つ
  7. download_fullchain()      証明書チェーン (PEM) を取得

失敗は AcmeError で送出する。再試行可否は呼び出し側が判断する
(注文は7日で失効するので、状態機械は最初からやり直せばよい)。
"""

import base64
import hashlib
import json
import secrets
import time

import requests

LE_PROD = "https://acme-v02.api.letsencrypt.org/directory"
LE_STAGING = "https://acme-staging-v02.api.letsencrypt.org/directory"


class AcmeError(Exception):
    pass


def b64u(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64u_decode(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


# ---------------- P-256 (secp256r1) の最小実装 ----------------
_P = 0xFFFFFFFF00000001000000000000000000000000FFFFFFFFFFFFFFFFFFFFFFFF
_A = _P - 3
_G = (0x6B17D1F2E12C4247F8BCE6E563A440F277037D812DEB33A0F4A13945D898C296,
      0x4FE342E2FE1A7F9B8EE7EB4A7C0F9E162BCE33576B315ECECBB6406837BF51F5)
_N = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551


def _pt_add(p1, p2):
    if p1 is None:
        return p2
    if p2 is None:
        return p1
    x1, y1 = p1
    x2, y2 = p2
    if x1 == x2 and (y1 + y2) % _P == 0:
        return None
    if p1 == p2:
        m = (3 * x1 * x1 + _A) * pow(2 * y1, -1, _P) % _P
    else:
        m = (y2 - y1) * pow(x2 - x1, -1, _P) % _P
    x3 = (m * m - x1 - x2) % _P
    return (x3, (m * (x1 - x3) - y1) % _P)


def _pt_mul(k, pt):
    r = None
    add = pt
    while k:
        if k & 1:
            r = _pt_add(r, add)
        add = _pt_add(add, add)
        k >>= 1
    return r


# ---------------- DER の最小リーダ (旧 PEM 鍵の読み取り用) ----------------
def _der_read(buf, pos):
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


def _der_children(buf, start, end):
    out = []
    pos = start
    while pos < end:
        tag, cs, ln, nxt = _der_read(buf, pos)
        out.append((tag, cs, ln))
        pos = nxt
    return out


def _ec_scalar_from_pem(pem: str) -> int:
    """PKCS8 または SEC1 の EC 秘密鍵 PEM から秘密スカラを取り出す。"""
    der = base64.b64decode("".join(
        ln.strip() for ln in pem.splitlines()
        if ln and not ln.startswith("-----")))
    _tag, cs, ln, _ = _der_read(der, 0)
    top = _der_children(der, cs, cs + ln)
    if len(top) >= 3 and top[1][0] == 0x30:
        # PKCS8: [int, algid SEQ, octet string(SEC1)]
        _t, ocs, oln = top[2]
        inner = der[ocs:ocs + oln]
        _t2, ics, iln, _ = _der_read(inner, 0)
        sec1 = _der_children(inner, ics, ics + iln)
        _t3, dcs, dln = sec1[1]
        return int.from_bytes(inner[dcs:dcs + dln], "big")
    # SEC1: [int, octet string(d), ...]
    _t, dcs, dln = top[1]
    return int.from_bytes(der[dcs:dcs + dln], "big")


class _EcKey:
    """P-256 鍵 (秘密スカラと公開点)。"""

    def __init__(self, d: int):
        self.d = d
        self.pub = _pt_mul(d, _G)

    @classmethod
    def generate(cls) -> "_EcKey":
        return cls(secrets.randbelow(_N - 1) + 1)

    @classmethod
    def load(cls, text: str) -> "_EcKey":
        text = (text or "").strip()
        if text.startswith("{"):
            jwk = json.loads(text)
            if jwk.get("kty") != "EC" or jwk.get("crv") != "P-256":
                raise AcmeError("unsupported account key JWK")
            return cls(int.from_bytes(_b64u_decode(jwk["d"]), "big"))
        if text.startswith("-----BEGIN"):
            return cls(_ec_scalar_from_pem(text))
        raise AcmeError("unsupported account key format")

    def to_jwk_text(self) -> str:
        x, y = self.pub
        return json.dumps({
            "kty": "EC", "crv": "P-256",
            "d": b64u(self.d.to_bytes(32, "big")),
            "x": b64u(x.to_bytes(32, "big")),
            "y": b64u(y.to_bytes(32, "big")),
        }, separators=(",", ":"))

    def sign_sha256(self, data: bytes) -> bytes:
        """ECDSA/SHA-256 署名を JWS 形式 (r||s 各32バイト) で返す。"""
        z = int.from_bytes(hashlib.sha256(data).digest(), "big")
        while True:
            k = secrets.randbelow(_N - 1) + 1
            r = _pt_mul(k, _G)[0] % _N
            if r == 0:
                continue
            s = pow(k, -1, _N) * (z + r * self.d) % _N
            if s == 0:
                continue
            return r.to_bytes(32, "big") + s.to_bytes(32, "big")


class AcmeClient:
    def __init__(self, directory_url: str, account_key_pem: str | None = None,
                 contact: str | None = None, timeout: int = 30):
        self.directory_url = directory_url
        self.contact = contact
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers["User-Agent"] = "epd-bridge-acme/1.40"
        self.key = _EcKey.load(account_key_pem) if account_key_pem \
            else _EcKey.generate()
        self.account_url: str | None = None
        self._directory: dict | None = None
        self._nonce: str | None = None

    # ---------- 鍵 ----------
    def account_key_pem(self) -> str:
        """永続化用の鍵表現 (v1.40.2 からは JWK JSON を返す。
        呼び出し側はそのままファイルへ保存し、次回そのまま渡す)。"""
        return self.key.to_jwk_text()

    def _jwk(self) -> dict:
        x, y = self.key.pub
        return {
            "kty": "EC",
            "crv": "P-256",
            "x": b64u(x.to_bytes(32, "big")),
            "y": b64u(y.to_bytes(32, "big")),
        }

    def thumbprint(self) -> str:
        jwk = self._jwk()
        canon = json.dumps(
            {"crv": jwk["crv"], "kty": jwk["kty"],
             "x": jwk["x"], "y": jwk["y"]},
            separators=(",", ":"), sort_keys=True).encode("utf-8")
        return b64u(hashlib.sha256(canon).digest())

    # ---------- HTTP / JWS ----------
    def _dir(self) -> dict:
        if self._directory is None:
            r = self.session.get(self.directory_url, timeout=self.timeout)
            r.raise_for_status()
            self._directory = r.json()
        return self._directory

    def _fresh_nonce(self) -> str:
        r = self.session.head(self._dir()["newNonce"], timeout=self.timeout)
        n = r.headers.get("Replay-Nonce")
        if not n:
            raise AcmeError("no Replay-Nonce from newNonce endpoint")
        return n

    def _sign_jws(self, url: str, payload: dict | None) -> dict:
        if self._nonce is None:
            self._nonce = self._fresh_nonce()
        protected = {"alg": "ES256", "nonce": self._nonce, "url": url}
        if self.account_url:
            protected["kid"] = self.account_url
        else:
            protected["jwk"] = self._jwk()
        prot_b64 = b64u(json.dumps(protected, separators=(",", ":"))
                        .encode("utf-8"))
        pay_b64 = "" if payload is None else b64u(
            json.dumps(payload, separators=(",", ":")).encode("utf-8"))
        signing_input = f"{prot_b64}.{pay_b64}".encode("ascii")
        sig = self.key.sign_sha256(signing_input)
        return {"protected": prot_b64, "payload": pay_b64,
                "signature": b64u(sig)}

    def _post(self, url: str, payload: dict | None,
              expect=(200, 201)) -> requests.Response:
        for attempt in range(4):
            body = self._sign_jws(url, payload)
            try:
                r = self.session.post(url, json=body, timeout=self.timeout,
                                      headers={"Content-Type":
                                               "application/jose+json"})
            except requests.RequestException as e:
                # 通信自体の失敗 (プロキシ切断等) は nonce を取り直して
                # 再試行する。ACME の POST は nonce 消費型なので、
                # 応答が届かなかった場合は未処理として扱ってよい。
                if attempt >= 3:
                    raise AcmeError(f"POST {url}: transport error: {e}")
                self._nonce = None
                time.sleep(2)
                continue
            self._nonce = r.headers.get("Replay-Nonce") or self._nonce
            if r.status_code in expect:
                return r
            # badNonce は1回だけ取り直して再試行する
            try:
                err = r.json()
            except Exception:
                err = {}
            if (err.get("type", "").endswith(":badNonce")
                    and attempt < 2):
                self._nonce = None
                continue
            raise AcmeError(
                f"POST {url} -> {r.status_code}: "
                f"{err.get('type', '')} {err.get('detail', r.text[:200])}")
        raise AcmeError(f"POST {url}: retries exhausted")

    def _post_as_get(self, url: str) -> dict:
        r = self._post(url, None, expect=(200,))
        return r.json()

    # ---------- ACME フロー ----------
    def ensure_account(self) -> str:
        if self.account_url:
            return self.account_url
        payload: dict = {"termsOfServiceAgreed": True}
        if self.contact:
            payload["contact"] = [self.contact]
        r = self._post(self._dir()["newAccount"], payload)
        loc = r.headers.get("Location")
        if not loc:
            raise AcmeError("newAccount: no Location header")
        self.account_url = loc
        return loc

    def find_account(self) -> str | None:
        """既存アカウントの URL を鍵から引く (無ければ None)。"""
        try:
            r = self._post(self._dir()["newAccount"],
                           {"onlyReturnExisting": True})
        except AcmeError:
            return None
        loc = r.headers.get("Location")
        if loc:
            self.account_url = loc
        return loc

    def new_order(self, domain: str) -> dict:
        self.ensure_account()
        r = self._post(self._dir()["newOrder"],
                       {"identifiers": [{"type": "dns", "value": domain}]})
        order = r.json()
        order["_url"] = r.headers.get("Location")
        return order

    def dns01_challenge(self, order: dict) -> dict:
        """{authz_url, challenge_url, token, txt_value} を返す。"""
        authz_urls = order.get("authorizations") or []
        if not authz_urls:
            raise AcmeError("order has no authorizations")
        authz = self._post_as_get(authz_urls[0])
        if authz.get("status") == "valid":
            return {"authz_url": authz_urls[0], "already_valid": True,
                    "challenge_url": "", "token": "", "txt_value": ""}
        for ch in authz.get("challenges", []):
            if ch.get("type") == "dns-01":
                key_auth = f"{ch['token']}.{self.thumbprint()}"
                txt = b64u(hashlib.sha256(key_auth.encode("ascii"))
                           .digest())
                return {"authz_url": authz_urls[0],
                        "challenge_url": ch["url"],
                        "token": ch["token"], "txt_value": txt}
        raise AcmeError("no dns-01 challenge offered")

    def respond_and_validate(self, challenge_url: str, authz_url: str,
                             timeout_sec: int = 300,
                             interval: int = 5) -> dict:
        if challenge_url:
            self._post(challenge_url, {})
        deadline = time.time() + timeout_sec
        while True:
            authz = self._post_as_get(authz_url)
            st = authz.get("status")
            if st == "valid":
                return authz
            if st in ("invalid", "deactivated", "expired", "revoked"):
                detail = ""
                for ch in authz.get("challenges", []):
                    err = ch.get("error") or {}
                    if err:
                        detail = f"{err.get('type', '')} " \
                                 f"{err.get('detail', '')}"
                raise AcmeError(f"authorization {st}: {detail}")
            if time.time() > deadline:
                raise AcmeError("authorization validation timed out")
            time.sleep(interval)

    def finalize(self, order: dict, csr_der: bytes,
                 timeout_sec: int = 300, interval: int = 5) -> dict:
        fin_url = order.get("finalize")
        if not fin_url:
            raise AcmeError("order has no finalize URL")
        r = self._post(fin_url, {"csr": b64u(csr_der)})
        order = r.json()
        order["_url"] = r.headers.get("Location") or order.get("_url")
        deadline = time.time() + timeout_sec
        while order.get("status") not in ("valid", "invalid"):
            if time.time() > deadline:
                raise AcmeError("order finalization timed out")
            time.sleep(interval)
            order = self._post_as_get(order["_url"])
        if order.get("status") != "valid":
            err = order.get("error") or {}
            raise AcmeError(f"order invalid: {err.get('detail', '')}")
        return order

    def download_fullchain(self, order: dict) -> str:
        cert_url = order.get("certificate")
        if not cert_url:
            raise AcmeError("order has no certificate URL")
        # POST-as-GET (ペイロードなし) は _post の payload=None では
        # 空文字ペイロードになる。証明書DLは空JSONではなく
        # POST-as-GET が必要なので、そのまま送る (LE は受理する)。
        r = self._post(cert_url, None, expect=(200,))
        return r.text
