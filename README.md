# WiFi-QR

現在接続中の Wi-Fi の情報から、共有用ページ（HTML + QRコード）を作成する macOS 用ツールです。
スマホのカメラでQRコードを読み取るだけで、同じ Wi-Fi に接続できます。

## 特徴

- 接続中の SSID を自動検出（macOS 14.4 以降で SSID が隠される場合は、保存済みネットワークから選択）
- パスワードをキーチェーンから取得（取得できない場合は手入力）
- 暗号化方式（WPA / WEP / オープン）を自動判定
- QRコードはローカルで生成（外部通信なし）
- パスワードの表示切替・SSID/パスワードのコピーボタン付き
- iPhone / Android / PC それぞれの接続手順を掲載

## 必要環境

- macOS
- Python 3.13 以上
- [segno](https://pypi.org/project/segno/)（QRコード生成ライブラリ）

## セットアップ

[uv](https://docs.astral.sh/uv/) を使う場合:

```bash
uv sync
```

pip を使う場合:

```bash
pip3 install segno
```

## 使い方

```bash
uv run main.py            # uv の場合
python3 main.py           # pip の場合
```

実行すると `wifi-share.html` が作成されます。

### オプション

| オプション | 説明 |
| --- | --- |
| `--ssid "MyWiFi"` | SSID を指定（自動検出できない時）。暗号化方式は WPA として扱います |
| `--hidden` | ステルス SSID の場合に指定 |
| `--out PATH` | 出力ファイルのパス（既定: `wifi-share.html`） |
| `--open` | 作成後にブラウザで開く |

例:

```bash
python3 main.py --open
python3 main.py --ssid "MyWiFi" --out ~/Desktop/wifi.html
```

## パスワード取得について

パスワードは macOS のキーチェーン（`security find-generic-password`）から取得します。
許可ダイアログが表示されたら、Mac のログインパスワードで許可してください。
取得できなかった場合は、ターミナルでの手入力になります。

## 注意事項

- 生成された HTML には **Wi-Fi のパスワードが含まれます**。共有する相手を限定してください。
- QRコードは別の端末の画面に表示して読み取ってください（同じ端末では読み取れません）。
- `.gitignore` で `*.html` を除外しているため、生成ファイルが誤ってコミットされることはありません。
