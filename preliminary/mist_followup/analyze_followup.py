"""Exploratory follow-up to the frozen v1.0 mist experiment analysis.

No original files are changed. Whole-day outer CV is preserved. Any time
offset or derivative width selected from candidates is chosen in inner CV.
"""
from pathlib import Path
import json,hashlib,shutil,sys,argparse
import numpy as np
import pandas as pd

P=Path(__file__).resolve().parent;R=P/'results';I=P/'inputs'
BASE=P.parent/'mist_reanalysis';SOURCE=Path('/Users/apple/Desktop/2025ミスト服')
for x in [R,I,P/'inner_cache',P/'outer_cache']:x.mkdir(exist_ok=True)
if (BASE/'results/binned_observations.csv').exists():
    for n in ['binned_observations.csv','heldout_predictions.csv','event_channel_summary.csv','model_cv_by_day.csv','summary.json']:
        shutil.copyfile(BASE/'results'/n,I/n)
    shutil.copyfile(BASE/'events.csv',I/'events.csv')
if (BASE/'analysis.py').exists():shutil.copyfile(BASE/'analysis.py',I/'analysis_v1.py')
sys.path.insert(0,str(I))
from analysis_v1 import read_rows,num
D=pd.read_csv(I/'binned_observations.csv');PR=pd.read_csv(I/'heldout_predictions.csv')
ST=pd.read_csv(I/'event_channel_summary.csv');EV=pd.read_csv(I/'events.csv',keep_default_na=False)

def weight(d):return 1/d.groupby('trace').trace.transform('count').to_numpy()
def fit(x,y,w):
    sw=np.sqrt(w);return np.linalg.lstsq(x*sw[:,None],y*sw,rcond=None)[0]
def metrics(d,p):
    y=d.dq.to_numpy();w=weight(d);mse=np.average((y-p)**2,weights=w)
    den=np.average((y-np.average(y,weights=w))**2,weights=w)
    return {'rmse':float(np.sqrt(mse)),'mae':float(np.average(abs(y-p),weights=w)),'r2':float(1-mse/den)}
def features(d,names):return np.column_stack([np.ones(len(d))]+[d[n].to_numpy(float) for n in names])
def cv(d,models,label):
    """Evaluate prespecified models on a common cohort, six outer days."""
    d=d.reset_index(drop=True);rows=[];folds=[];out=d[['date','event','trace','channel','sec','phase','dq']].copy()
    for name,names in models.items():
        x=features(d,names);pv=np.full(len(d),np.nan)
        for day in sorted(d.date.unique()):
            tr=(d.date!=day).to_numpy();te=~tr
            b=fit(x[tr],d.dq.to_numpy()[tr],weight(d[tr]));pv[te]=x[te]@b
            folds.append({'analysis':label,'model':name,'day':day,**metrics(d[te],pv[te]),'coefficients':json.dumps(b.tolist())})
        out[name]=pv
        rows.append({'analysis':label,'model':name,'parameters':len(names)+1,'n':len(d),'events':d.event.nunique(),'traces':d.trace.nunique(),**metrics(d,pv)})
    pd.DataFrame(rows).to_csv(R/(label+'_cv.csv'),index=False)
    pd.DataFrame(folds).to_csv(R/(label+'_folds.csv'),index=False)
    out.to_csv(R/(label+'_predictions.csv'),index=False)
    return rows,out

