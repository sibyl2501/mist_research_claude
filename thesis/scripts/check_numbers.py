"""本文（index・第1〜4章）に書いた数値を、results/csv/ の CSV から計算し直して照合する

実行（リポジトリの直下で）:
    .venv/bin/python thesis/scripts/check_numbers.py

各項目は「本文にこの文字列がある」ことと「CSV から計算した値がその文字列と合う」ことを確かめる。
本文を直して文字列が見つからなくなった場合も「本文に無い」として表示する。
報告書（report/report.qmd）から引いた数値は、報告書にその文字列があることを確かめる。
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]  # リポジトリの直下（このファイルは thesis/scripts/ にある）
sys.path.insert(0, str(REPO / "analysis"))
from mistlib import S, psat_kpa, wet_bulb  # noqa: E402

OUT = REPO / "results" / "csv"
TH = REPO / "thesis"
TEXT = {p.name: p.read_text(encoding="utf-8") for p in TH.glob("*.qmd")}
REPORT = (REPO / "report" / "report.qmd").read_text(encoding="utf-8")

f = pd.read_csv(OUT / "features.csv")
ev = f.drop_duplicates(["date", "run"])
front = f.pos.isin([1, 2, 7, 8])
tc = pd.read_csv(OUT / "timing_check.csv")
coef = pd.read_csv(OUT / "timeseries_coef.csv")
phys = coef[coef.model == "PHYS"].assign(tau=lambda d: d.b2 * 60 / d.b1, C=lambda d: d.b2 * 60, R=lambda d: 1 / d.b1)
phys0 = coef[coef.model == "PHYS0"].assign(Tin=lambda d: d.b0 / d.b1)
ind = pd.read_csv(OUT / "indoor_phases.csv")
per = pd.read_csv(OUT / "persistence.csv")
hp = pd.read_csv(OUT / "h_wet_by_pos.csv")
ho = pd.read_csv(OUT / "holdout_0926.csv")
mp = pd.read_csv(OUT / "mist_phase_points.csv")

GAMMA = 1.006 * 101.325 / (0.622 * 2450)
dpdT = lambda T: psat_kpa(T) * 17.625 * 243.04 / (T + 243.04) ** 2  # noqa: E731
med = ev.groupby("date")[["Ta", "RH"]].median()
twb_med = pd.Series(wet_bulb(med.Ta, med.RH), index=med.index)
evs = ev.copy()
evs["t_on"] = pd.to_datetime(evs.t_on); evs["t_off"] = pd.to_datetime(evs.t_off)
evs = evs.sort_values(["date", "t_on"])
gap = (evs.groupby("date").t_on.diff().dt.total_seconds() / 60).dropna()
off2on = ((evs.groupby("date").t_on.shift(-1) - evs.t_off).dt.total_seconds() / 60).dropna()
lag = tc.groupby("date").apply(lambda g: np.median(np.r_[g.lag_on_s, g.lag_off_s]), include_groups=False)
late = tc[tc.date >= "2025-09-06"]
pl = (ev.plume_Twb_mist - ev.Twb).dropna()
ex = per[per.pos.isin([1, 2, 7, 8]) & (per.excess_end > 20)]
ratio = (ex.E_post10_kJ / ex.E_mist_kJ).dropna()


def _lag(date, run, kind):
    return float(tc[(tc.date == date) & (tc.run == run)][f"lag_{kind}_s"].iloc[0])


# (ファイル, 本文の文字列, 計算した値から作った文字列) のリスト
CHECKS = [
    ("index.qmd", "6日・32回・8位置", f"{ev.date.nunique()}日・{len(ev)}回・{f.pos.nunique()}位置"),
    ("index.qmd", "中央値で約95 W/m²", f"中央値で約{f[front].dq_mist.median():.0f} W/m²"),
    ("index.qmd", "$h$ ≈ 13 W/(m²K)", f"$h$ ≈ {hp[hp.pos.isin([1, 2, 7, 8])].h_wet.mean():.0f} W/(m²K)"),
    ("index.qmd", "追加の放熱は噴霧中の約半分", "追加の放熱は噴霧中の約半分" if abs(ratio.median() - 0.5) < 0.1 else "×"),
    ("01_intro.qmd", "すべての噴霧回で気温が31 ℃を超えていた",
     "すべての噴霧回で気温が31 ℃を超えていた" if ev[ev.date.isin(["2025-08-18", "2025-08-22", "2025-09-06"])].Ta.min() > 31 else "×"),
    ("02_theory.qmd", "20 ℃で約0.14 kPa/K、30 ℃で約0.24 kPa/K", f"20 ℃で約{dpdT(20):.2f} kPa/K、30 ℃で約{dpdT(30):.2f} kPa/K"),
    ("02_theory.qmd", "（気温28.4〜34.9 ℃、相対湿度23〜54%）", f"（気温{ev.Ta.min():.1f}〜{ev.Ta.max():.1f} ℃、相対湿度{ev.RH.min():.0f}〜{ev.RH.max():.0f}%）"),
    ("02_theory.qmd", "8月の2日で約26〜27 ℃、9/22 で約16 ℃",
     f"8月の2日で約{min(twb_med[:2]):.0f}〜{max(twb_med[:2]):.0f} ℃、9/22 で約{twb_med['2025-09-22']:.0f} ℃"),
    ("02_theory.qmd", "$\\Delta/\\gamma$ は1.7〜3.1", f"$\\Delta/\\gamma$ は{min(dpdT(twb_med) / GAMMA):.1f}〜{max(dpdT(twb_med) / GAMMA):.1f}"),
    ("02_theory.qmd", "約0.067 kPa/K", f"約{GAMMA:.3f} kPa/K"),
    ("02_theory.qmd", "気温と湿球温度の差は7.5〜13.0 K", f"気温と湿球温度の差は{ev.dT_wb.min():.1f}〜{ev.dT_wb.max():.1f} K"),
    ("02_theory.qmd", "65〜107秒", f"{phys.tau.min():.0f}〜{phys.tau.max():.0f}秒"),
    ("02_theory.qmd", "約2 g", f"約{1.006 * 5 / 2450 * 1000:.0f} g"),
    ("03_methods.qmd", "中央値35.5 ℃（32.5〜36.5 ℃）", f"中央値{f.Tin0.median():.1f} ℃（{f.Tin0.min():.1f}〜{f.Tin0.max():.1f} ℃）"),
    ("03_methods.qmd", "温水側の温度は36.0〜36.5 ℃", f"温水側の温度は{phys0.Tin.min():.1f}〜{phys0.Tin.max():.1f} ℃"),
    ("03_methods.qmd", "17回が2.5 m、3回が2.0 m、2回が1.5 m",
     f"{(ev.dist == 2.5).sum()}回が2.5 m、{(ev.dist == 2.0).sum()}回が2.0 m、{(ev.dist == 1.5).sum()}回が1.5 m"),
    ("03_methods.qmd", "残りの10回", f"残りの{ev.dist.isna().sum()}回"),
    ("03_methods.qmd", "5分（19回）または10分（13回）", f"5分（{(ev.dur_min == 5).sum()}回）または10分（{(ev.dur_min == 10).sum()}回）"),
    ("03_methods.qmd", "中央値で20.5分（13〜67分）", f"中央値で{gap.median():.1f}分（{gap.min():.0f}〜{gap.max():.0f}分）"),
    ("03_methods.qmd", "中央値で15分（8〜57分）", f"中央値で{off2on.median():.0f}分（{off2on.min():.0f}〜{off2on.max():.0f}分）"),
    ("03_methods.qmd", "9.71〜11.45 µV/(W/m²)", f"{S.min() * 1000:.2f}〜{S.max() * 1000:.2f} µV/(W/m²)"),
    ("03_methods.qmd", "気温28.4〜34.9 ℃、相対湿度23〜54%、湿球温度15.8〜26.9 ℃",
     f"気温{ev.Ta.min():.1f}〜{ev.Ta.max():.1f} ℃、相対湿度{ev.RH.min():.0f}〜{ev.RH.max():.0f}%、湿球温度{ev.Twb.min():.1f}〜{ev.Twb.max():.1f} ℃"),
    ("03_methods.qmd", "相対湿度が23〜25%", f"相対湿度が{ev[ev.date == '2025-09-22'].RH.min():.0f}〜{ev[ev.date == '2025-09-22'].RH.max():.0f}%"),
    ("03_methods.qmd", "8月の2日で約8 K、9/22 で約13 K",
     f"8月の2日で約{(med.Ta - twb_med)[:2].mean():.0f} K、9/22 で約{(med.Ta - twb_med)['2025-09-22']:.0f} K"),
    ("03_methods.qmd", "−2.0〜−11.1 W/m²", f"−{-ind.zero.max():.1f}〜−{-ind.zero.min():.1f} W/m²"),
    ("03_methods.qmd", "2日・9回", f"{ev[ev.date < '2025-09-01'].date.nunique()}日・{(ev.date < '2025-09-01').sum()}回"),
    ("04_processing.qmd", "23回のうち20回で", f"{len(late)}回のうち{((late.lag_on_s >= 11) & (late.lag_on_s <= 20)).sum()}回で"),
    ("04_processing.qmd", "+12.5〜+16 秒", f"+{lag[lag.index >= '2025-08-22'].min():.1f}〜+{lag[lag.index >= '2025-08-22'].max():.0f} 秒"),
    ("04_processing.qmd", "中央値 −100.5 秒", f"中央値 −{-lag['2025-08-18']:.1f} 秒"),
    ("04_processing.qmd", "32回×8位置で7,472点", f"{len(ev)}回×8位置で{len(mp):,}点"),
    ("04_processing.qmd", "32回×8位置の256行", f"{len(ev)}回×8位置の{len(f)}行"),
    ("04_processing.qmd", "+0.29 K（標準偏差 0.54 K、最大 1.5 K）しか違わなかった（32回",
     f"+{pl.mean():.2f} K（標準偏差 {pl.std():.2f} K、最大 {pl.abs().max():.1f} K）しか違わなかった（{len(pl)}回"),
    ("04_processing.qmd", "（噴霧前で7.4〜17.8 K）", f"（噴霧前で{f[front].Ts_minus_wb.min():.1f}〜{f[front].Ts_minus_wb.max():.1f} K）"),
    ("04_processing.qmd", "最大と最小の比は約1.18", f"最大と最小の比は約{S.max() / S.min():.2f}"),
    ("04_processing.qmd", "0.00971〜0.01145 mV/(W/m²)", f"{S.min():.5f}〜{S.max():.5f} mV/(W/m²)"),
    ("04_processing.qmd", "最大で約18%", f"最大で約{(S.max() / S.min() - 1) * 100:.0f}%"),
    ("04_processing.qmd", "8/18 第4回（開始 +102 秒）", f"8/18 第4回（開始 +{_lag('2025-08-18', 4, 'on'):.0f} 秒）"),
    ("04_processing.qmd", "8/22 第4回（開始 +141 秒）", f"8/22 第4回（開始 +{_lag('2025-08-22', 4, 'on'):.0f} 秒）"),
    ("04_processing.qmd", "（停止 −189 秒、−184 秒）", f"（停止 −{-_lag('2025-09-19', 1, 'off'):.0f} 秒、−{-_lag('2025-09-19', 4, 'off'):.0f} 秒）"),
]
# 生成した表（tables/*.md）は make_figs.py が CSV から直接作るので、ここでは照合しない。

# 報告書から引いた数値（報告書にその文字列があるか）
REPORT_CHECKS = [
    ("±15秒", "時刻補正（±15秒）"),
    ("湿球温度の約1 K", "湿球温度（±1 K）"),
    ("T2 がメモの約18秒後に反応", "メモ＋18秒"),
    ("容器側の熱抵抗 約0.03 m²K/W", "約0.03 m²K/W"),
    ("噴霧中の熱流束の日平均 約90〜210 W/m²", "約90〜210 W/m²"),
    ("9/26 の T2 が湿球温度より1〜2 K 低い", "1〜2 K 低く"),
    ("室温 約22 ℃", "約22 ℃"),
    ("GL240 20〜23 ℃", "20〜23 ℃"),
]

bad = 0
for fn, text, calc in CHECKS:
    body = TEXT.get(fn, "")
    if text not in body:
        print(f"[本文に無い] {fn}: {text}")
        bad += 1
    elif text != calc:
        print(f"[不一致] {fn}: 本文「{text}」 計算「{calc}」")
        bad += 1
for what, needle in REPORT_CHECKS:
    if needle not in REPORT:
        print(f"[報告書に無い] {what}: {needle}")
        bad += 1
print(f"照合 {len(CHECKS) + len(REPORT_CHECKS)} 項目、問題 {bad} 件")
sys.exit(1 if bad else 0)
