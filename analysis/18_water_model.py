"""服の水の量を状態にもつ、外側の熱と水の時間変化モデル（2026-12-02）

目的：晴れた6日で決めた物理モデルで、曇りの 9/26 の「乾ききらない水の積み上がり」を予測できるか。

モデル（位置ごと、10秒きざみ）
  入力：センサー面の温度 Ts(t)（実測）、外気の気温 Ta と絶対湿度 xa（外気計）、
        全天日射量 G（気象庁 大阪、時別値を補間）、風速 V（気象庁 堺、10分値）、噴霧の有無 s(t)
  状態：服に残った水の量 m [kg/m²]
  服の外表面の温度 Tf は、熱容量が小さい（時定数 約10秒）ので、毎時刻の熱収支のつり合いから求める：
      (Ts − Tf)/R + (hc + hr)(Ta − Tf) + α G − w (hc/cp) L (xs(Tf) − xa) = 0
        hc = a V^0.6 + hf s(t)    … 対流（風の分＋噴霧中のファンの分。de Dear ら 1997 の形）
        hr = 5.5 W/(m²K)           … 放射（固定）
        w  = 1 − exp(−m/mw)        … 濡れている面積の割合
        蒸発はルイスの関係（hm = hc/cp）で表す
  水の収支： dm/dt = D s(t) − E,   E = w (hc/cp)(xs(Tf) − xa)（E ≥ 0）、0 ≤ m ≤ mmax（それ以上は流れ落ちる）
  センサーを通る熱流束： q = (Ts − Tf)/R + q_off
  位置ごとの未知数（6個）：R, a, hf, α, D, mw
  q_off は室内の基準測定で求めたゼロ点（10/24 と 10/28 の平均、`results/csv/indoor_phases.csv`）に固定する。
  mmax は 1000 g/m² に固定する（試しの当てはめで、水の量はこれよりずっと少なく、決まらなかったため）。

晴れの日の日射が「乾かす力」として効くことは、式の形（熱収支）から出てくる。
曇りの日に水が乾ききらずに積み上がるかどうかは、当てはめでは教えていない。

使い方：
  .venv/bin/python analysis/18_water_model.py fit          # 6日で当てはめ（多点スタート）→ results/csv/water_params_6d.csv
  .venv/bin/python analysis/18_water_model.py loo          # 6日の1日抜き → results/csv/water_params_loo.csv
  （評価と図は 19_water_eval.py）
"""
from __future__ import annotations

import sys
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd
from scipy.optimize import least_squares
from scipy.sparse import lil_matrix

from mistlib import REPO, read_env, read_gl840, psat_kpa

OUT = REPO / "results/csv"
D26 = "2025-09-26"
# 8/1 は噴霧が1回だけで、一日の中での水の量の変化を追えないので、このモデルには使わない（モデルは晴れの6日のまま。卒論 v.2 の 6-4節）
SKIP = {"2025-08-01"}
ON26 = [("12:41:23", "12:51:33"), ("12:53:35", "12:57:36"), ("13:05:25", "13:09:57"),
        ("13:17:29", "13:22:04"), ("13:41:17", "13:45:14"), ("14:03:24", "14:07:11")]
# 定数：L＝水の蒸発潜熱 [J/kg]、CP＝空気の比熱 [J/(kg·K)]、P_ATM＝大気圧 [kPa]、H_RAD＝放射の熱伝達率 [W/(m²K)]、DT＝時間きざみ [s]
L, CP, P_ATM, H_RAD, DT = 2.45e6, 1006.0, 101.325, 5.5, 10.0
NAMES = ["R", "a", "hf", "alpha", "D", "mw"]
# 探す範囲（R:m²K/W、a:W/(m²K)/(m/s)^0.6、hf:W/(m²K)、α:−、D:g/(m²·min)、mw:g/m²）
LO = np.array([0.005, 0.3, 0.0, 0.0, 0.0, 1.0])
HI = np.array([0.30, 20.0, 150.0, 0.5, 60.0, 400.0])
# BASE：当てはめの最初の値（物理的にありそうな値）
BASE = np.array([0.05, 6.0, 30.0, 0.05, 5.0, 30.0])
MMAX = 1.0  # kg/m²
# q_off：室内測定で求めた位置ごとのゼロ点（05_indoor.py の結果。10/24 と 10/28 の平均）
_ind = pd.read_csv(OUT / "indoor_phases.csv").drop_duplicates(["date", "pos"])
QOFF = _ind.groupby("pos").zero.mean().reindex(range(1, 9)).values  # W/m²（位置1〜8）


