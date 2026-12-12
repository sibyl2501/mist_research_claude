"""Additional checks requested by independent methodological review."""
from pathlib import Path
import json
import numpy as np
import pandas as pd
from analysis import cross_validate,score,fit,MODELS,RAW

p=Path(__file__).resolve().parent/'results'
d=pd.read_csv(p/'binned_observations.csv');pred=pd.read_csv(p/'heldout_predictions.csv')
rows=[]
for key,g in pred.groupby(['phase','duration_s']):
    for m in MODELS:
        rows.append({'phase':key[0],'duration_s':key[1],'model':m,**score(g,g['pred_'+m].to_numpy())})
pd.DataFrame(rows).to_csv(p/'stratified_cv.csv',index=False)
front=d[d.channel.isin([1,2,5,6])].copy()
sc,_,co,fold=cross_validate(front)
sc.to_csv(p/'front_only_cv.csv',index=False)
acf=[]
for trace,g in pred.groupby('trace'):
    for m in ['M1','M2','M4']:
        r=(g.dq-g['pred_'+m]).to_numpy()
        acf.append({'trace':trace,'model':m,'lag10s_correlation':float(np.corrcoef(r[:-1],r[1:])[0,1])})
pd.DataFrame(acf).to_csv(p/'residual_autocorrelation.csv',index=False)
fold=pd.read_csv(p/'model_cv_by_day.csv')
cs=np.array([json.loads(s) for s in fold[fold.model=='M2'].coefficients])
stats=pd.read_csv(p/'event_channel_summary.csv')
env=pd.read_csv(p/'event_environment.csv')
summary={
 'theta_range':[float(d.theta.min()),float(d.theta.max())],
 'rate_range_K_min':[float(d.rate.min()),float(d.rate.max())],
 'theta_rate_corr':float(d[['theta','rate']].corr().iloc[0,1]),
 'M2_fold_coefficient_min':cs.min(axis=0).tolist(),
 'M2_fold_coefficient_max':cs.max(axis=0).tolist(),
 'front_only_cv':sc.to_dict('records'),'front_only_coefficients':co['M2'],
 'residual_M2_acf10s_median':float(pd.DataFrame(acf).query("model=='M2'").lag10s_correlation.median()),
 'event_duration_counts':env.duration_min.value_counts().to_dict(),
 'air_range_event_medians':[float(env.air_C_median.min()),float(env.air_C_median.max())],
 'RH_range_event_medians':[float(env.RH_pct_median.min()),float(env.RH_pct_median.max())],
 'negative_end_temperature_drop_count':int((stats.end_theta<0).sum()),
 'M1_to_M2_rmse_reduction_pct':100*(1-float(pd.read_csv(p/'model_cv.csv').query("model=='M2'").rmse.iloc[0])/float(pd.read_csv(p/'model_cv.csv').query("model=='M1'").rmse.iloc[0]))}
(p/'diagnostics.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2))
print(json.dumps(summary,ensure_ascii=False,indent=2))
