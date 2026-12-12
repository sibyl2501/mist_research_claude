# 結論と課題 {#sec:conclusion}

## 結論 {#sec:c-main}

本研究では、37 ℃ 近傍の温水を循環させた容器に作業服素材を重ねた模擬装置を屋外に置き、ミストファンで噴霧したときの服の内側の熱流束と温度を測った。7日・33回の噴霧と、室内の基準測定2日のデータを解析し、次の結果を得た。

1. **ミストの噴霧によって、服の内側の熱流束は大きく増えた。** よく当たる位置（前側）では、噴霧中の熱流束が噴霧前より中央値で約93 W/m² 増え、当たりにくい位置（後側）の約5倍であった。熱流束は噴霧の開始直後に増え、センサー温度は数分かけて遅れて下がった。
2. **ミストを浴びた空気は、外気と同じ湿球温度を保った。** 気温が6 K 以上下がっても、湿球温度の差は平均0.3 K であった。十分に濡れた熱電対は、湿球温度付近まで下がった。
3. **本実験では、ミストがよく当たる位置の噴霧中の熱流束は、外気温を基準とする式より、外気の湿球温度を基準とする式でよく推定できた。** 湿球温度の式 $q = h(\Ts - \Twb)$ の係数は $h \approx 13$ W/(m²K) で、湿球温度が約16〜27 ℃ と異なる7日間で、日ごとの $h$ は10.8〜13.6 W/(m²K) に収まった。1日ずつ抜いた予測でも、7日すべてで外気温の式より誤差が小さかった。ただし、ミストを浴びた空気の気温を基準とする式とは区別できず（同じ6日での $R^2$ は0.37 と0.36）、気温と湿球温度を見分ける情報は、7日分の日ごとの違いだけから来ている。
4. **一方、実験条件の記録が残っていない9月26日（曇り）には、湿球温度を用いた式は実測値を大きく下回った。** よく当たる位置の噴霧中の熱流束は、実測156 W/m² に対して予測は約95 W/m² であった。その日の最初の噴霧は式とよく合い、2回目以降は噴霧前の熱流束が回を追って上がっていた。服に残った水が影響した可能性があるが、残った水の量は測っていない。
5. **噴霧を止めた後も、冷却は続いた。** 停止後10分間の追加の放熱は、噴霧中の追加の放熱の約半分であった。8月の2日間には、容器 A と B で止めた後の冷却の続き方に差が見られたが、2つの容器は素材とファンに対する位置の両方が違い、素材の効果とは決められない。
6. **測定値には装置の性質が含まれており、それを分けて評価できた。** 室内と屋外のデータから、容器側の熱抵抗（約0.02〜0.05 m²K/W）と熱容量（約1,900〜4,500 J/(m²K)、時定数65〜110秒）を求めた。噴霧前からの変化を回帰しただけの経験式は、ミストではなく、この装置の性質を表していた。

以上から、本実験の条件では、ミストで濡れた服を通る熱流束は、外気温より外気の湿球温度を基準にして見積もる方がよいと考えられる。この考え方に従えば、蒸し暑い日（湿球温度が高い日）ほど、ミストの効果は小さくなる。

## 本研究の限界と今後の課題 {#sec:c-future}

本研究には次の限界があり、それぞれに対応する課題が残されている。

