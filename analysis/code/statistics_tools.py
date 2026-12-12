"""当てはめと検定の道具（重み付き最小二乗、1日抜きの交差検証、日を単位にしたブートストラップ）

用語
  重み付き最小二乗 : 点ごとに重みを付けた最小二乗。この研究では「1つの系列（噴霧回 × 位置）の重みの合計が1」に
                     なるように重みを付ける。噴霧時間が長い回ほど点が多いので、そのままだと長い回が結果を左右するため。
  原点を通る比例   : q = h·x の形の当てはめ。重み付きなら h = Σw·x·q / Σw·x²。
  1日抜きの交差検証: 1日を丸ごと抜いて残りの日で係数を決め、抜いた日を予測する。これを全日について行い、
                     「まだ見ていない日を当てる力」を測る（同じ日の点は似るので、点を抜くより厳しい）。
  ワイルド・クラスター・ブートストラップ:
                     同じ日の回どうしは似ていて独立ではないので、日を1つのまとまり（クラスター）として扱う検定。
                     日の数が7と少ないので、Webb の6点の重みを使う。
"""
from __future__ import annotations

import itertools

import numpy as np
import pandas as pd


# ============================================================================
# 当てはめ
# ============================================================================
def weighted_least_squares(design_matrix, target, weights):
    """重み付き最小二乗の係数を返す。design_matrix は (点の数, 係数の数) の行列。"""
    # 各行に √重み をかけると、普通の最小二乗の問題になる
    sqrt_weights = np.sqrt(weights)
    return np.linalg.lstsq(design_matrix * sqrt_weights[:, None], target * sqrt_weights, rcond=None)[0]


def slope_through_origin(x, y, weights):
    """原点を通る重み付きの比例 y = slope·x の傾き：Σw·x·y / Σw·x²。"""
    return np.sum(weights * x * y) / np.sum(weights * x ** 2)


def weighted_r2_and_rmse(observed, predicted, weights):
    """重み付きの決定係数 R² と RMSE（二乗平均平方根誤差）を返す。"""
    error = observed - predicted
    mean_squared_error = np.average(error ** 2, weights=weights)
    variance = np.average((observed - np.average(observed, weights=weights)) ** 2, weights=weights)
    return 1 - mean_squared_error / variance, np.sqrt(mean_squared_error)


def leave_one_day_out_prediction(points: pd.DataFrame, make_design, days=None, per_position=True) -> pd.Series:
    """1日抜きの交差検証の予測値を返す。

    points       : 列 date（日付）, pos（位置 1〜8）, q（熱流束）, w（重み）を持つ表
    make_design  : 表を受け取り、説明変数の行列 (点の数, 係数の数) を返す関数。None を返すと「位置ごとの平均値」で予測する
    per_position : True なら位置ごとに別の係数、False なら全位置で共通の係数
    """
    days = sorted(points.date.unique()) if days is None else days
    prediction = pd.Series(np.nan, index=points.index)
    position_groups = [[p] for p in range(1, 9)] if per_position else [list(range(1, 9))]
    # 抜く日を1日ずつ選び、残りの日で係数を決めて、抜いた日を予測する
    for held_out_day in days:
        for positions in position_groups:
            train = points[(points.date != held_out_day) & points.pos.isin(positions)]
            test = points[(points.date == held_out_day) & points.pos.isin(positions)]
            if len(test) == 0 or len(train) == 0:
                continue
            design = make_design(train)
            if design is None:  # 位置ごとの平均値
                prediction[test.index] = np.average(train.q, weights=train.w)
            else:
                prediction[test.index] = make_design(test) @ weighted_least_squares(design, train.q.values, train.w.values)
    return prediction


# ============================================================================
# 日を単位にしたワイルド・クラスター・ブートストラップ
# ============================================================================
# Webb の6点の重み（平均0・分散1）。クラスター（日）の数が少ないときに、残差にかける
WEBB_WEIGHTS = np.array([-np.sqrt(1.5), -1.0, -np.sqrt(0.5), np.sqrt(0.5), 1.0, np.sqrt(1.5)])