def nested_candidate(d,columns,label,extra=()):
    """Select one candidate using only the five outer training days.

    Inner score pools held-out predictions with the same trace weights as
    the outer score. It is not an unweighted average of five day RMSEs.
    """
    d=d.reset_index(drop=True);y=d.dq.to_numpy();pv=np.full(len(d),np.nan);selections=[];profiles=[]
    for day in sorted(d.date.unique()):
        tr=(d.date!=day).to_numpy();te=~tr;inner=[]
        for col in columns:
            x=features(d,[*extra,col]);inner_p=np.full(len(d),np.nan)
            for val in sorted(d.loc[tr,'date'].unique()):
                ti=tr&(d.date!=val).to_numpy();vi=tr&(d.date==val).to_numpy()
                b=fit(x[ti],y[ti],weight(d[ti]));inner_p[vi]=x[vi]@b
            score=metrics(d[tr],inner_p[tr])['rmse'];inner.append((score,col))
            profiles.append({'outer_day':day,'candidate':col,'inner_rmse':score})
        score,col=min(inner,key=lambda z:(z[0],z[1]));x=features(d,[*extra,col]);b=fit(x[tr],y[tr],weight(d[tr]));pv[te]=x[te]@b
        selections.append({'outer_day':day,'selected':col,'inner_rmse':score,'outer_rmse':metrics(d[te],pv[te])['rmse'],'coefficients':json.dumps(b.tolist())})
    pd.DataFrame(selections).to_csv(R/(label+'_selected.csv'),index=False)
    pd.DataFrame(profiles).to_csv(R/(label+'_inner_profiles.csv'),index=False)
    return pv,{'analysis':label,'model':label,'parameters':len(extra)+2,'n':len(d),'events':d.event.nunique(),'traces':d.trace.nunique(),**metrics(d,pv)}