# 温度 T [°C] で飽和した空気の絶対湿度 [kg/kg]
def xs(T):
    ps = psat_kpa(T)
    return 0.622 * ps / (P_ATM - ps)


# 飽和絶対湿度の、温度による微分（ニュートン法で Tf を解くときに使う）
def dxs(T):
    ps = psat_kpa(T)
    dps = ps * 17.625 * 243.04 / (T + 243.04) ** 2
    return 0.622 * P_ATM * dps / (P_ATM - ps) ** 2


# ---------------------------------------------------------------- データ
# 噴霧区間の一覧（日 -> [(回, 開始, 停止)]）と、日ごとに外気計として使う温湿度計を返す。9/26 は検出した区間と C を使う
def spray_windows():
    f = pd.read_csv(OUT / "features.csv", parse_dates=["t_on", "t_off"]).drop_duplicates(["date", "run"])
    w = {d: list(zip(g.run, g.t_on, g.t_off)) for d, g in f.groupby("date")}
    w[D26] = [(k, pd.Timestamp(f"{D26} {a}"), pd.Timestamp(f"{D26} {b}")) for k, (a, b) in enumerate(ON26, 1)]
    amb = {d: g.amb.iloc[0] for d, g in f.groupby("date")}
    amb[D26] = "C"
    return w, amb


# 1日分の入力を10秒きざみでそろえる：Ts・q（8位置）、外気の Ta・xa、日射 G、風速 V、噴霧の有無 s
def load_day(date: str, windows, amb_key: str) -> dict:
    g = read_gl840(date).resample("10s").median()
    env = read_env(date)[amb_key].sort_index()
    t_first = min(t for _, t, _ in windows); t_last = max(t for _, _, t in windows)
    # 計算する区間：最初の噴霧の25分前（データがあれば）〜最後の噴霧の15分後
    t0 = max(g.index[0], env.index[0] - pd.Timedelta("2min"), t_first - pd.Timedelta("25min"))
    t1 = min(g.index[-1], t_last + pd.Timedelta("15min"))
    g = g[t0:t1].interpolate(limit=3).dropna()
    t = g.index
    # 外気計の値を10秒の時刻に合わせて補間し、相対湿度から絶対湿度 xa [kg/kg] を求める
    e = env[~env.index.duplicated()].reindex(env.index.union(t)).interpolate("time").ffill().bfill().reindex(t)
    Ta = e.air.values
    rh = np.clip(e.rh.values, 1, 100)
    pv = rh / 100 * psat_kpa(Ta)
    xa = 0.622 * pv / (P_ATM - pv)
    th = pd.read_csv(OUT / "jma_osaka_hourly.csv")  # 日射は大阪
    th["end"] = pd.to_datetime(th.date) + pd.to_timedelta(pd.to_numeric(th["時"], errors="coerce"), unit="h")
    th["G"] = pd.to_numeric(th["全天 日射量 (MJ/㎡)"], errors="coerce") * 1e6 / 3600
    Gs = th.set_index("end").G
    Gs = Gs.set_axis(Gs.index - pd.Timedelta("30min"))  # 1時間平均を区間の中央に置いて補間
    G = Gs.reindex(Gs.index.union(t)).interpolate("time").reindex(t).values
    t10 = pd.read_csv(OUT / "jma_sakai_10min.csv")  # 風は堺
    t10 = t10[t10["時分"] != "24:00"]
    t10["end"] = pd.to_datetime(t10.date + " " + t10["時分"])
    Vs = pd.to_numeric(t10.set_index("end")["風向・風速(m/s)_平均"], errors="coerce")
    # 10分値は区間の終わりの時刻なので、5分戻して区間の中央に置いてから補間する
    Vs = Vs[~Vs.index.duplicated()].set_axis(Vs[~Vs.index.duplicated()].index - pd.Timedelta("5min"))
    V = Vs.reindex(Vs.index.union(t)).interpolate("time").reindex(t).values
    # 噴霧中は s = 1、それ以外は 0
    s = np.zeros(len(t))
    for _, a, b in windows:
        s[(t >= a) & (t < b)] = 1.0
    Ts = np.vstack([g[f"T{j}"].values for j in range(1, 9)])
    q = np.vstack([g[f"q{j}"].values for j in range(1, 9)])
    # 風速は 0.2 m/s を下限にする（0 だと対流がなくなるため）
    return dict(date=date, t=t, Ts=Ts, q=q, Ta=Ta, xa=xa, G=np.nan_to_num(G), V=np.maximum(V, 0.2), s=s, windows=windows)


# 指定した日（なければ SKIP 以外の全日）の入力をまとめて読む
def load_all(dates=None) -> dict:
    w, amb = spray_windows()
    dates = dates or [d for d in sorted(w) if d not in SKIP]
    return {d: load_day(d, w[d], amb[d]) for d in dates}


