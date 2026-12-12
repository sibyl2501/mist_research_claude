"""Generate result tables and PGFPlots sources directly from audited results."""
from pathlib import Path
import json
import numpy as np
import pandas as pd

P=Path(__file__).resolve().parent; R=P/'results'; T=P/'tables';T.mkdir(exist_ok=True)
s=json.loads((R/'summary.json').read_text());dg=json.loads((R/'diagnostics.json').read_text())

def table(name,header,rows,align):
    text='\\begin{tabular}{'+align+'}\n\\toprule\n'+' & '.join(header)+r' \\'+'\n\\midrule\n'
    text+='\n'.join(' & '.join(map(str,row))+r' \\' for row in rows)
    text+='\n\\bottomrule\n\\end{tabular}\n';(T/name).write_text(text)

cv=pd.read_csv(R/'model_cv.csv')
names=['基準値を維持','温度低下量','温度低下量＋変化速度','M2＋噴霧状態','位置別M3']
table('cv.tex',['モデル','説明変数','係数数','RMSE','MAE',r'$R^2$'],
 [[r.model,names[i],r.parameters,f'{r.rmse:.2f}',f'{r.mae:.2f}',f'{r.r2:.3f}'] for i,r in cv.iterrows()],'llrrrr')
fold=pd.read_csv(R/'model_cv_by_day.csv');rows=[]
for date,g in fold.groupby('heldout_date'):
    gs=g.set_index('model');rows.append([date[5:].replace('-','/'),*[f'{gs.loc[m,"rmse"]:.2f}' for m in ['M1','M2','M3','M4']],f'{gs.loc["M2","r2"]:.3f}'])
table('day_cv.tex',['検証日','M1','M2','M3','M4',r'M2の$R^2$'],rows,'lrrrrr')

aud=pd.read_csv(R/'source_audit.csv');rows=[]
for _,a in aud.iterrows():
    rows.append([a.date[5:].replace('-','/'),f'{a.rows:,}',a.start_original[5:10].replace('-','/'),int(a.date_offset_days),'再構成' if a.seconds_reconstructed else '保持','対象' if a.date not in ['2025-07-21','2025-08-01'] else '保留'])
table('audit.tex',['実験日','点数','ロガー日付','日付差（日）','秒時刻','主解析'],rows,'lrlrll')

ev=pd.read_csv(R/'event_environment.csv');rows=[]
for date,g in ev.groupby('date'):
    counts=g.duration_min.value_counts();rows.append([date[5:].replace('-','/'),len(g),int(counts.get(5,0)),int(counts.get(10,0)),f'{g.air_C_median.median():.2f}',f'{g.RH_pct_median.median():.1f}'])
table('days.tex',['実験日','回数','5分','10分',r'C系列温度（$^\circ$C）','C系列湿度（％）'],rows,'lrrrrr')

stat=pd.read_csv(R/'event_channel_summary.csv');rows=[]
for j,g in stat.groupby('channel'):
    rows.append([f'P{j}',f'{g.mean_dq_mist.median():.2f}',f'{g.mean_dq_mist.quantile(.25):.2f}--{g.mean_dq_mist.quantile(.75):.2f}',f'{g.end_theta.median():.2f}'])
table('channels.tex',['記録列対',r'噴霧中平均$\Delta q^{\prime\prime}$の中央値','四分位範囲',r'終了前温度低下量'],rows,'lrrr')
rows=[]
b=s['coefficients']['M4']
for j in range(8):rows.append([f'P{j+1}',*[f'{x:.2f}' for x in b[j*4:j*4+4]]])
table('coefficients.tex',['記録列対',r'$b_0$',r'$b_T$',r'$b_v$',r'$b_M$'],rows,'lrrrr')

sens=pd.read_csv(R/'sensitivity.csv');rows=[]
labels={'onset_minus_30s':'噴霧時刻を30秒早める','onset_plus_30s':'噴霧時刻を30秒遅らせる','20s_bin':'20秒中央値','inferred_822_run1':'8/22第1回を追加','rear_label_swap':'後方の温度左右を交換','baseline_slope_le_0.1':r'基準区間の温度勾配$\leq0.1$ K/min'}
for name in labels:
    z=sens[sens.scenario==name].set_index('model');rows.append([labels[name],int(z.loc['M2','n_traces']),*[f'{z.loc[m,"rmse"]:.2f}' for m in ['M1','M2','M4']]])
front=pd.read_csv(R/'front_only_cv.csv').set_index('model')
rows.append(['前方4列対のみ',128,*[f'{front.loc[m,"rmse"]:.2f}' for m in ['M1','M2','M4']]])
table('sensitivity.tex',['解析条件','系列数','M1','M2','M4'],rows,'lrrrr')

rec=pd.read_csv(R/'recovery_model_comparison.csv');wins=rec.loc[rec.groupby('trace').test_rmse_K.idxmin()].model.value_counts();rows=[]
for name,label in [('linear','直線'),('log','対数'),('exponential','指数')]:
    z=rec[rec.model==name].test_rmse_K
    rows.append([label,f'{z.median():.3f}',f'{z.quantile(.25):.3f}--{z.quantile(.75):.3f}',int(wins[name])])
table('recovery.tex',['モデル','検証RMSEの中央値（K）','四分位範囲（K）','最小誤差の系列数'],rows,'lrrr')

strata=pd.read_csv(R/'stratified_cv.csv');rows=[]
for _,r in strata[strata.model=='M2'].iterrows():rows.append(['噴霧中' if r.phase=='mist' else '停止後',int(r.duration_s/60),f'{r.rmse:.2f}',f'{r.mae:.2f}',f'{r.r2:.3f}'])
table('strata.tex',['段階','噴霧時間（分）','RMSE','MAE',r'$R^2$'],rows,'lrrrr')

rows=[]
for _,e in ev.iterrows():
    rows.append([e.date[5:].replace('-','/'),int(e.run),str(e.start),str(e.end),int(e.duration_min),str(e.distance_m) if pd.notna(e.distance_m) else '未記載'])
table('events.tex',['日付','回','開始','停止','分','距離（m）'],rows,'lrlrrl')

# Short non-overlapping export for figures; PGFPlots draws publication PDFs.
cv.assign(pos=np.arange(1,6)).to_csv(R/'figdata'/'cv.csv',index=False)
dd=fold.pivot(index='heldout_date',columns='model',values='rmse').reset_index();dd['pos']=np.arange(1,7);dd.to_csv(R/'figdata'/'cv_days.csv',index=False)

vars={
 'Bzero':s['coefficients']['M2'][0], 'Btheta':s['coefficients']['M2'][1], 'Brate':s['coefficients']['M2'][2],
 'RMSEone':cv.loc[cv.model=='M1','rmse'].iloc[0],'RMSEtwo':cv.loc[cv.model=='M2','rmse'].iloc[0],
 'Rtwo':cv.loc[cv.model=='M2','r2'].iloc[0], 'Improve':dg['M1_to_M2_rmse_reduction_pct']}
(T/'numbers.tex').write_text('\n'.join(f'\\newcommand{{\\{k}}}{{{v:.2f}}}' for k,v in vars.items()))
print('Generated',len(list(T.glob('*.tex'))),'tables/number sources')
