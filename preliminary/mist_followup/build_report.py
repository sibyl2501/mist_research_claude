from pathlib import Path
import json
import pandas as pd

P=Path(__file__).resolve().parent;R=P/'results'
def load(n):return json.loads((R/(n+'_summary.json')).read_text())
tim=load('timing');his=load('history');en=load('energy');inn=load('inner')
relation=json.loads((R/'candidate_relation.json').read_text())
def md(headers,rows):
    return '\n'.join(['| '+' | '.join(headers)+' |','| '+' | '.join(['---']*len(headers))+' |']+['| '+' | '.join(map(str,r))+' |' for r in rows])
def read(n):return pd.read_csv(R/(n+'.csv'))
initial=read('initial_state_cv').set_index('model');proxy=read('GL820_proxy_cv').set_index('model')
causal=read('causal_rate_cv').set_index('model');shift=read('time_shift_common_cv').set_index('model')
def improvement(old,new):return (old-new)/old*100
labels={'M2':'元のM2','M2_plus_baseline_slope':'M2＋基準温度勾配','M2_plus_T0':'M2＋基準温度T₀','M2_plus_q0':'M2＋基準熱流束q₀','M2_plus_initial_state':'M2＋T₀とq₀','M2_plus_slope_initial':'M2＋勾配・T₀・q₀'}
t_initial=md(['式','係数数','RMSE W/m²','MAE W/m²'],[[labels[n],int(v.parameters),f'{v.rmse:.2f}',f'{v.mae:.2f}'] for n,v in initial.iterrows()])
plabel={'M1':'温度低下量のみ','M2':'元のM2','proxy_temp_difference':'仮の温度差変化のみ','M2_proxy_difference_rate':'仮の温度差変化＋速度','M2_plus_GL820_proxy':'M2＋GL820温度変化（係数別）'}
t_proxy=md(['式','係数数','RMSE W/m²','MAE W/m²'],[[lab,int(proxy.loc[n,'parameters']),f'{proxy.loc[n,"rmse"]:.2f}',f'{proxy.loc[n,"mae"]:.2f}'] for n,lab in plabel.items()])
old=read('initial_state_folds').query("model=='M2'").set_index('day')
new=read('initial_state_folds').query("model=='M2_plus_initial_state'").set_index('day')
pold=read('GL820_proxy_folds').query("model=='M2'").set_index('day')
pnew=read('GL820_proxy_folds').query("model=='M2_proxy_difference_rate'").set_index('day')
t_days=md(['検証日','元M2：全点','T₀・q₀追加：全点','元M2：GL820共通点','仮の温度差＋速度'],[[day,*[f'{x:.2f}' for x in [old.loc[day,'rmse'],new.loc[day,'rmse'],pold.loc[day,'rmse'],pnew.loc[day,'rmse']]]] for day in old.index])
foldtimes=read('effective_time_scale_by_fold');selected=read('nested_time_shift_selected')
t_shift=md(['式','RMSE W/m²'],[['同時刻の温度低下量のみ',f'{shift.loc["M1_current","rmse"]:.2f}'],['時間差を内側検証で選んだ温度のみ',f'{shift.loc["nested_time_shift","rmse"]:.2f}'],['同時刻の温度低下量＋速度',f'{shift.loc["M2_center","rmse"]:.2f}']])
t_causal=md(['温度の速度の作り方','RMSE W/m²'],[[lab,f'{causal.loc[n,"rmse"]:.2f}'] for n,lab in [('M2_center','前後の点を使う元の中心差分'),('M2_backward10','現在と10秒前'),('M2_backward30','現在と30秒前'),('M2_backward60','現在と60秒前'),('nested_backward','10・30・60秒から内側検証で選択')]])
coef=relation['coefficients']
text=f'''# ミスト服研究：追加解析の結果

2026年11月17日。2025年の既存記録に対する探索的な追加解析です。6日32噴霧回・8記録列対という元の対象を基本に、時間情報、初期状態、GL820温度、積算量、位置差を調べました。元の論文草稿の数値を上書きした改訂版ではありません。

## 結果の要点

- 開始前の温度T₀と熱流束q₀を両方加えた経験式で、RMSEは25.15から20.17W/m²へ低下しました。基準差分を取るだけでは初期状態の違いを十分に表せていなかった可能性があります。
- GL820の温度変化を使った仮の温度差変化と速度を組み合わせると、3係数のままRMSEは25.15から21.47W/m²へ低下しました。GL820の測点・時計同期は未確定で、物理的な熱伝達率の同定ではありません。
- 温度を一定時間ずらすだけでは、速度を含む式に届きませんでした。過去60秒の温度変化を使う方法は、検討した10・30・60秒の中では有利でした。
- 10分噴霧13回中11回で、後半5分の積算増分が前半5分より大きい結果でした。停止後5分にも基準を上回る積算値が30回中26回で残りました。
- P1・P2・P7・P8の平均応答は、P3・P4・P5・P6より32回全てで大きい結果でした。素材だけに原因を割り当てることはできません。

## 1．比較方法と評価範囲

元のv1.0と同じく、各系列の総重みを等しくし、1日を全て外した6分割交差検証で評価しました。検証日に使うのは、その日の温度経路や開始前の基準測定であり、その日の目的変数で係数を求めることはしません。基準熱流束は必要なので、温度計だけで絶対熱流束を完全に置き換える検証ではありません。

時間差と速度の窓幅を候補から選ぶ場合は、外側検証日のデータを選択に使わず、残る5日の中でさらに1日ずつ外して選びました。内側の指標も、各系列の平均二乗誤差を等しく平均して平方根を取ります。

各比較内で採用点を共通にしました。ただし、比較の目的ごとに必要な情報・端点条件が異なるため、別の表同士のRMSEをそのまま優劣比較しません。

| 比較 | 採用点数 | 主な条件 |
|---|---|---|
| 初期状態の追加 | 25,048 | 元の主解析と同じ全点 |
| GL820温度の追加 | 25,000 | GL820を−30・0・＋30秒で対応できる共通点 |
| 速度を過去情報から作る | 23,512 | 各系列の先頭60秒を外す |
| 温度の時間移動 | 15,832 | 各系列の両端180秒を外し、全候補で共通にする |
| 前回からの間隔 | 20,872 | 前の採用回が記録上存在する26回・208系列 |

今回の候補群と一部の追加比較は、既存結果を見た後の探索です。6日を何度も検討しているため、良かった式の最終性能を完全に独立に証明したものではありません。効果量の信頼区間や因果効果、有意差は推定していません。

## 2．初期状態は、何を追加すると役立つか

{t_initial}

T₀とq₀を両方加えた場合のRMSE低減は、元M2に対して{improvement(initial.loc['M2','rmse'],initial.loc['M2_plus_initial_state','rmse']):.1f}％です。T₀だけなら改善は小さく、q₀だけでは改善しませんでした。温度勾配を単純に足した場合も悪化しました。単に入力を増やせばよいという結果ではありません。

T₀とq₀の追加は、配置、接触、温まり方等と結び付いた初期状態を補う可能性があります。一方、T₀とq₀自体にも相関があり、q₀は目的変数Δq=q−q₀にも入ります。基準測定の誤差による数学的な結び付きもあり得るため、係数をそのまま物性値と解釈しません。

元M2の残差では、各日の最初の**採用回**6回が全体の18.75％の系列を占め、二乗誤差への寄与は約{100*his['first_trials']['share_of_squared_error']:.1f}％でした。その6回のRMSEは{his['first_trials']['rmse']:.2f}W/m²です。8月22日には別に推定扱いの先行回があるため、「最初の採用回」は必ずしもその日の最初の実操作ではありません。

イベント単位32回で、基準温度勾配の絶対値と元M2のRMSEのSpearman相関は約0.57でした。基準の不安定さは誤差の診断材料になりますが、単純な線形補正項として足して精度が上がるとは限らないことが分かりました。

## 3．GL820温度を加えると、関係式をどう整理できるか

6日分のGL820資料を読み込み、CH1〜8の温度を各秒で中央値にまとめ、u(t)としました。前後左右の列対応を推定して合わせる方法は使っていません。u(t)が目的とする内側測定面の代表温度か、GL840と時計同期しているかは未確認です。CH1〜8の読み込み欠測は0でした。詳細は `results/GL820_audit.csv` に保存しています。

各噴霧回の開始前180〜31秒のu中央値をu₀とし、Δu=u−u₀を作ります。外側の温度低下量θ=T₀−Tと足すと、

\\[
\\theta+\\Delta u=(u-T)-(u_0-T_0)
\\]

となります。測点が適切に対応していれば「内外温度差の基準からの変化」に相当し得る量です。現段階では**仮の温度差変化**と呼びます。

{t_proxy}

仮の温度差変化と速度の式は、元M2と同じ3係数です。ただし追加の温度記録を使っています。元M2に対しRMSEは{improvement(proxy.loc['M2','rmse'],proxy.loc['M2_proxy_difference_rate','rmse']):.1f}％小さくなりました。全採用点で再推定した候補式は、丸めて、

\\[
\\widehat{{\\Delta q''}}={coef[0]:.2f}+{coef[1]:.2f}(\\theta+\\Delta u)+{coef[2]:.2f}v
\\]

です。熱流束はW/m²、温度差はK、vはK/minです。これは全日係数による表示用の式で、上表の性能値は各検証日を除いた係数から求めています。

GL820の時刻を−30秒、＋30秒相当ずらして同じ3係数モデルを再計算したRMSEは、それぞれ{proxy.loc['M2_proxy_difference_m30','rmse']:.2f}、{proxy.loc['M2_proxy_difference_p30','rmse']:.2f}W/m²でした。比較対象の採用点は共通です。この範囲では改善が保たれましたが、時計が正しいことの証明にはなりません。最も小さい時刻ずれを正しい時計設定として採用してもいません。

### 日ごとの結果も確認する

{t_days}

RMSEの単位はW/m²です。左2列は25,048点、右2列はGL820共通25,000点での比較です。初期状態の追加は全日に一様に改善せず、GL820の候補式も全日で必ず改善するわけではありません。集約指標だけで適用範囲を広げないことが必要です。

## 4．速度項は、単なる時間差で代替できるか

元の式を Δq=b₀+bTθ+bv v とすると、係数比から時間の尺度

\\[
\\tau_{{\\mathrm{{eff}}}}=60\\frac{{b_v}}{{b_T}}={tim['effective_seconds_all']:.2f}\\ \\mathrm{{s}}
\\]

が得られます。1日ずつ外した係数では{foldtimes.effective_seconds.min():.2f}〜{foldtimes.effective_seconds.max():.2f}秒でした。この範囲は信頼区間ではなく、学習データが重なる6組の係数からの記述です。

θ(t+δ)を一次近似するとθ(t)+δ×dθ/dtとなるため、速度項が時間方向のずれを補っている可能性は考えられます。ただし約103秒を、実測したセンサー遅れや時計の誤設定量と同一視することはできません。約100秒の間に曲線が大きく曲がる場合、この一次近似も十分ではありません。

そこで−180〜＋180秒を10秒刻み、計37候補で調べました。正の値は「後の温度を同時刻の熱流束に対応させる」回顧的な計算です。各外側分割で内側検証が選んだ値は50〜80秒でした。

{t_shift}

時間移動だけでは温度のみの式より改善しますが、速度を含む元M2に届きませんでした。速度項の有用性を、全系列共通の一定時間差だけで置き換えることはできない、という今回の比較結果です。物理的な蓄熱とセンサー応答を分離できたわけではありません。

### 未来側の集約点を使わず、速度を作る

{t_causal}

10・30・60秒の候補から学習側だけで選ぶと、6分割全てで60秒が選ばれました。60秒は調べた範囲の上限なので、最適な時間幅を確定した結果ではありません。

直近60秒の温度変化を使う式は、将来側の集約点を使う中心差分に依存せず、少なくともこの比較では同程度以上の精度でした。ただし現在の10秒区間の中央値が確定するまで待つ必要があり、将来予測ではありません。GL820の仮の温度差と組み合わせた共通23,464点では、元M2が25.17、過去60秒速度との3係数式が21.15W/m²でした。

## 5．噴霧を続けた後半と、停止後の積算量

各系列の1秒熱流束から、開始前のq₀を引いた値を時間積分しました。負の値も保持します。面積当たりの基準比較量であり、ミスト単独の正味冷却効果や全身の放熱量ではありません。

10分噴霧13回について、同じ回の前半5分と後半5分を比較しました。8記録列対の単純平均を各回の記述値としています。これは面積による重み付けではありません。

| 項目 | 結果 |
|---|---|
| 前半5分の積算増分の中央値 | {en['first5_median_for10']:.2f} kJ/m² |
| 後半5分の積算増分の中央値 | {en['second5_median_for10']:.2f} kJ/m² |
| 各回で求めた「後半−前半」の中央値 | {en['paired_difference_median']:.2f} kJ/m² |
| 後半の方が大きい回 | {en['second5_greater_count']}/{en['ten_min_events']}回 |

この指標では、後半に積算熱流束増分が必ず落ちる傾向は見えませんでした。水の使用量や噴霧量を測っていないので、ミストの水利用効率が上がった・下がったという結論ではありません。基準ドリフトや装置の変化も影響し得ます。

停止後5分を完全に観測できた30回では、積算増分の中央値が{en['after5_median_kJ_m2']:.2f}kJ/m²、正だったのは{en['after5_positive_events']}/30回でした。同じ30回の噴霧中と停止後5分を合算した総和では、停止後部分が約{en['after5_fraction_of_pooled_mist_plus_after']*100:.1f}％でした。これは集計した基準比較積算量の配分であり、「冷却効果の23.5％が停止後」という一般的な比率ではありません。

停止後10分を完全に観測できたのは25回で、その中央値は{en['after10_median_kJ_m2']:.2f}kJ/m²でした。5分の結果とは対象回が異なります。打ち切られた区間を埋めたり、短い観測から10分の総量へ外挿したりしていません。

## 6．実験履歴と位置差から読めたこと

前の採用回からの間隔が分かる26回では、間隔と元M2のイベント別RMSEのSpearman相関は約0.09でした。今回の間隔記録だけから、濡れ残りが誤差の大きさを強く説明するとまでは言えません。一方、残差の平均的な偏りとは相関があり、実験順・初期状態等とも結び付くため、濡れ残りの因果効果は分離できません。

間隔を使える同じ26回でモデルを作り直すと、M2の20.91W/m²に対し、間隔追加20.42、間隔・既知の累積噴霧時間・基準勾配の追加20.03でした。全32回のM2の25.15との直接比較はしません。履歴は採用済みで時刻が確定した回に限り、推定扱い・未記載の操作や含水量を補ったものではありません。

P1・P2・P7・P8と、P3・P4・P5・P6の各回の平均応答差は、32回全てで前者が大きく、差の中央値は{his['spatial_difference_median']:.2f}W/m²でした。群は以前の結果を見て整理した探索的な分け方です。この前後ペア単位の平均は、後方の左右だけを入れ替えても変わりませんが、A/Bの意味や前後の物理的な向きが正しい証明にはなりません。

旧ラベルでは、Aは前側、Bは後側の応答が大きい配置です。まず噴霧に対する向き、素材の配置、接触、列対応を確認する価値があります。32回の大小関係を、32個の独立した素材比較の証拠とは扱いません。

## 7．次に確定させたいこと

1. GL820のCH1〜8がどの位置・層の温度か。今回の中央値を内側測定面の代理として使ってよいか。
2. GL820とGL840の時計の対応。数値的によく合う時刻差から、時計を確定しない。
3. A/B、前後、噴霧の向き、センサー極性・校正の対応。
4. 新しい日のデータを取る前に候補式と評価方法を固定し、最終確認に残す。

現時点では、**開始前の状態と、GL820で捉えた温度変化を加える方向が有望**です。単純な時間移動や基準勾配の追加だけで、元の式の限界が解消したわけではありません。

## 8．コード・ファイル・確認

コードは非公開の[GitHubリポジトリ](https://github.com/sibyl2501/mist-workwear-research)で確認できます。元論文の処理は `mist_reanalysis/`、今回の追加解析は `mist_followup/` に対応します。再計算に使う入力・温度キャッシュ・全出力は、別添の再現用データZIPをリポジトリ直下へ展開して使用します。

- `analyze_followup.py`：全追加解析。元の資料は読み取り、別フォルダへ結果を出力します。
- `verify_followup.py`：保存予測値からの系列等重み指標、内側選択、積算量の分割、元コード・GL820ファイルの照合、データキャッシュだけによる再現を確認します。
- `build_report.py`：結果CSV・JSONからこの結果メモを作ります。
- `results/candidate_relation.json`：新しい3係数式の全日係数。
- `results/*_cv.csv`、`*_folds.csv`：比較全体と日別の指標。
- `results/*_predictions.csv`：点ごとの未使用日推定。
- `results/*_selected.csv`、`*_inner_profiles.csv`：時間差・窓幅の学習側での選択。
- `results/energy_by_trace.csv`、`energy_by_event.csv`：積算量の全計算値。
- `results/GL820_audit.csv`：GL820のファイル、行数、時刻、ハッシュ、未確認事項。
- `results/verification.json`：独立に集計し直した指標等の確認結果。

元の分析は[論文草稿](https://chatgpt.com/library?file_id=libfile_29b714cbec7c81919e64bd579fb6f086&account_id=personal)と[解析一式](https://chatgpt.com/library?file_id=libfile_45d1cf79407c81918ce25e4b6c403a88&account_id=personal)を参照してください。モデル選択と検証を分離する背景は[scikit-learnの公式説明](https://scikit-learn.org/stable/auto_examples/model_selection/plot_nested_cross_validation_iris.html)、非定常熱収支の一般的な背景は[MITの教材](https://web.mit.edu/course/16/16.unified/www/FALL/thermodynamics/notes/node129.html)を参照しています。今回の数値はこれらの教材ではなく、実験記録と添付コードから計算しました。
'''
text=text.replace('\\[\n','$$\n').replace('\n\\]','\n$$')
(P/'followup_findings.md').write_text(text)
print('Wrote',len(text),'characters of reproducible findings.')