def _cluster_robust_t(design, target, weights, cluster_ids, contrast, null_value=0.0):
    """重み付き最小二乗の係数の一次結合 contrast·β − null_value の、クラスターに頑健な t 値（CR1）と、係数 β を返す。"""
    sqrt_weights = np.sqrt(weights)
    design_w, target_w = design * sqrt_weights[:, None], target * sqrt_weights
    xtx_inverse = np.linalg.inv(design_w.T @ design_w)
    coefficients = xtx_inverse @ design_w.T @ target_w
    residuals = target_w - design_w @ coefficients
    # サンドイッチ型の分散：日ごとに「説明変数 × 残差」を足し合わせてから外積をとる（同じ日の中の残差の相関を許す）
    clusters = np.unique(cluster_ids)
    meat = np.zeros((design.shape[1], design.shape[1]))
    for cluster in clusters:
        in_cluster = cluster_ids == cluster
        score = design_w[in_cluster].T @ residuals[in_cluster]
        meat += np.outer(score, score)
    n_points, n_coefficients, n_clusters = len(target), design.shape[1], len(clusters)
    # クラスター数と点の数による小標本の補正（CR1）をかける
    covariance = (xtx_inverse @ meat @ xtx_inverse
                  * (n_clusters / (n_clusters - 1)) * ((n_points - 1) / (n_points - n_coefficients)))
    estimate = contrast @ coefficients - null_value
    return estimate / np.sqrt(contrast @ covariance @ contrast), coefficients


def wild_cluster_bootstrap_test(design, target, weights, cluster_ids, contrast, null_value=0.0, n_boot=None, seed=0):
    """帰無仮説 contrast·β = null_value の検定（帰無仮説を課した残差を日ごとに振る WCR 法）。

    クラスター（日）が7つなら、Webb の重みの組み合わせ 6^7 通りをすべて数え上げられる。
    n_boot を渡すとその回数だけ乱数で選ぶ（None なら全通り）。
    返す辞書：t（実際のデータの t 値）, p（p 値）, b（係数）, n（数えた組み合わせの数）
    """
    t_observed, coefficients = _cluster_robust_t(design, target, weights, cluster_ids, contrast, null_value)
    # 帰無仮説を課した当てはめ（ラグランジュ乗数による制約つき最小二乗）
    sqrt_weights = np.sqrt(weights)
    design_w, target_w = design * sqrt_weights[:, None], target * sqrt_weights
    xtx_inverse = np.linalg.inv(design_w.T @ design_w)
    unrestricted = xtx_inverse @ design_w.T @ target_w
    multiplier = (contrast @ unrestricted - null_value) / (contrast @ xtx_inverse @ contrast)
    restricted = unrestricted - xtx_inverse @ contrast * multiplier
    fitted_restricted = design @ restricted
    residuals_restricted = target - fitted_restricted
    # 日ごとに、帰無仮説の下の残差に同じ重み（Webb の6点のどれか）をかけて仮のデータを作り、t 値を計算し直す
    clusters = np.unique(cluster_ids)
    cluster_rows = [np.where(cluster_ids == cluster)[0] for cluster in clusters]
    rng = np.random.default_rng(seed)
    if n_boot is None:
        weight_choices = itertools.product(range(6), repeat=len(clusters))
    else:
        weight_choices = (rng.integers(0, 6, len(clusters)) for _ in range(n_boot))
    t_bootstrap = []
    for choice in weight_choices:
        target_star = fitted_restricted.copy()
        for cluster_index, rows in enumerate(cluster_rows):
            target_star[rows] += WEBB_WEIGHTS[choice[cluster_index]] * residuals_restricted[rows]
        t_bootstrap.append(_cluster_robust_t(design, target_star, weights, cluster_ids, contrast, null_value)[0])
    t_bootstrap = np.array(t_bootstrap)
    # p 値：仮のデータの |t| が、実際のデータの |t| 以上になった割合
    p_value = np.mean(np.abs(t_bootstrap) >= abs(t_observed))
    return dict(t=t_observed, p=p_value, b=coefficients, n=len(t_bootstrap))


