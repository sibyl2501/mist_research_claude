"""湿り空気の計算（飽和水蒸気圧、湿球温度、絶対湿度、エンタルピー）

卒論の主な解析は、湿球温度を Stull（2011）の近似式（wet_bulb_temperature）で求めている。
再解析では、気圧を入れて熱収支を解く厳密な湿球温度（wet_bulb_temperature_exact）とも比べる。

用語
  湿球温度   : 濡れた面が蒸発で冷えていける下限の温度。ミストで濡れた服の外側は、ここに近づく。
  絶対湿度   : 乾いた空気 1 kg あたりの水蒸気の量 [kg/kg(DA)]（DA = dry air、乾き空気）
  エンタルピー: 湿り空気 1 kg（乾き空気あたり）が持つ熱の量 [kJ/kg(DA)]。顕熱と潜熱の合計。
"""
from __future__ import annotations

import numpy as np
from scipy.optimize import brentq

STANDARD_PRESSURE_KPA = 101.325        # 標準の大気圧 [kPa]
DRY_AIR_SPECIFIC_HEAT = 1.006          # 乾き空気の定圧比熱 [kJ/(kg K)]
LATENT_HEAT_AT_0C = 2501.0             # 0 ℃ の水の蒸発潜熱 [kJ/kg]
WATER_VAPOR_SPECIFIC_HEAT = 1.86       # 水蒸気の定圧比熱 [kJ/(kg K)]
LIQUID_WATER_SPECIFIC_HEAT = 4.186     # 水の比熱 [kJ/(kg K)]


def saturation_vapor_pressure_kpa(temperature_c):
    """飽和水蒸気圧 [kPa]（Magnus–Tetens の式）。temperature_c は気温 [°C]（数値でも配列でもよい）。"""
    temperature_c = np.asarray(temperature_c, float)
    return 0.61094 * np.exp(17.625 * temperature_c / (temperature_c + 243.04))


def wet_bulb_temperature(temperature_c, relative_humidity):
    """湿球温度 [°C]（Stull 2011 の近似式。相対湿度 5〜99%、気温 −20〜50 ℃ で誤差 1 K 程度以内）。

    temperature_c: 気温 [°C]、relative_humidity: 相対湿度 [%]。気圧は標準の大気圧とみなしている。
    """
    t = np.asarray(temperature_c, float)
    rh = np.asarray(relative_humidity, float)
    return (t * np.arctan(0.151977 * np.sqrt(rh + 8.313659))
            + np.arctan(t + rh) - np.arctan(rh - 1.676331)
            + 0.00391838 * rh ** 1.5 * np.arctan(0.023101 * rh) - 4.686035)


def humidity_ratio(temperature_c, relative_humidity, pressure_kpa=STANDARD_PRESSURE_KPA):
    """絶対湿度 [kg/kg(DA)]。水蒸気の分圧 e = 飽和水蒸気圧 × 相対湿度 から、0.622 e / (p − e) で求める。"""
    vapor_pressure = saturation_vapor_pressure_kpa(temperature_c) * np.asarray(relative_humidity, float) / 100
    return 0.622 * vapor_pressure / (pressure_kpa - vapor_pressure)


def moist_air_enthalpy(temperature_c, humidity_ratio_kg_per_kg):
    """湿り空気の比エンタルピー [kJ/kg(DA)] = 乾き空気の顕熱 + 水蒸気の（潜熱 + 顕熱）。"""
    t = np.asarray(temperature_c, float)
    return DRY_AIR_SPECIFIC_HEAT * t + np.asarray(humidity_ratio_kg_per_kg, float) * (
        LATENT_HEAT_AT_0C + WATER_VAPOR_SPECIFIC_HEAT * t)


def saturated_air_enthalpy(temperature_c, pressure_kpa=STANDARD_PRESSURE_KPA):
    """温度 temperature_c で飽和した空気の比エンタルピー [kJ/kg(DA)]（濡れた面に接している空気）。"""
    return moist_air_enthalpy(temperature_c, humidity_ratio(temperature_c, 100.0, pressure_kpa))


def wet_bulb_temperature_exact(temperature_c, relative_humidity, pressure_kpa=STANDARD_PRESSURE_KPA):
    """熱力学的な湿球温度 [°C]。気圧を入れて、断熱飽和の熱収支を数値的に解く（1点ずつ計算する）。"""
    temperature_c, relative_humidity = float(temperature_c), float(relative_humidity)
    air_humidity = humidity_ratio(temperature_c, relative_humidity, pressure_kpa)
    air_enthalpy = moist_air_enthalpy(temperature_c, air_humidity)

    # 断熱飽和の熱収支：湿球温度 tw で飽和した空気のエンタルピーから、蒸発させた水が持ち込んだ分を引いた値が、
    # 元の空気のエンタルピーと等しくなる。balance(tw) = 0 となる tw を探す
    def balance(wet_bulb_c):
        saturated_humidity = humidity_ratio(wet_bulb_c, 100.0, pressure_kpa)
        return (moist_air_enthalpy(wet_bulb_c, saturated_humidity)
                - (saturated_humidity - air_humidity) * LIQUID_WATER_SPECIFIC_HEAT * wet_bulb_c - air_enthalpy)

    # 湿球温度は気温より低い範囲（気温 − 40 〜 気温）にあるので、その中で balance = 0 の解を
    # brentq（解のある区間を狭めていく方法）で求める
    return brentq(balance, temperature_c - 40, temperature_c + 1e-6)
