# ゴミ箱

もう使わなくなったファイルの置き場です（2026-12-07 に整理）。消してはいませんが、今の解析と卒論には使っていません。
戻すときは `git mv` で元の場所に移してください（元の場所は下の表）。

## 卒論_Quarto版_v4.4/

卒論の Quarto 版の原稿（全章ラフ v4.4、2026-12-03）と、それを Word・HTML・PDF に組み立てるための設定とスクリプト。
卒論はその後、Word の 卒業論文（仮）v.2（12/4）に移り、v.3（12/6）は `thesis/v3/` の Markdown から作り直した。
このため、ここにある原稿は v4.4 のまま止まっていて、今の卒論とは章立ても数値も違う（6日・32回のままなど）。

| ファイル | 元の場所 | 使わなくなった理由 |
|---|---|---|
| `index.qmd`、`01_intro.qmd`〜`10_conclusion.qmd`、`99_appendix.qmd`、`references.qmd` | `thesis/` | v4.4 の本文。今の卒論（Word の v.3.1）の正本ではない |
| `_quarto.yml`、`_quarto-pdf.yml`、`filters.lua`、`reference.docx`、`references.bib` | `thesis/` | 上の本文を Quarto で組み立てる設定・フィルター・Word のひな形・文献。v.3 は `thesis/v3/make.sh` で作り、文献は本文に直接書いている |
| `scripts/copy_figs.py`、`scripts/prepare_pdf_figs.py` | `thesis/scripts/` | Quarto で HTML・PDF を作るときに図をコピーする補助（`_quarto*.yml` から呼ばれていた） |
| `scripts/check_numbers.py` | `thesis/scripts/` | v4.4 の本文（`.qmd`）の数値と CSV の照合。本文が古いので、照合しても不一致が出るだけ（13件） |
| `notes/outline.md`、`notes/figure_plan.md` | `thesis/notes/` | 11/30〜12/1 の章立て案と図表計画 |

- 本文の図は `../results/figures/` を参照しているので、ここに移したままでは組み立てられない。組み立てるなら `thesis/` に戻す。
- 残したもの：図表を作る `thesis/scripts/make_figs.py`・`make_figs_results.py`（v.3 の図に使っている）、CSV から本文の数値を計算する `thesis/scripts/results_numbers.py`（本文との照合に使える）、`thesis/figs/`・`thesis/tables/`。