# ---------------------------------------------------------------- シミュレーション
def unpack(theta: np.ndarray) -> dict:
    """theta: shape (8 位置, 6 未知数)。D・mw は単位を kg 系に直す"""
    th = {n: theta[:, i].astype(float) for i, n in enumerate(NAMES)}
    th["D"] = th["D"] / 1000 / 60
    th["mw"] = th["mw"] / 1000
    return th


# モデルを10秒ずつ進めて、8位置の熱流束 q を計算する（return_state なら、水の量 m と服の表面温度 Tf も返す）
def simulate(day: dict, theta: np.ndarray, return_state=False):
    th = unpack(theta)
    R, a, hf, al, D, mw = (th[k] for k in NAMES)
    mmax, qoff = MMAX, QOFF
    Ts, Ta, xa, G, V, s = day["Ts"], day["Ta"], day["xa"], day["G"], day["V"], day["s"]
    n = Ts.shape[1]
    # 最初は服が乾いている（m = 0）とし、Tf の最初の値は Ts − 2 °C とする
    m = np.zeros(8)
    Tf = Ts[:, 0] - 2.0
    qs = np.empty((8, n)); Ms = np.empty((8, n)); Tfs = np.empty((8, n))
    V06 = V ** 0.6
    for k in range(n):
        # この時刻の対流の熱伝達率（風の分＋噴霧中のファンの分）と、濡れている面積の割合
        hc = a * V06[k] + hf * s[k]
        w = 1.0 - np.exp(-m / mw)
        # ce：蒸発の係数（ルイスの関係で hc から求める）
        ce = w * hc * L / CP
        for _ in range(3):  # ニュートン法で Tf を解く
            x = xs(Tf)
            f = (Ts[:, k] - Tf) / R + (hc + H_RAD) * (Ta[k] - Tf) + al * G[k] - ce * (x - xa[k])
            fp = -1.0 / R - (hc + H_RAD) - ce * dxs(Tf)
            Tf = Tf - f / fp
        # 蒸発の速さ E [kg/(m²s)]（結露はさせないので 0 以上）
        E = np.maximum(w * hc / CP * (xs(Tf) - xa[k]), 0.0)
        # センサーを通る熱流束 = 内側から服の表面への伝導 + ゼロ点
        qs[:, k] = (Ts[:, k] - Tf) / R + qoff
        if return_state:
            Ms[:, k] = m; Tfs[:, k] = Tf
        # 水の量を進める：噴霧で D だけ増え、蒸発で E だけ減る（0〜mmax の範囲におさめる）
        m = np.clip(m + DT * (D * s[k] - E), 0.0, mmax)
    return (qs, Ms, Tfs) if return_state else qs


# ---------------------------------------------------------------- 当てはめ
# 全日の（計算 − 実測）を1列に並べて返す（least_squares が小さくする量）
def residuals(z, days):
    theta = from_z(z)
    r = []
    for d in days.values():
        r.append((simulate(d, theta) - d["q"]))  # (8, n)
    return np.concatenate(r, axis=1).ravel()  # 位置ごとに並ぶ（位置 j の行は j*N 〜）


def to_z(theta):  # 範囲 [LO, HI] を [0,1] に正規化して当てはめる
    return ((theta - LO) / (HI - LO)).ravel()


def from_z(z):
    return LO + z.reshape(8, len(NAMES)) * (HI - LO)


# ヤコビ行列のどこが0でないかを作る：位置 j の残差は、位置 j の未知数（6個）だけで決まる。
# これを教えると、least_squares の数値微分がずっと速くなる
def sparsity(days):
    N = sum(d["q"].shape[1] for d in days.values())
    S = lil_matrix((8 * N * 1, 8 * len(NAMES)), dtype=int)
    # residuals は (8, N_total) を ravel したもの：位置 j の行 = j*N .. (j+1)*N-1 になるよう並べ替えて返す
    for j in range(8):
        S[j * N:(j + 1) * N, j * len(NAMES):(j + 1) * len(NAMES)] = 1
    return S


# residuals と同じ計算（当てはめではこちらを使う）。(8, N) を ravel するので、位置ごとに残差が続けて並ぶ
def residuals_sorted(z, days):
    theta = from_z(z)
    blocks = [simulate(d, theta) - d["q"] for d in days.values()]  # 各 (8, n_d)
    return np.concatenate(blocks, axis=1).ravel()  # (8, N) を ravel → 位置ごとに連続


