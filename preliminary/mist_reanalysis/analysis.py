#!/usr/bin/env python3
"""2025ミスト服: auditable, retrospective temperature/heat-flux reanalysis.

Requires numpy, pandas, openpyxl. Source files are read only. No measurements
are inferred from figures. Run: python analysis.py --source /path/2025ミスト服
"""
from pathlib import Path
import argparse, csv, io, json, hashlib, platform
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
S = np.array([.00978,.00985,.01145,.00985,.00971,.01073,.01056,.00975])
TLABEL = ['A前左','A前右','A後右','A後左','B前左','B前右','B後右','B後左']
QLABEL = ['A前左','A前右','A後左','A後右','B前左','B前右','B後左','B後右']
RAW = {
 '2025-07-21':'250721☆/250721-125157.CSV',
 '2025-08-01':'250801☆/250801-140051.CSV',
 '2025-08-18':'250818☆/250818-120548.CSV',
 '2025-08-22':'250822☆/250822-121425.CSV',
 '2025-09-06':'250906☆/250906_outside_py.xlsx',
 '2025-09-19':'250919☆/250919-111929.CSV',
 '2025-09-22':'250922☆/250922-125649.CSV',
 '2025-09-27':'250927☆/250927-123540.CSV'}

def num(x):
    try: return float(str(x).replace(' ','').replace('\u3000',''))
    except (ValueError,TypeError): return np.nan

def read_rows(f):
    if f.suffix.lower()=='.xlsx':
        import openpyxl
        w=openpyxl.load_workbook(f,read_only=True,data_only=True)
        rows=list(w.worksheets[0].values); w.close(); return rows,'xlsx'
    raw=f.read_bytes()
    for enc in ['utf-8-sig','cp932','utf-16']:
        try: return list(csv.reader(io.StringIO(raw.decode(enc)))),enc
        except UnicodeDecodeError: pass
    raise ValueError(f'Cannot decode {f}')

def read_logger(f,date):
    rows,enc=read_rows(f)
    h=next(i for i,r in enumerate(rows) if r and str(r[0])=='番号')
    meta={str(r[0]):list(r[1:4]) for r in rows[:h] if r and r[0] is not None}
    body=[r for r in rows[h+2:] if r and np.isfinite(num(r[0]))]
    ix=np.array([int(num(r[0])) for r in body])
    assert np.all(np.diff(ix)==1), f'non-consecutive source row numbers: {f}'
    original=pd.to_datetime([r[1] for r in body])
    # Dates are normalized by the folder + independent diary/environment date.
    # Original timestamps remain in the normalized CSV and the audit table.
    corrected=pd.DatetimeIndex([pd.Timestamp(date)+pd.Timedelta(hours=t.hour,minutes=t.minute,seconds=t.second,microseconds=t.microsecond) for t in original])
    reconstructed=False
    if corrected.duplicated().any():
        assert date=='2025-09-22','Unexpected duplicated timestamps'
        start=pd.Timestamp(str(meta['開始時刻'][0])+' '+str(meta['開始時刻'][1]))
        start=pd.Timestamp(date)+pd.Timedelta(hours=start.hour,minutes=start.minute,seconds=start.second)
        corrected=pd.DatetimeIndex(start+pd.to_timedelta(ix-ix[0],unit='s'))
        reconstructed=True
    d=pd.DataFrame(index=corrected)
    for j in range(8):
        d[f'T{j+1}']=[num(r[3+2*j]) for r in body]
        d[f'V{j+1}']=[num(r[4+2*j]) for r in body]
        d[f'q{j+1}']=d[f'V{j+1}']/S[j]
    assert (np.diff(d.index.asi8)==10**9).all(),f'not 1s regular: {f}'
    audit={'date':date,'file':str(f),'sha256':hashlib.sha256(f.read_bytes()).hexdigest(),
      'encoding':enc,'rows':len(d),'start_original':str(original[0]),'end_original':str(original[-1]),
      'start_corrected':str(d.index[0]),'end_corrected':str(d.index[-1]),
      'date_offset_days':(original[0].normalize()-pd.Timestamp(date)).days,
      'seconds_reconstructed':reconstructed,
      'missing_T':int(d.filter(regex='^T').isna().sum().sum()),
      'missing_q':int(d.filter(regex='^q').isna().sum().sum())}
    return d,audit,original

def read_environment(source,date):
    f=source/(pd.Timestamp(date).strftime('%y%m%d')+'☆')/(pd.Timestamp(date).strftime('%y%m%d')+'C.csv')
    rows,_=read_rows(f)
    d=pd.DataFrame({'time':pd.to_datetime([r[0] for r in rows[3:] if r and r[0]]),
                    'air':[num(r[2]) for r in rows[3:] if r and r[0]],
                    'rh':[num(r[3]) for r in rows[3:] if r and r[0]]}).set_index('time')
    return d

