# ミスト服研究：解析コード

林武裕さんの2025年ミスト服実験について、論文草稿v1.0の解析と、その後の探索的な追加解析をまとめています。2026年11月17日作成。

## 最初に確認するもの

- [追加解析の結果メモ](https://chatgpt.com/library?file_id=libfile_8ea0de7319bc81919a3024a74c5cc362&account_id=personal)
- [今回の追加解析コード](mist_followup/analyze_followup.py)
- [今回の数値検証コード](mist_followup/verify_followup.py)
- [元論文の解析コード](mist_reanalysis/analysis.py)
- [元論文の診断コード](mist_reanalysis/diagnostics.py)
- [論文ができるまでの解説PDF](https://chatgpt.com/library?file_id=libfile_ff3d038f39448191a4781871b366a2d3&account_id=personal)

## 今回の追加解析の要点

6日32噴霧回、8記録列対を基本とし、系列の総重みを等しくした日単位交差検証を使いました。

| 比較 | 比較内で共通の点数 | 元M2のRMSE | 追加した式のRMSE |
|---|---:|---:|---:|
| 開始前の温度T₀・熱流束q₀を追加 | 25,048 | 25.15 | 20.17 |
| GL820温度を使う仮の温度差変化＋速度 | 25,000 | 25.15 | 21.47 |

RMSEの単位はW/m²です。表の2行は対象点が異なります。GL820のCH1〜8の物理的な測点・時計同期は未確認で、得られた係数を熱伝達率と同定した結果ではありません。今回の候補群は探索的で、採用後の新しい実験日による最終検証は残っています。

時間を一定量ずらすだけでは速度項を含む式に届きませんでした。10分噴霧13回中11回では後半5分の積算増分が前半より大きく、停止後5分にも基準を上回る積算値が30回中26回で残りました。これらは基準比較の測定量で、ミスト単独の正味冷却効果や水利用効率ではありません。

## コードの構成

| 場所 | 用途 |
|---|---|
| `mist_reanalysis/analysis.py` | 元データの読込、時刻処理、基準差分、M0〜M4、交差検証、感度分析、回復式比較 |
| `mist_reanalysis/diagnostics.py` | 層別性能、前方のみ、残差相関、係数変動 |
| `mist_reanalysis/make_paper.py` | 結果CSV・JSONから論文の表・描画用データを生成 |
| `mist_reanalysis/package_and_verify.py` | 作成時の元資料照合と梱包。絶対パスを含む作成用コード |
| `mist_reanalysis/manuscript.tex` | 元論文の本文原稿 |
| `mist_reanalysis/figures.tex` | 元論文の科学図表原稿 |
| `mist_followup/analyze_followup.py` | 時間差・過去速度・初期状態・履歴・積算量・GL820補助温度の追加解析 |
| `mist_followup/verify_followup.py` | 指標の別集計、積算量、元資料照合、キャッシュだけでの再計算確認 |
| `mist_followup/build_report.py` | 保存結果から結果メモを生成 |
| `docs/METHODS.md` | 追加解析の変数・モデル・検証条件 |

## 追加解析を再計算する

Python 3.12で実行しました。[再現用データZIP](https://chatgpt.com/library?file_id=libfile_c912fcf77314819190d5c59d9733fbaa&account_id=personal)をダウンロードし、このリポジトリの直下へ展開してください。`mist_followup/inputs/`、`inner_cache/`、`outer_cache/`、`results/` が入ります。上記の資料・データへのリンクは所有者のChatGPTアカウントで開きます。

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r mist_followup/requirements.txt
python mist_followup/analyze_followup.py --part all
python mist_followup/verify_followup.py
python mist_followup/build_report.py
```

`--part timing`、`history`、`energy`、`inner` で個別の解析も実行できます。結果は `mist_followup/results/`、結果メモは `mist_followup/followup_findings.md` に出ます。配布時の出力と比較する場合は、データZIPを別の作業コピーにも保持してください。

元のMacの資料が利用できるときはそこから読み、利用できない場合はデータZIP内のキャッシュを使います。`inputs/analysis_v1.py` は元論文コードから実行時にコピーされます。

## 元論文を最初から再計算する

[元論文の入力・解析・TeX一式](https://chatgpt.com/library?file_id=libfile_45d1cf79407c81918ce25e4b6c403a88&account_id=personal)の `inputs/` を `mist_reanalysis/inputs/` に配置して実行します。

```sh
cd mist_reanalysis
python -m pip install -r requirements.txt
python analysis.py --source inputs
python diagnostics.py
python make_paper.py
lualatex -interaction=nonstopmode -halt-on-error figures.tex
lualatex -interaction=nonstopmode -halt-on-error manuscript.tex
lualatex -interaction=nonstopmode -halt-on-error manuscript.tex
```

日本語TeXはmacOSのヒラギノを指定しています。別OSではフォント設定を変更してください。元資料フォルダを直接読む場合は `--source` にそのパスを渡します。入力は読み取り、計算結果はプロジェクト側へ保存します。

## 確認済みの内容

追加解析の33モデル分の保存予測値について、系列ごとの平均二乗誤差・平均絶対誤差から指標を別計算しました。候補選択が内側検証の最小値に対応すること、積算量の分割、GL820の6ファイルのハッシュ、元解析コードの一致、元資料へアクセスしないキャッシュ再計算も確認しています。

元論文の全日係数、検証日の係数、選択後のモデル性能は異なるものです。温度の中心差分には前後の点を使い、GL820の補助変数も測定した温度経路を使っています。将来予測の検証や、人体の健康影響の実験ではありません。

コード・原稿の作成と数値点検にChatGPTを使用しました。元論文ではGeminiによる方法上の点検も行い、保存データとコードで再確認しています。