# 多点スタート：最初の値を変えて starts 回当てはめ、残差の2乗和（cost）がいちばん小さい結果を返す
def fit(days: dict, starts: int = 4, seed: int = 0, verbose=True):
    rng = np.random.default_rng(seed)
    S = sparsity(days)
    best = None
    # 物理的にありそうな初期値（R 0.05、風 a 6、ファン hf 30、α 0.05、D 5 g/m²/min、mw 30）
    base = np.tile(BASE, (8, 1))
    for k in range(starts):
        # 1回目は BASE から、2回目以降は BASE を 0.4〜2.5 倍の範囲でランダムに変えた値から始める
        th0 = base if k == 0 else np.clip(base * rng.uniform(0.4, 2.5, base.shape), LO + 1e-6, HI - 1e-6)
        t0 = time.time()
        # 未知数を [0, 1] に正規化した上で、範囲つきの非線形最小二乗（least_squares）で当てはめる
        res = least_squares(residuals_sorted, to_z(th0), bounds=(0, 1), jac_sparsity=S, args=(days,),
                            x_scale="jac", max_nfev=150, verbose=0)
        if verbose:
            print(f"  start {k}: cost {res.cost:.4g}  nfev {res.nfev}  {time.time() - t0:.0f}s", flush=True)
        if best is None or res.cost < best.cost:
            best = res
    return from_z(best.x), best


# 位置 × 未知数の表にする（fit 列に、どのデータで当てはめたかを書く）
def params_df(theta, tag):
    df = pd.DataFrame(theta, columns=NAMES)
    df.insert(0, "pos", range(1, 9)); df.insert(0, "fit", tag)
    return df


# 1日抜きの1回分：hold の日を除いた日で当てはめる（並列で動かすための関数）
def _loo_job(args):
    hold, train_dates = args
    days = load_all(train_dates)
    theta, res = fit(days, starts=3, verbose=False)
    return hold, theta, res.cost


if __name__ == "__main__":
    # コマンドラインの引数で動作を選ぶ：fit・loo・fit_sep・loo_sep・speed
    mode = sys.argv[1] if len(sys.argv) > 1 else "fit"
    # six：当てはめに使う晴れの6日（9/26 と SKIP の日を除く）
    six = [d for d in sorted(spray_windows()[0]) if d != D26 and d not in SKIP]
    if mode == "fit":
        days = load_all(six)
        print("データ点:", {d: v["q"].shape[1] for d, v in days.items()}, flush=True)
        t0 = time.time(); theta, res = fit(days, starts=int(sys.argv[2]) if len(sys.argv) > 2 else 4)
        print(f"完了 {time.time() - t0:.0f}s cost {res.cost:.4g}")
        df = params_df(theta, "6日")
        df.to_csv(OUT / "water_params_6d.csv", index=False)
        print(df.round(4).to_string(index=False))
    elif mode == "loo":
        # 6日のうち1日ずつ抜いて当てはめる。6つを並列に計算する
        jobs = [(h, [d for d in six if d != h]) for h in six]
        rows = []
        with ProcessPoolExecutor(max_workers=6) as ex:
            for hold, theta, cost in ex.map(_loo_job, jobs):
                print("抜いた日", hold, "cost", round(cost, 1), flush=True)
                rows.append(params_df(theta, f"抜き {hold}"))
        pd.concat(rows).to_csv(OUT / "water_params_loo.csv", index=False)
    elif mode in ("fit_sep", "loo_sep"):
        # 8月と9月で素材の対応が変わった可能性があるので、9月の晴れの4日だけで決める
        sep = [d for d in six if d.startswith("2025-09")]
        if mode == "fit_sep":
            days = load_all(sep)
            t0 = time.time(); theta, res = fit(days, starts=3)
            print(f"完了 {time.time() - t0:.0f}s cost {res.cost:.4g}")
            df = params_df(theta, "9月4日"); df.to_csv(OUT / "water_params_sep.csv", index=False)
            print(df.round(4).to_string(index=False))
        else:
            jobs = [(h, [d for d in sep if d != h]) for h in sep]
            rows = []
            with ProcessPoolExecutor(max_workers=4) as ex:
                for hold, theta, cost in ex.map(_loo_job, jobs):
                    print("抜いた日", hold, "cost", round(cost, 1), flush=True)
                    rows.append(params_df(theta, f"抜き {hold}"))
            pd.concat(rows).to_csv(OUT / "water_params_sep_loo.csv", index=False)
    # 1日分の計算にかかる時間を測る（確認用）
    elif mode == "speed":
        days = load_all(six[:1])
        th = np.tile(BASE, (8, 1))
        t0 = time.time(); q = simulate(days[six[0]], th); print("1日の計算", round(time.time() - t0, 3), "s", q.shape)
