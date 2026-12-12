"""Verify independent numeric reconciliations and package selected source data."""
from pathlib import Path
import shutil, hashlib, json
import pandas as pd
import numpy as np
from analysis import RAW,S

P=Path(__file__).resolve().parent;R=P/'results';source=Path('/Users/apple/Desktop/2025ミスト服')
audit=pd.read_csv(R/'source_audit.csv');checks={};checked=[]
for _,a in audit.iterrows():
    src=Path(a.file)
    assert hashlib.sha256(src.read_bytes()).hexdigest()==a.sha256,src
    dst=P/'inputs'/RAW[a.date];dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,dst)
    assert hashlib.sha256(dst.read_bytes()).hexdigest()==a.sha256,dst
    en=source/(pd.Timestamp(a.date).strftime('%y%m%d')+'☆')/(pd.Timestamp(a.date).strftime('%y%m%d')+'C.csv')
    et=P/'inputs'/en.relative_to(source);shutil.copyfile(en,et)
    n=pd.read_csv(R/'normalized'/f'{a.date}_outside.csv')
    assert len(n)==a.rows
    times=pd.to_datetime(n.analysis_timestamp)
    assert times.diff().dropna().eq(pd.Timedelta(seconds=1)).all()
    for j in range(8):
        assert np.allclose(n[f'q{j+1}']*S[j],n[f'V{j+1}'],equal_nan=True,atol=1e-12)
    checked.append({'date':a.date,'sha256':a.sha256,'copied_source_verified':True,'normalized_rows':len(n)})
checks['source_checks']=checked
d=pd.read_csv(R/'heldout_predictions.csv');cv=pd.read_csv(R/'model_cv.csv').set_index('model')
assert d[['theta','rate','dq']+[f'pred_M{m}' for m in range(5)]].notna().all().all()
assert d.event.nunique()==32 and d.trace.nunique()==256 and len(d)==25048
for m in cv.index:
    errors=(d.dq-d['pred_'+m])**2
    independent_rmse=float(np.sqrt(errors.groupby(d.trace).mean().mean()))
    assert np.isclose(independent_rmse,cv.loc[m,'rmse'],rtol=1e-12)
    checks[m+'_independent_RMSE']=independent_rmse
ev=pd.read_csv(R/'event_environment.csv')
assert not ev.event.duplicated().any()
assert ev.duration_min.value_counts().to_dict()=={5.0:19,10.0:13}
checks['event_count']=32;checks['trace_count']=256;checks['binned_count']=25048
checks['original_sources_unchanged']=True
(P/'verification.json').write_text(json.dumps(checks,ensure_ascii=False,indent=2))
print(json.dumps({k:v for k,v in checks.items() if k!='source_checks'},indent=2))