def load_events():
    ev=pd.read_csv(HERE/'events.csv',keep_default_na=False)
    for i,r in ev.iterrows():
        ev.loc[i,'id']=r['date'].replace('-','')+f"_{int(r['run']):02}"
    return ev

def make_traces(days,events,bin_s=10,shift=0,include_inferred=False,swap_rear=False):
    allrows=[]; stats=[]; exclusions=[]
    chosen=events[(events.include_main==1) | ((events.confidence=='inferred') & include_inferred)]
    for _,e in chosen.iterrows():
        raw=days[e.date]
        start=pd.Timestamp(e.date+' '+e.start)+pd.Timedelta(seconds=shift)
        end=pd.Timestamp(e.date+' '+e.end)+pd.Timedelta(seconds=shift)
        next_starts=[pd.Timestamp(x.date+' '+x.start)+pd.Timedelta(seconds=shift) for _,x in events.iterrows() if x.date==e.date and x.start and pd.Timestamp(x.date+' '+x.start)>pd.Timestamp(e.date+' '+e.start)]
        stop=min(end+pd.Timedelta(seconds=600),raw.index[-1],min(next_starts)-pd.Timedelta(seconds=60) if next_starts else raw.index[-1])
        base=raw.loc[start-pd.Timedelta(seconds=180):start-pd.Timedelta(seconds=31)]
        if len(base)<120:
            exclusions.append({'event':e.id,'channel':0,'reason':'baseline coverage <120s'}); continue
        # half-open 10s bins anchored to mist onset; no rows counted twice.
        sel=raw.loc[(raw.index>=start)&(raw.index<stop)].copy()
        b=((sel.index-start).total_seconds()//bin_s).astype(int)
        means=sel.groupby(b).median(numeric_only=True)
        counts=sel.groupby(b).count()
        for j in range(8):
            tj=([0,1,3,2,4,5,7,6][j] if swap_rear else j)
            qbase=float(base[f'q{j+1}'].median()); tbase=float(base[f'T{tj+1}'].median())
            qraw=sel[f'q{j+1}']; traw=sel[f'T{tj+1}']
            if not np.isfinite(qbase+tbase) or qraw.std()<.05:
                exclusions.append({'event':e.id,'channel':j+1,'reason':'missing or flat heat-flux signal'});continue
            trace_id=e.id+f'_P{j+1}'
            t=means[f'T{tj+1}'].to_numpy();q=means[f'q{j+1}'].to_numpy()
            sec=means.index.to_numpy()*bin_s+bin_s/2
            good=(counts[f'T{tj+1}'].to_numpy()>=.8*bin_s)&(counts[f'q{j+1}'].to_numpy()>=.8*bin_s)&np.isfinite(t)&np.isfinite(q)
            theta=tbase-t
            # Central 20s finite difference on the 10s median series. This is
            # retrospective contemporaneous estimation, not a future forecast.
            rate=np.gradient(theta,sec)*60
            duration=(end-start).total_seconds()
            for k in np.flatnonzero(good):
                allrows.append({'date':e.date,'event':e.id,'run':int(e.run),'channel':j+1,'trace':trace_id,
                   'sec':sec[k],'duration_s':duration,'phase':'mist' if sec[k]<duration else 'recovery',
                   'mist':float(sec[k]<duration),'T':t[k],'q':q[k],'T0':tbase,'q0':qbase,
                   'theta':theta[k],'rate':rate[k],'dq':q[k]-qbase})
            spray=raw.loc[(raw.index>=start)&(raw.index<end)]
            tail=spray.tail(60)
            pre_t=np.polyfit(np.arange(len(base))/60,base[f'T{tj+1}'],1)[0]
            stats.append({'date':e.date,'event':e.id,'run':int(e.run),'channel':j+1,'trace':trace_id,
               'duration_s':duration,'distance_m':e.distance_m,'T0':tbase,'q0':qbase,
               'baseline_T_slope_K_min':pre_t,
               'mean_dq_mist':float(spray[f'q{j+1}'].mean()-qbase),
               'mean_theta_mist':float(tbase-spray[f'T{tj+1}'].mean()),
               'end_theta':float(tbase-tail[f'T{tj+1}'].median()),
               'end_dq':float(tail[f'q{j+1}'].median()-qbase),
               'q95_mist':float(spray[f'q{j+1}'].quantile(.95)),
               'excess_energy_kJ_m2':float((spray[f'q{j+1}']-qbase).sum()/1000),
               'recovery_s':float((stop-end).total_seconds())})
    return pd.DataFrame(allrows),pd.DataFrame(stats),pd.DataFrame(exclusions)

MODELS={
 'M0':[],
 'M1':['intercept','theta'],
 'M2':['intercept','theta','rate'],
 'M3':['intercept','theta','rate','mist'],
 'M4':['intercept','theta','rate','mist']}

def design(d,m):
    if m=='M0':return np.zeros((len(d),0))
    base=np.column_stack([np.ones(len(d)) if x=='intercept' else d[x].to_numpy() for x in MODELS[m]])
    if m=='M4':return np.column_stack([base*(d.channel.to_numpy()==j)[:,None] for j in range(1,9)])
    return base

def weights(d):
    # Each channel trace gets equal weight. The 1s observations are not
    # independent biological/material replicates.
    return 1/d.groupby('trace').trace.transform('count').to_numpy()

def fit(d,m):
    x=design(d,m); y=d.dq.to_numpy(); sw=np.sqrt(weights(d))
    return np.linalg.lstsq(x*sw[:,None],y*sw,rcond=None)[0] if x.shape[1] else np.empty(0)

def predict(d,m,b): return design(d,m)@b if len(b) else np.zeros(len(d))

def score(d,p):
    w=weights(d);y=d.dq.to_numpy();r=y-p
    mse=np.average(r*r,weights=w)
    denom=np.average((y-np.average(y,weights=w))**2,weights=w)
    return {'rmse':float(np.sqrt(mse)),'mae':float(np.average(abs(r),weights=w)),
      'r2':float(1-mse/denom) if denom>0 else None}

def cross_validate(d):
    results=[];preds=d.copy();coef={};folds=[]
    for m in MODELS:
        b=fit(d,m);coef[m]=b.tolist()
        pv=np.full(len(d),np.nan)
        for day in sorted(d.date.unique()):
            mask=(d.date==day).to_numpy();train=d.loc[~mask];test=d.loc[mask]
            c=fit(train,m);pv[mask]=predict(test,m,c)
            folds.append({'model':m,'heldout_date':day,**score(test,pv[mask]),'coefficients':json.dumps(c.tolist())})
        preds['pred_'+m]=pv
        results.append({'model':m,'parameters':int(np.linalg.matrix_rank(design(d,m))) if len(b) else 0,'n_rows':len(d),'n_events':d.event.nunique(),'n_traces':d.trace.nunique(),
           **score(d,pv),'training_rmse':score(d,predict(d,m,b))['rmse']})
    return pd.DataFrame(results),preds,coef,pd.DataFrame(folds)

def recovery_fits(d):
    # Compare models only on recovery traces >=300s. No asymptotic
    # equilibrium is claimed from a short recovery observation.
    out=[]
    for key,g in d[d.phase=='recovery'].groupby('trace'):
        if len(g)<30:continue
        t=g.sec.to_numpy()-g.duration_s.iloc[0];y=g['T'].to_numpy();t=t-t[0]
        if np.ptp(y)<.2:continue
        n=len(t);tr=np.arange(n)<int(n*.7)
        for model in ['linear','log','exponential']:
            if model=='linear': x=np.column_stack([np.ones(n),t]);par=0
            if model=='log': x=np.column_stack([np.ones(n),np.log1p(t/60)]);par=0
            if model=='exponential':
                best=None
                for tau in np.geomspace(15,3600,150):
                    xx=np.column_stack([np.ones(n),np.exp(-t/tau)])
                    b=np.linalg.lstsq(xx[tr],y[tr],rcond=None)[0]
                    loss=np.mean((y[tr]-xx[tr]@b)**2)
                    if best is None or loss<best[0]:best=(loss,tau,xx)
                _,par,x=best
            b=np.linalg.lstsq(x[tr],y[tr],rcond=None)[0]
            err=np.sqrt(np.mean((y[~tr]-x[~tr]@b)**2))
            out.append({'trace':key,'date':g.date.iloc[0],'event':g.event.iloc[0],'channel':int(g.channel.iloc[0]),
                'model':model,'test_rmse_K':float(err),'tau_s':float(par) if model=='exponential' else None,'n':n})
    return pd.DataFrame(out)

def run(source,out):
    out.mkdir(parents=True,exist_ok=True);(out/'normalized').mkdir(exist_ok=True);(out/'figdata').mkdir(exist_ok=True)
    days={};audits=[];envs={};ev=load_events()
    for date,rel in RAW.items():
        d,a,orig=read_logger(source/rel,date);days[date]=d;audits.append(a)
        save=d.copy();save.insert(0,'original_timestamp',orig.astype(str));save.to_csv(out/'normalized'/f'{date}_outside.csv',index_label='analysis_timestamp')
        envs[date]=read_environment(source,date)
    pd.DataFrame(audits).to_csv(out/'source_audit.csv',index=False)
    d,stat,excluded=make_traces(days,ev)
    d.to_csv(out/'binned_observations.csv',index=False);stat.to_csv(out/'event_channel_summary.csv',index=False);excluded.to_csv(out/'excluded_traces.csv',index=False)
    scores,pred,coef,folds=cross_validate(d)
    scores.to_csv(out/'model_cv.csv',index=False);folds.to_csv(out/'model_cv_by_day.csv',index=False);pred.to_csv(out/'heldout_predictions.csv',index=False)
    channel_rows=[]
    for j,g in d.groupby('channel'):
        for m in ['M1','M2','M3']:
            b=fit(g,m)
            channel_rows.append({'channel':j,'T_label':TLABEL[j-1],'q_label':QLABEL[j-1],'model':m,
                 **dict(zip(MODELS[m],b.tolist())),**score(g,predict(g,m,b))})
    pd.DataFrame(channel_rows).to_csv(out/'channel_coefficients.csv',index=False)
    sensitivity=[]
    configs=[('onset_minus_30s',10,-30,False,False),('onset_plus_30s',10,30,False,False),
      ('20s_bin',20,0,False,False),('inferred_822_run1',10,0,True,False),('rear_label_swap',10,0,False,True)]
    for name,bin_s,shift,inc,swap in configs:
        ds,_,_=make_traces(days,ev,bin_s,shift,inc,swap)
        ss,_,_,_=cross_validate(ds)
        ss.insert(0,'scenario',name);sensitivity.append(ss)
    # Stable pre-period is an additional sensitivity analysis, not a hidden
    # post-hoc exclusion from the primary dataset.
    stable=stat[stat.baseline_T_slope_K_min.abs()<=.1].trace
    ds=d[d.trace.isin(stable)].copy()
    ss,_,_,_=cross_validate(ds);ss.insert(0,'scenario','baseline_slope_le_0.1');sensitivity.append(ss)
    pd.concat(sensitivity,ignore_index=True).to_csv(out/'sensitivity.csv',index=False)
    rec=recovery_fits(d);rec.to_csv(out/'recovery_model_comparison.csv',index=False)
    erows=[]
    for _,e in ev[ev.include_main==1].iterrows():
        en=envs[e.date];a=pd.Timestamp(e.date+' '+e.start);b=pd.Timestamp(e.date+' '+e.end)
        z=en.loc[(en.index>=a)&(en.index<b)]
        erows.append({'date':e.date,'run':e.run,'event':e.id,'start':e.start,'end':e.end,
            'duration_min':(b-a).total_seconds()/60,'distance_m':e.distance_m,'air_C_median':z.air.median(),'RH_pct_median':z.rh.median()})
    pd.DataFrame(erows).to_csv(out/'event_environment.csv',index=False)
    # Data for standard PGFPlots scientific figures.
    for date in sorted(d.date.unique()):
        raw=days[date].resample('20s').median()
        z=pd.DataFrame({'minute':(raw.index-pd.Timestamp(date)).total_seconds()/60})
        for j in range(8):z[f'T{j+1}']=raw[f'T{j+1}'].to_numpy();z[f'q{j+1}']=raw[f'q{j+1}'].to_numpy()
        z.to_csv(out/'figdata'/f'day_{date}.csv',index=False)
    for key in ['20250919_04_P1','20250822_02_P1','20250927_02_P7']:
        g=pred[pred.trace==key].copy();g['minute']=g.sec/60;g.to_csv(out/'figdata'/f'trace_{key}.csv',index=False)
    # equally spaced small subset for scatter only; all rows used in metrics
    pred.iloc[::8].to_csv(out/'figdata'/'scatter.csv',index=False)
    summary={
      'python_version':platform.python_version(),'numpy_version':np.__version__,'pandas_version':pd.__version__,
      'raw_days':len(days),'diary_entries':len(ev),'main_events':int(d.event.nunique()),'traces':int(d.trace.nunique()),
      'binned_rows':len(d),'exclusions':excluded.to_dict('records'),
      'cv':scores.to_dict('records'),'coefficients':coef,
      'event_mean_flux_delta_median':float(stat.mean_dq_mist.median()),
      'event_mean_flux_delta_q25':float(stat.mean_dq_mist.quantile(.25)),
      'event_mean_flux_delta_q75':float(stat.mean_dq_mist.quantile(.75)),
      'end_temperature_drop_median':float(stat.end_theta.median()),
      'baseline_drift_gt_0.1_count':int((stat.baseline_T_slope_K_min.abs()>.1).sum()),
      'positive_mean_dq_count':int((stat.mean_dq_mist>0).sum()),
      'positive_mean_theta_count':int((stat.mean_theta_mist>0).sum()),
      'recovery_traces':int(rec.trace.nunique())}
    (out/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2))
    print(json.dumps(summary,ensure_ascii=False,indent=2))

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--source',type=Path,required=True);ap.add_argument('--out',type=Path,default=HERE/'results');args=ap.parse_args()
    run(args.source,args.out)