1. **湿球温度の効果は、主に日ごとの違いから求めた。** 1日の中では湿球温度はほとんど変わらず、日によって風・日射・設置も違っていた。湿球温度の効果を日ごとの違いから切り離すには、同じ日の中で湿度だけを変える実験（たとえば、室内でミストを当てる実験）が必要である。
2. **服の表面での蒸発と、ミストで冷えた空気の効果を分けられなかった。** ミストを浴びた空気の気温を基準にした式とは、当てはまりが区別できなかった。服の外表面の温度を測れば、服の熱抵抗と、濡れた面から空気への熱伝達を分けて求められる。
3. **解析に使っていない曇りの 9/26 では、式が当てはまらなかった。** 服に残った水の量は測っておらず、曇りの日は1日だけで、実験条件の記録もない。本研究の式の妥当性は、晴れた7日間の中での交差検証でしか確かめられていない。噴霧の前後に素材の重さを量り、曇りの日や湿った日を含めて、実験条件を記録した確認用の日を前もって決めておく必要がある。
4. **容器 B の前後と、容器と素材の対応を、記録で確かめていない。** 前側の $h$ の値は容器 B の前後の分け方に左右され、容器 A・B の違いを素材の違いとして扱うこともできなかった。毎日の設置写真とセンサーのラベルの表を残し、同じ位置で素材だけを入れ替えて比べる必要がある。
5. **実験地点で風速と日射を測っていない。** 前側の回ごとのばらつき（$R^2$ 0.39 程度）は、風によるミストの当たり方の違いと考えられるが、確かめられなかった。実験地点で風速・風向と日射を測れば、$h$ の変化を説明できる可能性がある。
6. **熱流束の絶対値には不確かさがある。** 感度定数はラベルの値を使ったが校正の記録はなく、センサー自身の熱抵抗のために熱流束が小さく出ている可能性もある（[@sec:appB]）。センサーを校正すれば、$h$ の絶対値の幅を狭められる。
7. **噴霧と送風が一緒に止まった。** 停止直後の速い低下が、送風の停止とミストの停止のどちらによるのかを分けられなかった。送風を続けたまま噴霧だけを止める回や、送風だけの回を入れる必要がある。
8. **確かめた湿球温度の範囲は16〜27 ℃ である。** 日本の真夏の蒸し暑い日（湿球温度28 ℃ 以上）での効果を確かめる必要がある。また、間欠運転の効果は見積もりにとどまるので、実際の運転で直接測る必要がある。
9. **模擬装置である。** 人の体のように汗をかいたり、体温を調節したりはしない。結果を人の体にそのまま当てはめることはできない。

# 参考文献 {-}

Alduchov, O. A. and Eskridge, R. E. (1996): Improved Magnus form approximation of saturation vapor pressure, *Journal of Applied Meteorology*, 35(4), 601–609. https://doi.org/10.1175/1520-0450(1996)035\<0601:IMFAOS\>2.0.CO;2

Ducharme, M. B., Frim, J. and Tikuisis, P. (1990): Errors in heat flux measurements due to the thermal resistance of heat flux disks, *Journal of Applied Physiology*, 69(2), 776–784. https://doi.org/10.1152/jappl.1990.69.2.776

Farnham, C., Yuan, J. and Emura, K. (2025): Evaluation of the cooling effect of an outdoor misting fan for workers in hot environments wearing personal protective equipment (PPE), *Clean Technologies*, 7(1), 9. https://doi.org/10.3390/cleantechnol7010009

Havenith, G., Richards, M. G., Wang, X. et al. (2008): Apparent latent heat of evaporation from clothing: attenuation and "heat pipe" effects, *Journal of Applied Physiology*, 104(1), 142–149. https://doi.org/10.1152/japplphysiol.00612.2007

Havenith, G., Bröde, P., den Hartog, E. et al. (2013): Evaporative cooling: effective latent heat of evaporation in relation to evaporation distance from the skin, *Journal of Applied Physiology*, 114(6), 778–785. https://doi.org/10.1152/japplphysiol.01271.2012

Monteith, J. L. and Unsworth, M. H. (2013): *Principles of Environmental Physics*, 4th ed., Elsevier. https://doi.org/10.1016/C2010-0-66393-0

Nellis, G. and Klein, S. (2009): *Heat Transfer*, Cambridge University Press. https://doi.org/10.1017/CBO9780511841606

Steegen, S., Tuerlinckx, F., Gelman, A. and Vanpaemel, W. (2016): Increasing transparency through a multiverse analysis, *Perspectives on Psychological Science*, 11(5), 702–712. https://doi.org/10.1177/1745691616658637

Stull, R. (2011): Wet-bulb temperature from relative humidity and air temperature, *Journal of Applied Meteorology and Climatology*, 50(11), 2267–2269. https://doi.org/10.1175/JAMC-D-11-0143.1

Ulpiani, G. (2019): Water mist spray for outdoor cooling: a systematic review of technologies, methods and impacts, *Applied Energy*, 254, 113647. https://doi.org/10.1016/j.apenergy.2019.113647

厚生労働省労働基準局長（2025）：労働安全衛生規則の一部を改正する省令の施行等について（基発0520第6号）. https://www.mhlw.go.jp/content/001490909.pdf

環境省（2023）：まちなかの暑さ対策ガイドライン 令和4年度部分改訂版. https://www.wbgt.env.go.jp/pdf/city_gline/city_guideline_full.pdf

環境省（日付なし）：当サイトで提供する暑さ指数（WBGT）について, 環境省熱中症予防情報サイト（2026年11月30日閲覧）. https://www.wbgt.env.go.jp/wbgt_detail.php

# 謝辞 {-}

［要確認：指導教員、研究室の方々、実験に協力してくださった方々への謝辞］