# ============================================================================
# 湿球温度の式の速い集計（不確かさの計算とセンサーの対応の確認で、何千回もくり返すため）
# ============================================================================
def summarize_wetbulb_fit(heat_flux, sensor_temp, air_temp, wet_bulb_temp, weights, keep,
                          position_index, day_index, is_front, days, front_positions, with_daily_values=True) -> dict:
    """噴霧中の点から、q = h(Ts − Twb) と q = h(Ts − Ta) の当てはまりを一度に計算する（03_wetbulb_heat_transfer.py の
    2. と同じ重み付きの原点を通る比例と、位置ごとの1日抜きの交差検証）。ループで当てはめ直さず、
    位置 × 日ごとの和 Σw·x·q と Σw·x² から計算するので速い。

    引数はすべて点ごとの numpy の配列（keep は使う点の印、position_index は位置 − 1、day_index は日の番号）。
    返す辞書：
      R2_wb_前側 など : 1日抜きの R²（wb＝湿球温度の式、db＝気温の式）
      h_P1〜h_P8      : 位置ごとの h（全日）
      h_前側, h_後側  : 前側・後側をまとめた h
      h_前側_日_最小・最大 : 日ごとの h（前側まとめ）の範囲
      with_daily_values なら、さらに h_前側_<日付>（日ごとの h）と h_前側_日_変動係数
      dR2_前側, dR2_後側 : 湿球温度の式の R² − 気温の式の R²（正なら湿球温度の方がよく説明する）
    """
    k = keep
    n_days = len(days)
    out = {}
    for name, x in (("wb", sensor_temp - wet_bulb_temp), ("db", sensor_temp - air_temp)):
        # 位置 × 日ごとに Σw·x·q と Σw·x² を足し上げる（bincount で一度に計算する）
        cell = position_index[k] * n_days + day_index[k]
        sum_xy = np.bincount(cell, weights[k] * x[k] * heat_flux[k], minlength=8 * n_days).reshape(8, n_days)
        sum_xx = np.bincount(cell, weights[k] * x[k] ** 2, minlength=8 * n_days).reshape(8, n_days)
        # 1日抜きの h：その日を除いた和から求める
        h_leave_one_out = (sum_xy.sum(1, keepdims=True) - sum_xy) / (sum_xx.sum(1, keepdims=True) - sum_xx)  # (8, 日)
        prediction = h_leave_one_out[position_index[k], day_index[k]] * x[k]
        for side, selected in (("前側", is_front[k]), ("後側", ~is_front[k])):
            observed, w_side = heat_flux[k][selected], weights[k][selected]
            error = (heat_flux[k] - prediction)[selected]
            out[f"R2_{name}_{side}"] = 1 - np.sum(w_side * error ** 2) / np.sum(
                w_side * (observed - np.average(observed, weights=w_side)) ** 2)
        if name == "wb":
            # 全日の h（位置ごと・前側まとめ・後側まとめ）と、前側の日ごとの h
            h_by_position = sum_xy.sum(1) / sum_xx.sum(1)
            for p in range(8):
                out[f"h_P{p + 1}"] = h_by_position[p]
            front_rows = np.asarray(front_positions) - 1
            out["h_前側"] = sum_xy[front_rows].sum() / sum_xx[front_rows].sum()
            out["h_後側"] = sum_xy[[2, 3, 4, 5]].sum() / sum_xx[[2, 3, 4, 5]].sum()
            h_by_day = sum_xy[front_rows].sum(0) / sum_xx[front_rows].sum(0)
            if with_daily_values:
                for i, day in enumerate(days):
                    out[f"h_前側_{day}"] = h_by_day[i]
            out["h_前側_日_最小"], out["h_前側_日_最大"] = h_by_day.min(), h_by_day.max()
            if with_daily_values:
                out["h_前側_日_変動係数"] = h_by_day.std(ddof=1) / h_by_day.mean()
    out["dR2_前側"] = out["R2_wb_前側"] - out["R2_db_前側"]
    out["dR2_後側"] = out["R2_wb_後側"] - out["R2_db_後側"]
    return out
