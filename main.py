#!/usr/bin/env python3
"""現在接続中の Wi-Fi から、共有用ページ (HTML + QRコード) を作る macOS 用ツール。

使い方:
    pip3 install segno          # 初回のみ (QRコード生成。外部通信はしません)
    python3 wifi_share.py       # 接続中のWi-Fiを検出して wifi-share.html を作成
    python3 wifi_share.py --open            # 作成後にブラウザで開く
    python3 wifi_share.py --ssid "MyWiFi"   # SSIDを指定 (検出できない時)
    python3 wifi_share.py --hidden          # ステルスSSIDの場合
    python3 wifi_share.py --out ~/Desktop/wifi.html

パスワードはキーチェーンから取得します。許可を求めるダイアログが出たら、
Macのログインパスワードで許可してください。取得できない場合は手入力になります。
"""
import argparse
import getpass
import html
import json
import re
import subprocess
import sys

try:
    import segno
except ImportError:
    sys.exit("segno が必要です:  pip3 install segno")


# ---------------------------------------------------------------- 接続中のWi-Fiを調べる
def run(cmd, timeout=15):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return r.returncode, r.stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return 1, ""


def wifi_device():
    """Wi-Fi のネットワークデバイス名 (通常 en0) を返す。"""
    _, out = run(["networksetup", "-listallhardwareports"])
    m = re.search(r"Hardware Port: (?:Wi-Fi|AirPort)\s*\nDevice: (\w+)", out)
    return m.group(1) if m else "en0"


def valid_ssid(s):
    return bool(s) and "redacted" not in s.lower()


def current_ssid():
    """接続中のSSIDを返す。検出できなければ None。"""
    dev = wifi_device()
    # 1) networksetup
    _, out = run(["networksetup", "-getairportnetwork", dev])
    m = re.match(r"Current Wi-Fi Network: (.+)$", out)
    if m and valid_ssid(m.group(1)):
        return m.group(1)
    # 2) ipconfig
    _, out = run(["ipconfig", "getsummary", dev])
    m = re.search(r"^\s*SSID : (.+)$", out, re.M)
    if m and valid_ssid(m.group(1).strip()):
        return m.group(1).strip()
    # 3) system_profiler
    _, out = run(["system_profiler", "SPAirPortDataType"], timeout=40)
    m = re.search(r"Current Network Information:\s*\n\s*(.+):\s*\n", out)
    if m and valid_ssid(m.group(1).strip()):
        return m.group(1).strip()
    return None


def wifi_ip(dev=None):
    """Wi-Fi の IPアドレスを返す (未接続なら None)。"""
    _, out = run(["ipconfig", "getifaddr", dev or wifi_device()])
    return out or None


def preferred_networks(dev=None):
    """Macに保存されているWi-Fi (優先ネットワーク) を上から順に返す。"""
    _, out = run(["networksetup", "-listpreferredwirelessnetworks", dev or wifi_device()])
    return [l.strip() for l in out.splitlines()[1:] if l.strip()]


def detect_ssid():
    """SSIDを自動検出する。

    macOS 14.4以降はSSIDが <redacted> で隠されるため、直接取得できない場合は
    IPアドレスで接続を確認し、保存済みネットワークの一覧から選んでもらう。
    """
    dev = wifi_device()
    ip = wifi_ip(dev)
    if ip:
        print(f"Wi-Fi接続を確認しました (デバイス {dev} / IPアドレス {ip})")
    ssid = current_ssid()
    if ssid or not ip:
        return ssid
    print("macOSの仕様でSSIDが隠されているため、保存済みのWi-Fiから選んでください。")
    nets = preferred_networks(dev)
    if not nets:
        return None
    if len(nets) == 1:
        return nets[0]
    for i, n in enumerate(nets, 1):
        print(f"  {i}. {n}")
    while True:
        c = input(f"接続中のWi-Fiの番号 [1-{len(nets)}] (Enterで手入力): ").strip()
        if not c:
            return None
        if c.isdigit() and 1 <= int(c) <= len(nets):
            return nets[int(c) - 1]


def keychain_password(ssid):
    """キーチェーンからWi-Fiのパスワードを取得 (許可ダイアログが出ます)。"""
    code, out = run(["security", "find-generic-password", "-wa", ssid], timeout=120)
    return out if code == 0 and out else None


def security_type(ssid):
    """system_profiler から暗号化方式を推測 (不明なら WPA)。"""
    _, out = run(["system_profiler", "SPAirPortDataType"], timeout=40)
    # 接続中ブロックだけを見る (「Other Local Wi-Fi Networks」以降は別のネットワーク)
    block = re.split(r"Other Local Wi-Fi Networks:", out)[0]
    m = re.search(r"Current Network Information:.*?Security:\s*(.+)", block, re.S)
    if m:
        s = m.group(1).splitlines()[0].lower()
        if "none" in s or "open" in s:
            return "nopass"
        if "wep" in s:
            return "WEP"
    return "WPA"


# ---------------------------------------------------------------- QR / ページ生成
def esc_wifi(s):
    return re.sub(r'([\\;,:"])', r"\\\1", s)


def wifi_payload(ssid, password, sec="WPA", hidden=False):
    t = {"nopass": "nopass", "WEP": "WEP"}.get(sec, "WPA")
    s = f"WIFI:T:{t};S:{esc_wifi(ssid)};"
    if t != "nopass":
        s += f"P:{esc_wifi(password)};"
    if hidden:
        s += "H:true;"
    return s + ";"


