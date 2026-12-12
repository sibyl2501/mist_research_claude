from pathlib import Path
import json,hashlib,importlib.util,shutil,tempfile
import numpy as np
import pandas as pd

P=Path(__file__).resolve().parent;R=P/'results'
if not (P/'inputs/analysis_v1.py').exists() and (P.parent/'mist_reanalysis/analysis.py').exists():
    shutil.copyfile(P.parent/'mist_reanalysis/analysis.py',P/'inputs/analysis_v1.py')
checks={};metric_checks=[]
for name in ['causal_rate','time_shift_common','initial_state','history_common','GL820_proxy','GL820_causal_common']:
    scores=pd.read_csv(R/(name+'_cv.csv'));p=pd.read_csv(R/(name+'_predictions.csv'))
    assert not p[['trace','sec']].duplicated().any()
    for row in scores.itertuples():
        residual=p.dq-p[row.model]
        rmse=float(np.sqrt((residual**2).groupby(p.trace).mean().mean()))
        mae=float(abs(residual).groupby(p.trace).mean().mean())
        assert np.isclose(rmse,row.rmse,rtol=1e-12)
        assert np.isclose(mae,row.mae,rtol=1e-12)
        assert len(p)==row.n and p.trace.nunique()==row.traces
        metric_checks.append({'analysis':name,'model':row.model,'rmse':rmse})
for name in ['nested_time_shift','nested_backward']:
    chosen=pd.read_csv(R/(name+'_selected.csv'));prof=pd.read_csv(R/(name+'_inner_profiles.csv'))
    for row in chosen.itertuples():
        z=prof[prof.outer_day==row.outer_day]
        assert np.isclose(row.inner_rmse,z.inner_rmse.min())
        assert row.selected==z.loc[z.inner_rmse.idxmin(),'candidate']
checks['independent_trace_weighted_metrics']=metric_checks
checks['nested_selections_match_inner_minima']=True

en=pd.read_csv(R/'energy_by_trace.csv');ten=en[en.duration_min==10];five=en[en.duration_min==5]
assert np.allclose(ten.first5_kJ_m2+ten.second5_kJ_m2,ten.mist_kJ_m2)
assert np.allclose(five.first5_kJ_m2,five.mist_kJ_m2)
st=pd.read_csv(P/'inputs/event_channel_summary.csv')
en=en.merge(st[['event','channel','mean_dq_mist']],on=['event','channel'],validate='one_to_one')
assert np.allclose(en.mist_kJ_m2,en.mean_dq_mist*en.duration_min*60/1000)
checks['energy_partitions_and_existing_means_match']=True

audit=pd.read_csv(R/'GL820_audit.csv')
assert len(audit)==6 and audit.missing_CH1_8.eq(0).all()
rechecked=0;unavailable=[]
for row in audit.itertuples():
    if Path(row.source).exists():
        assert hashlib.sha256(Path(row.source).read_bytes()).hexdigest()==row.sha256
        rechecked+=1
    else:unavailable.append(row.source)
checks['GL820_source_hashes_rechecked']=rechecked
checks['GL820_original_sources_unavailable']=unavailable
assert (P/'inputs/analysis_v1.py').read_bytes()==(P.parent/'mist_reanalysis/analysis.py').read_bytes()
checks['original_analysis_code_unchanged']=True

# Reproduce the new compact relation from the saved per-event proxy changes.
d=pd.read_csv(P/'inputs/binned_observations.csv');a=pd.read_csv(R/'GL820_event_binned.csv')
w=a.pivot(index=['event','sec'],columns='variant',values='du').dropna().reset_index()
z=d.merge(w,on=['event','sec'],validate='many_to_one');sw=np.sqrt(1/z.groupby('trace').trace.transform('count').to_numpy())
x=np.column_stack([np.ones(len(z)),z.theta+z.du_0,z.rate]);b=np.linalg.lstsq(x*sw[:,None],z.dq.to_numpy()*sw,rcond=None)[0]
assert np.allclose(b,json.loads((R/'candidate_relation.json').read_text())['coefficients'])
checks['candidate_relation_coefficients_match']=True

# Verify the new data dependencies can be replayed without the Desktop or old project.
with tempfile.TemporaryDirectory() as tmp:
    q=Path(tmp)/'mist_followup';q.mkdir()
    for n in ['inputs','inner_cache','outer_cache']:
        shutil.copytree(P/n,q/n)
    shutil.copyfile(P/'analyze_followup.py',q/'analyze_followup.py')
    spec=importlib.util.spec_from_file_location('followup_offline',q/'analyze_followup.py')
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
    m.SOURCE=Path(tmp)/'unavailable_desktop';m.BASE=Path(tmp)/'unavailable_original'
    energy=m.energy();inner=m.inner_audit_and_proxy()
    assert energy==json.loads((R/'energy_summary.json').read_text())
    expected=json.loads((R/'inner_summary.json').read_text())
    assert inner['models']==expected['models'] and inner['causal_models']==expected['causal_models']
checks['offline_energy_and_GL820_replay_match']=True
(R/'verification.json').write_text(json.dumps(checks,ensure_ascii=False,indent=2))
print(json.dumps({k:v for k,v in checks.items() if k!='independent_trace_weighted_metrics'},ensure_ascii=False,indent=2))
print('Verified models:',len(metric_checks))