def timing():
    z=D.sort_values(['trace','sec']).copy()
    groups=z.groupby('trace',sort=False)
    for L in [10,30,60]:
        z['back_'+str(L)]=(z.theta-groups.theta.shift(L//10))*60/L
    common=z.dropna(subset=['back_60']).copy()
    models={'M1_current':['theta'],'M2_center':['theta','rate'],'M2_backward10':['theta','back_10'],'M2_backward30':['theta','back_30'],'M2_backward60':['theta','back_60']}
    rows,out=cv(common,models,'causal_rate')
    pv,score=nested_candidate(common,['back_10','back_30','back_60'],'nested_backward',extra=['theta']);rows.append(score)
    out['nested_backward']=pv;out.to_csv(R/'causal_rate_predictions.csv',index=False)
    pd.DataFrame(rows).to_csv(R/'causal_rate_cv.csv',index=False)
    leads=list(range(-180,181,10));cols=[]
    for delta in leads:
        col='theta_lead_'+str(delta);z[col]=groups.theta.shift(-delta//10);cols.append(col)
    c=z.dropna(subset=cols).copy()
    rows,out=cv(c,{'M1_current':['theta'],'M2_center':['theta','rate']},'time_shift_common')
    pv,s=nested_candidate(c,cols,'nested_time_shift');rows.append(s);out['nested_time_shift']=pv
    out.to_csv(R/'time_shift_common_predictions.csv',index=False);pd.DataFrame(rows).to_csv(R/'time_shift_common_cv.csv',index=False)
    # A descriptive all-data profile is stored separately from nested performance.
    profile=[]
    for delta,col in zip(leads,cols):
        row,_=cv(c,{'shift':[col]},'_shift_tmp')
        profile.append({'lead_seconds':delta,**{k:row[0][k] for k in ['rmse','mae','r2']}})
    pd.DataFrame(profile).to_csv(R/'time_shift_descriptive_profile.csv',index=False)
    for p in R.glob('_shift_tmp*'):p.unlink()
    s=json.loads((I/'summary.json').read_text());b=s['coefficients']['M2'];fold=pd.read_csv(I/'model_cv_by_day.csv');ts=[]
    for r in fold[fold.model=='M2'].itertuples():
        co=json.loads(r.coefficients);ts.append({'heldout_day':r.heldout_date,'effective_seconds':60*co[2]/co[1]})
    pd.DataFrame(ts).to_csv(R/'effective_time_scale_by_fold.csv',index=False)
    return {'effective_seconds_all':60*b[2]/b[1],'fold_effective_seconds':[min(r['effective_seconds'] for r in ts),max(r['effective_seconds'] for r in ts)],'causal_rate':pd.read_csv(R/'causal_rate_cv.csv').to_dict('records'),'time_shift':pd.read_csv(R/'time_shift_common_cv.csv').to_dict('records')}

def history_and_space():
    stat=ST.copy();res=PR.assign(residual=PR.dq-PR.pred_M2)
    rm=res.groupby('trace').apply(lambda g:pd.Series({'trace_mse':float(np.mean(g.residual**2)),'trace_bias':float(g.residual.mean()),'trace_mae':float(abs(g.residual).mean())}),include_groups=False).reset_index()
    stat=stat.merge(rm,on='trace',validate='one_to_one')
    # Known preceding confirmed main trial, not inferred/dubious timing.
    main=EV[EV.include_main==1].sort_values(['date','start']).copy();last={};event_rows=[]
    for e in main.itertuples():
        start=pd.Timestamp(e.date+' '+e.start);end=pd.Timestamp(e.date+' '+e.end);prev=last.get(e.date)
        event_rows.append({'event':e.date.replace('-','')+f'_{int(e.run):02}','wait_min':(start-prev[0]).total_seconds()/60 if prev else np.nan,'prior_spray_min':prev[1] if prev else 0.0,'ordinal':prev[2]+1 if prev else 1})
        last[e.date]=(end,(prev[1] if prev else 0)+(end-start).total_seconds()/60,prev[2]+1 if prev else 1)
    hist=pd.DataFrame(event_rows);stat=stat.merge(hist,on='event',validate='many_to_one');stat['abs_slope']=abs(stat.baseline_T_slope_K_min)
    ev=stat.groupby(['date','event'],as_index=False).agg(rmse=('trace_mse',lambda x:float(np.sqrt(x.mean()))),bias=('trace_bias','mean'),mae=('trace_mae','mean'),abs_slope=('abs_slope','median'),slope=('baseline_T_slope_K_min','mean'),T0=('T0','mean'),q0=('q0','mean'),wait_min=('wait_min','first'),prior_spray_min=('prior_spray_min','first'),ordinal=('ordinal','first'))
    corr=[]
    for response in ['rmse','bias']:
        for x in ['abs_slope','slope','wait_min','prior_spray_min','ordinal','T0','q0']:
            u=ev.dropna(subset=[x,response]).copy()
            # Within-day centering removes day-level location shifts, not all confounding.
            xx=u[x]-u.groupby('date')[x].transform('mean');yy=u[response]-u.groupby('date')[response].transform('mean')
            corr.append({'response':response,'feature':x,'n_events':len(u),'spearman':float(u[[x,response]].rank().corr().iloc[0,1]),'within_day_centered_pearson':float(xx.corr(yy))})
    ev.to_csv(R/'event_history_diagnostics.csv',index=False);pd.DataFrame(corr).to_csv(R/'history_correlations.csv',index=False)
    z=D.merge(stat[['trace','baseline_T_slope_K_min','T0','q0','wait_min','prior_spray_min','ordinal']],on='trace',suffixes=('','_meta'),validate='many_to_one')
    rows,_=cv(z,{'M2':['theta','rate'],'M2_plus_baseline_slope':['theta','rate','baseline_T_slope_K_min'],'M2_plus_T0':['theta','rate','T0'],'M2_plus_q0':['theta','rate','q0'],'M2_plus_initial_state':['theta','rate','T0','q0'],'M2_plus_slope_initial':['theta','rate','baseline_T_slope_K_min','T0','q0']},'initial_state')
    u=z.dropna(subset=['wait_min']).copy()
    history_rows,_=cv(u,{'M2':['theta','rate'],'M2_plus_wait':['theta','rate','wait_min'],'M2_plus_wait_history':['theta','rate','wait_min','prior_spray_min','baseline_T_slope_K_min']},'history_common')
    ch=ST.groupby('channel').agg(median_dq=('mean_dq_mist','median'),median_end_theta=('end_theta','median'))
    spatial=ST.assign(group=np.where(ST.channel.isin([1,2,7,8]),'higher_group','lower_group')).groupby(['date','event','group']).mean_dq_mist.mean().unstack('group').reset_index()
    spatial['difference']=spatial.higher_group-spatial.lower_group;spatial.to_csv(R/'within_event_spatial_contrast.csv',index=False)
    ranks=ST.copy();ranks['rank_within_event']=ranks.groupby('event').mean_dq_mist.rank();rankstats=ranks.groupby('channel').rank_within_event.agg(['median','min','max']);rankstats.to_csv(R/'channel_ranks.csv')
    # Share of the original trace-weighted MSE attributable to each day.
    day=res.groupby(['date','trace']).residual.apply(lambda s:float(np.mean(s*s))).reset_index(name='mse')
    ds=day.groupby('date').agg(n_traces=('trace','size'),mse=('mse','mean'));ds['rmse']=np.sqrt(ds.mse);ds['mse_contribution_share']=ds.n_traces*ds.mse/(ds.n_traces*ds.mse).sum();ds.to_csv(R/'day_error_contributions.csv')
    first_events=hist.loc[hist.ordinal==1,'event'];first=ev[ev.event.isin(first_events)]
    first_share=float(sum(first.rmse**2)/sum(ev.rmse**2))
    return {'initial_state':rows,'history_common':history_rows,'spatial_higher_count':int((spatial.difference>0).sum()),'spatial_events':len(spatial),'spatial_difference_median':float(spatial.difference.median()),'day_error_contributions':ds.reset_index().to_dict('records'),'first_trials':{'n_events':len(first),'rmse':float(np.sqrt(np.mean(first.rmse**2))),'share_of_squared_error':first_share,'all_event_rmse':float(np.sqrt(np.mean(ev.rmse**2)))}}

def energy():
    rows=[];raw_days={}
    for e in EV[EV.include_main==1].itertuples():
        event=e.date.replace('-','')+f'_{int(e.run):02}';start=pd.Timestamp(e.date+' '+e.start);end=pd.Timestamp(e.date+' '+e.end)
        if e.date not in raw_days:
            raw_path=BASE/'results/normalized'/(e.date+'_outside.csv');cache=P/'outer_cache'/(e.date+'.csv')
            if raw_path.exists():
                raw=pd.read_csv(raw_path,usecols=['analysis_timestamp']+[f'q{j}' for j in range(1,9)])
                raw.to_csv(cache,index=False)
            else:raw=pd.read_csv(cache)
            raw_days[e.date]=raw
        raw=raw_days[e.date]
        tm=pd.to_datetime(raw.analysis_timestamp);raw.index=tm
        nxt=[pd.Timestamp(x.date+' '+x.start) for x in EV.itertuples() if x.date==e.date and x.start and pd.Timestamp(x.date+' '+x.start)>start]
        stop=min(end+pd.Timedelta(seconds=600),tm.iloc[-1],min(nxt)-pd.Timedelta(seconds=60) if nxt else tm.iloc[-1])
        for j in range(1,9):
            q0=float(ST.loc[(ST.event==event)&(ST.channel==j),'q0'].iloc[0]);s=raw[f'q{j}']-q0
            vals={}
            windows={'first5':(start,start+pd.Timedelta(seconds=300)),'mist':(start,end),'after5':(end,end+pd.Timedelta(seconds=300)),'after10':(end,end+pd.Timedelta(seconds=600))}
            if (end-start).total_seconds()==600:windows['second5']=(start+pd.Timedelta(seconds=300),end)
            for key,(aa,bb) in windows.items():
                x=s[(s.index>=aa)&(s.index<bb)];expected=int((bb-aa).total_seconds())
                valid=bb<=stop and len(x)==expected and x.notna().all()
                vals[key+'_kJ_m2']=float(x.sum()/1000) if valid else np.nan
                vals[key+'_coverage']=len(x)/expected if bb<=stop else np.nan
            rows.append({'date':e.date,'event':event,'channel':j,'duration_min':(end-start).total_seconds()/60,**vals})
    en=pd.DataFrame(rows);en.to_csv(R/'energy_by_trace.csv',index=False)
    # Means across eight recorded locations are descriptive, not area weighting.
    ee=en.groupby(['date','event','duration_min'],as_index=False).mean(numeric_only=True)
    ee=ee.drop(columns='channel');ee['second_minus_first5']=ee.second5_kJ_m2-ee.first5_kJ_m2
    ee.to_csv(R/'energy_by_event.csv',index=False)
    ten=ee[ee.duration_min==10]
    after=ee.dropna(subset=['after5_kJ_m2'])
    af10=ee.dropna(subset=['after10_kJ_m2'])
    # Raw mist totals must reproduce the existing v1.0 sum.
    merged=en.merge(ST[['event','channel','excess_energy_kJ_m2']],on=['event','channel'])
    assert np.allclose(merged.mist_kJ_m2,merged.excess_energy_kJ_m2,atol=1e-9)
    return {'ten_min_events':len(ten),'second5_greater_count':int((ten.second_minus_first5>0).sum()),'first5_median_for10':float(ten.first5_kJ_m2.median()),'second5_median_for10':float(ten.second5_kJ_m2.median()),'paired_difference_median':float(ten.second_minus_first5.median()),'after5_complete_events':len(after),'after5_median_kJ_m2':float(after.after5_kJ_m2.median()),'after5_positive_events':int((after.after5_kJ_m2>0).sum()),'after5_fraction_of_pooled_mist_plus_after':float(after.after5_kJ_m2.sum()/(after.mist_kJ_m2.sum()+after.after5_kJ_m2.sum())),'after10_complete_events':len(af10),'after10_median_kJ_m2':float(af10.after10_kJ_m2.median())}

def inner_audit_and_proxy():
    files={'2025-08-18':'250818☆/250818-120734_UG.CSV','2025-08-22':'250822☆/250822-121423_UG.CSV','2025-09-06':'250906☆/250906-122610_UG.CSV','2025-09-19':'250919☆/250919-111928_UG.CSV','2025-09-22':'250922☆/250922-125648_UG.CSV','2025-09-27':'250927☆/250927-123541_UG.xlsx'}
    inn={};audits=[]
    prior_file=I/'GL820_source_audit.csv'
    prior=pd.read_csv(prior_file).set_index('date') if prior_file.exists() else pd.DataFrame()
    for date,rel in files.items():
        f=SOURCE/rel;cache=P/'inner_cache'/(date+'.csv')
        if f.exists():
            rs,enc=read_rows(f);h=next(i for i,r in enumerate(rs) if r and str(r[0])=='番号');body=[r for r in rs[h+2:] if r and np.isfinite(num(r[0]))]
            idx=np.array([int(num(r[0])) for r in body]);times=pd.to_datetime([r[1] for r in body]);assert np.all(np.diff(idx)==1);assert (np.diff(times.asi8)==10**9).all()
            cols={f'CH{j}':[num(r[2+j]) for r in body] for j in range(1,11)}
            z=pd.DataFrame(cols,index=times);z.index.name='timestamp';z.to_csv(cache)
            audit={'date':date,'source':str(f),'sha256':hashlib.sha256(f.read_bytes()).hexdigest(),'rows':len(z),'start':str(times[0]),'end':str(times[-1]),'missing_CH1_8':int(z[[f'CH{j}' for j in range(1,9)]].isna().sum().sum()),'label_mapping':'UNCONFIRMED','clock_synchronization':'UNCONFIRMED; timestamps used as recorded'}
        else:
            z=pd.read_csv(cache,index_col='timestamp',parse_dates=True)
            audit=({'date':date,**prior.loc[date].to_dict()} if len(prior) and date in prior.index else {'date':date,'source':str(f),'sha256':'unavailable','rows':len(z),'start':str(z.index[0]),'end':str(z.index[-1]),'missing_CH1_8':int(z[[f'CH{j}' for j in range(1,9)]].isna().sum().sum()),'label_mapping':'UNCONFIRMED','clock_synchronization':'UNCONFIRMED'})
            audit['read_from']='bundled_cache'
        z['proxy']=z[[f'CH{j}' for j in range(1,9)]].median(axis=1);inn[date]=z;audits.append(audit)
    pd.DataFrame(audits).to_csv(R/'GL820_audit.csv',index=False)
    if all((SOURCE/rel).exists() for rel in files.values()):pd.DataFrame(audits).to_csv(prior_file,index=False)
    attachment=[];eventstates=[]
    for e in EV[EV.include_main==1].itertuples():
        event=e.date.replace('-','')+f'_{int(e.run):02}';start=pd.Timestamp(e.date+' '+e.start);u=inn[e.date].proxy
        obs=D[D.event==event];secs=sorted(obs.sec.unique());r={'event':event}
        for delta in [-30,0,30]:
            base=u.loc[start-pd.Timedelta(seconds=180)+pd.Timedelta(seconds=delta):start-pd.Timedelta(seconds=31)+pd.Timedelta(seconds=delta)]
            u0=float(base.median());name='du_m30' if delta<0 else 'du_p30' if delta>0 else 'du_0'
            r[name+'_baseline']=u0
            for sec in secs:
                aa=start+pd.Timedelta(seconds=sec-5+delta);bb=aa+pd.Timedelta(seconds=10);v=u[(u.index>=aa)&(u.index<bb)]
                attachment.append({'event':event,'sec':sec,'variant':name,'u':float(v.median()) if v.count()>=8 else np.nan,'du':float(v.median()-u0) if v.count()>=8 else np.nan,'u0':u0})
        at=u.loc[start:start+pd.Timedelta(seconds=300)];r['proxy_change_first5']=float(at.iloc[-1]-at.iloc[0]);eventstates.append(r)
    att=pd.DataFrame(attachment);att.to_csv(R/'GL820_event_binned.csv',index=False);pd.DataFrame(eventstates).to_csv(R/'GL820_event_initial_state.csv',index=False)
    wide=att.pivot(index=['event','sec'],columns='variant',values='du').reset_index();z=D.merge(wide,on=['event','sec'],validate='many_to_one').dropna(subset=['du_m30','du_0','du_p30']).copy();z['theta_plus_proxy_change']=z.theta+z.du_0
    z['proxy_difference_m30']=z.theta+z.du_m30;z['proxy_difference_p30']=z.theta+z.du_p30
    rows,_=cv(z,{'M1':['theta'],'M2':['theta','rate'],'proxy_temp_difference':['theta_plus_proxy_change'],'M2_proxy_difference_rate':['theta_plus_proxy_change','rate'],'M2_proxy_difference_m30':['proxy_difference_m30','rate'],'M2_proxy_difference_p30':['proxy_difference_p30','rate'],'M2_plus_GL820_proxy':['theta','rate','du_0'],'M2_plus_GL820_proxy_m30':['theta','rate','du_m30'],'M2_plus_GL820_proxy_p30':['theta','rate','du_p30']},'GL820_proxy')
    z['back60']=(z.theta-z.groupby('trace').theta.shift(6))*60/60
    causal=z.dropna(subset=['back60']).copy()
    crows,_=cv(causal,{'M2_center':['theta','rate'],'M2_backward60':['theta','back60'],'M2_center_proxy':['theta','rate','du_0'],'M2_backward60_proxy':['theta','back60','du_0'],'M2_proxy_difference_rate':['theta_plus_proxy_change','rate'],'M2_proxy_difference_backward':['theta_plus_proxy_change','back60']},'GL820_causal_common')
    return {'audit':audits,'models':rows,'causal_models':crows,'unconfirmed':['physical channel mapping','clock synchronization','whether CH1-8 represent the intended inner measurement surfaces']}

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--part',choices=['timing','history','energy','inner','all'],default='all');arg=ap.parse_args()
    parts={'timing':timing,'history':history_and_space,'energy':energy,'inner':inner_audit_and_proxy}
    for name,fn in parts.items():
        if arg.part not in [name,'all']:continue
        print('Running',name,flush=True);out=fn();(R/(name+'_summary.json')).write_text(json.dumps(out,ensure_ascii=False,indent=2));print(json.dumps(out,ensure_ascii=False,indent=2),flush=True)
