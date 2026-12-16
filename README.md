# Nagi Open — ESP32-S3 向けの小型日本語対話 AI

日本語の入力を受け取り、意図と応答候補を選ぶ C の推論処理、USB 操作、研究用の Python コードを公開しています。

**ソースコードのみのプレビューです。** 学習済みモデル（応答表を含む）、辞書派生データ、学習コーパス、実機ログは含みません。このリポジトリ単体では実際の対話やファームウェアのビルドはできません。独自コードの利用ライセンスは未決定です。第三者データの出典は [データに関する記録](data/LICENSES.md) を参照してください。

## モデルなしでテストする

Linux / WSL で C11 コンパイラ、Git、Python 3 を使用します。外部 API や GPU は不要です。

~~~sh
sh tools/test_source.sh
python3 tools/privacy_scan.py
~~~

固定出力のテスト用コードを使用し、入力制限、USB 専用コマンド、セッションの分離とリセットを検証します。推論精度と実際の無線通信は対象外です。

## 独自のモデルで動かす場合

別途、互換性のある自作のモデルヘッダーを esp/nagi14/main/model12.h に用意してください。形式は experiments/export_r14_c.py と esp/nagi14/main/lm12.c を参照してください。学習入力やチェックポイントは別途必要です。元のモデルの再現手順は提供していません。

~~~sh
sh tools/build_host.sh
./out/nagi
~~~

## ESP32-S3（標準のUSB専用ビルド）

元の検証対象は ESP-IDF v5.3.2 / ESP32-S3 / 8 MiB flash です。製品やボードごとの容量、パーティション、既存ファームを先に確認してください。本版は実機への書き込みを行っていません。

```sh
cd esp/nagi14
idf.py set-target esp32s3
idf.py build
```

書き込み前に純正ファームウェアのバックアップ・ボード仕様・復旧経路を確認すること。通常版は無線と秘密情報のファイルを必要としません。USBのコマンドは `/help`。

### 無線（実機未認証の試験機能）

Wi-Fi・BLEはコンパイル時の明示的な有効化と起動後の物理USB操作を必要とします。認証なしのBluetooth、平文HTTP、raw TCPは廃止。安全試験を完了するまではUSB専用を推奨します。

手順と残課題は [無線試験ガイド](docs/WIRELESS_PREVIEW.md)。

## ディレクトリ

- `esp/nagi14/` — 現在の推論ファームウェア、USB、無線の試験機能
- `charcode/`, `core/` — ONKEI、TSUMUGI の研究ソース
- `experiments/`, `train/` — 学習・実験の参考ソース（チェックポイント・生コーパス・評価データは非同梱）
- `tools/`, `tests/` — ホスト実行とプライバシー試験

ONKEI の辞書テストには別途生成した辞書とテーブルが必要です。研究用スクリプトには外部データの取得やローカルの Python コードを実行するものがあります。入力元と実行内容を事前に確認してください。

[プライバシー](PRIVACY.md) · [安全性](SECURITY.md) · [検証範囲](docs/VERIFICATION.md) · [公開チェックリスト](docs/PUBLICATION_CHECKLIST.md)

自動検査は未設定です。GitHub Actions を使う場合は [設定例](docs/privacy-and-host.yml.example) を .github/workflows/privacy-and-host.yml に配置してください。