def qr_svg(payload):
    svg = segno.make(payload, error="m", micro=False).svg_inline(
        scale=8, border=4, dark="#000", light="#fff"
    )
    # viewBox が無いと CSS で縮小した時にQRが切れるので付ける (class重複も解消)
    m = re.search(r'<svg[^>]*?width="(\d+)" height="(\d+)"[^>]*>', svg)
    assert m is not None
    w, h = m.group(1), m.group(2)
    return svg.replace(
        m.group(0), f'<svg class="qr" viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg">', 1
    )


def attr_js(text):
    """onclick 属性に埋め込むJS文字列リテラル。"""
    return html.escape(json.dumps(text), quote=True)


CSS = """body{font-family:-apple-system,"Hiragino Sans",sans-serif;background:#f4f6f8;color:#1c2330;margin:0;padding:16px}
main{max-width:560px;margin:0 auto}h1{font-size:22px;margin:8px 0 16px}
.card{background:#fff;border-radius:14px;padding:18px;margin-bottom:14px;box-shadow:0 1px 3px rgba(0,0,0,.08)}
.card h2{font-size:17px;margin:0 0 10px}.qr{width:220px;max-width:70%;display:block;margin:10px auto}
.row{display:flex;justify-content:space-between;align-items:center;gap:8px;padding:8px 0;border-bottom:1px solid #eef0f3}
.row:last-child{border:0}.k{color:#667085;font-size:13px}.v{font-size:18px;font-weight:600;word-break:break-all}
button{font:inherit;border:1px solid #c5ccd6;background:#fff;border-radius:8px;padding:6px 12px}
ol{padding-left:20px;margin:6px 0;line-height:1.7}.note{font-size:12px;color:#667085}"""

JS = """var P=%s,s=0;
function tg(){s=!s;document.getElementById("pw").textContent=s?P:"••••••••"}
function cp(b,t){(navigator.clipboard?navigator.clipboard.writeText(t):Promise.reject()).then(function(){b.textContent="✓"},function(){prompt("コピーしてください",t)})}"""


def build_page(ssid, password, sec="WPA", hidden=False):
    payload = wifi_payload(ssid, password, sec, hidden)
    open_net = sec == "nopass"
    e = html.escape
    pw_row = ""
    if not open_net:
        pw_row = (
            '<div class="row"><div><div class="k">パスワード</div>'
            '<div class="v" id="pw">••••••••</div></div>'
            '<div><button onclick="tg()">表示</button> '
            f'<button onclick="cp(this,{attr_js(password)})">コピー</button></div></div>'
        )
    pw_js = json.dumps("" if open_net else password).replace("<", "\\u003c")
    return f"""<!DOCTYPE html><html lang="ja"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow"><title>Wi-Fi接続のご案内</title>
<style>{CSS}</style></head><body><main><h1>📶 Wi-Fi接続のご案内</h1>
<div class="card"><h2>ネットワーク情報</h2>
<div class="row"><div><div class="k">ネットワーク名 (SSID)</div><div class="v">{e(ssid)}</div></div>
<button onclick="cp(this,{attr_js(ssid)})">コピー</button></div>{pw_row}</div>
<div class="card"><h2>📱 iPhone / Android</h2>{qr_svg(payload)}
<ol><li>「カメラ」アプリを開く (Androidは「設定 → Wi-Fi → QRコードをスキャン」でも可)</li><li>QRコードを写す</li><li>表示された「“{e(ssid)}”に接続」(Androidは「接続」)をタップ</li></ol>
<div class="note">この画面のQRは別の端末に表示して読み取ってください。同じ端末では読み取れません。</div></div>
<div class="card"><h2>💻 パソコン (Mac / Windows)</h2>
<ol><li>Wi-Fiメニューで「{e(ssid)}」を選ぶ</li><li>上のパスワードを貼り付けて接続</li></ol></div>
<p class="note">このページにはパスワードが含まれます。他の人に転送しないでください。</p></main>
<script>{JS % pw_js}</script></body></html>"""


# ---------------------------------------------------------------- メイン
def main():
    ap = argparse.ArgumentParser(description="接続中のWi-Fiの共有ページを作成")
    ap.add_argument("--ssid", help="SSIDを指定 (省略時は接続中のものを検出)")
    ap.add_argument("--hidden", action="store_true", help="ステルスSSID")
    ap.add_argument("--out", default="wifi-share.html", help="出力ファイル名")
    ap.add_argument("--open", action="store_true", help="作成後にブラウザで開く")
    a = ap.parse_args()

    ssid = a.ssid or detect_ssid()
    if ssid:
        print(f"接続中のWi-Fi: {ssid}")
    else:
        print("接続中のSSIDを自動検出できませんでした。")
        ssid = input("SSIDを入力: ").strip()
    if not ssid:
        sys.exit("SSIDがありません。")

    sec = security_type(ssid) if not a.ssid else "WPA"
    password = ""
    if sec != "nopass":
        print("キーチェーンからパスワードを取得します。許可ダイアログが出たら許可してください…")
        password = keychain_password(ssid)
        if not password:
            print("キーチェーンから取得できませんでした。")
            password = getpass.getpass("パスワードを入力 (画面には表示されません): ")

    page = build_page(ssid, password, sec, a.hidden)
    with open(a.out, "w", encoding="utf-8") as f:
        f.write(page)
    print(f"作成しました: {a.out}")
    print("※ このファイルにはパスワードが含まれます。相手を限定して渡してください。")
    if a.open:
        run(["open", a.out])


if __name__ == "__main__":
    main()