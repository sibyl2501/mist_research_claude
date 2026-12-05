"""再解析（2026-12-05〜）で共通に使う関数

卒論 v.2 の解析（01〜23）は変えずに、評価資料「ミスト服研究_分析と考察の体系化と評価」の
改善策 A2〜A5 を確かめるための追加の解析で使う。出力のファイル名はすべて re_ で始める。

- 湿り空気の厳密な計算（気圧を入れた熱力学的な湿球温度、エンタルピー）
- 重み付き最小二乗と、位置ごとの1日抜き交差検証
- 日を単位にしたワイルド・クラスター・ブートストラップ
"""
from __future__ import annotations

import itertools

import numpy as np
import pandas as pd
from scipy.optimize import brentq

from mistlib import REPO, psat_kpa

OUT = REPO / "results/csv"
FIG = REPO / "results/figures/reanalysis"
FRONT, BACK = [1, 2, 7, 8], [3, 4, 5, 6]
MAIN7 = ["2025-08-01", "2025-08-18", "2025-08-22", "2025-09-06", "2025-09-19", "2025-09-22", "2025-09-27"]
D26 = "2025-09-26"
# 9/26 の噴霧区間（11_checks.py・15_baseline_models.py と同じ。熱流束の跳ねから検出）
ON26 = [("12:41:23", "12:51:33"), ("12:53:35", "12:57:36"), ("13:05:25", "13:09:57"),
        ("13:17:29", "13:22:04"), ("13:41:17", "13:45:14"), ("14:03:24", "14:07:11")]

CP = 1.006   # 乾き空気の定圧比熱 [kJ/(kg K)]
L0 = 2501.0  # 0 ℃ の蒸発潜熱 [kJ/kg]
CPV = 1.86   # 水蒸気の定圧比熱 [kJ/(kg K)]
CW = 4.186   # 水の比熱 [kJ/(kg K)]


# ---------------- 湿り空気 ----------------
def humidity_ratio(T, rh, p_kpa=101.325):
    """絶対湿度 [kg/kg(DA)]"""
    e = psat_kpa(T) * np.asarray(rh, float) / 100
    return 0.622 * e / (p_kpa - e)


def enthalpy(T, W):
    """湿り空気の比エンタルピー [kJ/kg(DA)]"""
    T = np.asarray(T, float)
    return CP * T + np.asarray(W, float) * (L0 + CPV * T)


def enthalpy_sat(T, p_kpa=101.325):
    """温度 T で飽和した空気の比エンタルピー [kJ/kg(DA)]（濡れた面に接する空気）"""
    return enthalpy(T, humidity_ratio(T, 100.0, p_kpa))


def wet_bulb_exact(T, rh, p_kpa=101.325):
    """熱力学的な湿球温度 [℃]（断熱飽和の熱収支を解く。気圧を入れる）"""
    T, rh = float(T), float(rh)
    W = humidity_ratio(T, rh, p_kpa)
    h = enthalpy(T, W)

    def f(tw):
        ws = humidity_ratio(tw, 100.0, p_kpa)
        return enthalpy(tw, ws) - (ws - W) * CW * tw - h

    return brentq(f, T - 40, T + 1e-6)


# ---------------- 当てはめ ----------------
def wls(X, y, w):
    """重み付き最小二乗。X は (n, k)"""
    sw = np.sqrt(w)
    return np.linalg.lstsq(X * sw[:, None], y * sw, rcond=None)[0]


def r2_rmse(y, p, w):
    e = y - p
    mse = np.average(e ** 2, weights=w)
    var = np.average((y - np.average(y, weights=w)) ** 2, weights=w)
    return 1 - mse / var, np.sqrt(mse)


def lodo_predict(M, design, days=None, by_pos=True):
    """位置ごとの係数で、1日抜きの交差検証の予測値を返す。
    design(df) -> (n, k) の説明変数の行列。M は列 date, pos, q, w を持つ。"""
    days = sorted(M.date.unique()) if days is None else days
    pred = pd.Series(np.nan, index=M.index)
    groups = [[j] for j in range(1, 9)] if by_pos else [list(range(1, 9))]
    for day in days:
        for grp in groups:
            tr = M[(M.date != day) & M.pos.isin(grp)]
            te = M[(M.date == day) & M.pos.isin(grp)]
            if len(te) == 0 or len(tr) == 0:
                continue
            X = design(tr)
            if X is None:  # 位置ごとの平均値
                pred[te.index] = np.average(tr.q, weights=tr.w)
            else:
                pred[te.index] = design(te) @ wls(X, tr.q.values, tr.w.values)
    return pred


# ---------------- 日を単位にしたワイルド・クラスター・ブートストラップ ----------------
WEBB = np.array([-np.sqrt(1.5), -1.0, -np.sqrt(0.5), np.sqrt(0.5), 1.0, np.sqrt(1.5)])


def _cluster_t(X, y, w, cl, R, r0=0.0):
    """重み付き最小二乗の係数の一次結合 R·β − r0 の、クラスターに頑健な t 値（CR1）"""
    sw = np.sqrt(w)
    Xw, yw = X * sw[:, None], y * sw
    XtX_inv = np.linalg.inv(Xw.T @ Xw)
    b = XtX_inv @ Xw.T @ yw
    u = yw - Xw @ b
    G = np.unique(cl)
    meat = np.zeros((X.shape[1], X.shape[1]))
    for g in G:
        s = cl == g
        sg = Xw[s].T @ u[s]
        meat += np.outer(sg, sg)
    n, k, g = len(y), X.shape[1], len(G)
    V = XtX_inv @ meat @ XtX_inv * (g / (g - 1)) * ((n - 1) / (n - k))
    est = R @ b - r0
    return est / np.sqrt(R @ V @ R), b


def wild_cluster_test(X, y, w, cl, R, r0=0.0, n_boot=None, seed=0):
    """H0: R·β = r0 の検定。帰無仮説を課した残差（WCR）を、日ごとに Webb の6点の重みで振る。
    クラスター数が7なら 6^7 通りすべてを数え上げられるが、ここでは n_boot 回の乱数（None なら全通り）。"""
    t_obs, b = _cluster_t(X, y, w, cl, R, r0)
    # 帰無仮説を課した当てはめ（ラグランジュ乗数による制約つき最小二乗）
    sw = np.sqrt(w)
    Xw, yw = X * sw[:, None], y * sw
    A = Xw.T @ Xw
    Ai = np.linalg.inv(A)
    bu = Ai @ Xw.T @ yw
    lam = (R @ bu - r0) / (R @ Ai @ R)
    br = bu - Ai @ R * lam
    fit_r = X @ br
    res_r = y - fit_r
    G = np.unique(cl)
    idx = [np.where(cl == g)[0] for g in G]
    rng = np.random.default_rng(seed)
    if n_boot is None:
        combos = itertools.product(range(6), repeat=len(G))
    else:
        combos = (rng.integers(0, 6, len(G)) for _ in range(n_boot))
    ts = []
    for c in combos:
        ystar = fit_r.copy()
        for gi, ii in enumerate(idx):
            ystar[ii] += WEBB[c[gi]] * res_r[ii]
        ts.append(_cluster_t(X, ystar, w, cl, R, r0)[0])
    ts = np.array(ts)
    p = np.mean(np.abs(ts) >= abs(t_obs))
    return dict(t=t_obs, p=p, b=b, n=len(ts))
