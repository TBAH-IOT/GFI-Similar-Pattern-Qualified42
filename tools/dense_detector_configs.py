"""Evaluate declared detector presets for groups still missing a qualified configuration."""
import os
os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['OMP_NUM_THREADS']='1'
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import research_runner as r
from strategy_catalog import variants
from research_model import Scanner,TF_SECONDS

JOBS=ROOT.parent/'qualification-jobs'
EXTRA=ROOT.parent/'qualification-dense'
EXTRA.mkdir(exist_ok=True)
POLICY=json.loads((ROOT/'qualification-policy.json').read_text())
DENSE=json.loads((ROOT/'qualification-dense-policy.json').read_text())
POLICY['risk_multipliers']=DENSE['risk_multipliers']
POLICY_HASH=hashlib.sha256((ROOT/'qualification-policy.json').read_bytes()+(ROOT/'qualification-dense-policy.json').read_bytes()).hexdigest()


def evaluate(base, label, parameters):
    symbol,tf=base['symbol'],base['timeframe']
    path=EXTRA/f'{symbol}_{tf}_{label}.json'
    signature=dict(as_of=base['as_of'],policy_hash=POLICY_HASH,source_hash=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),detector_profile=label)
    if path.exists():
        old=json.loads(path.read_text())
        if all(old.get(k)==v for k,v in signature.items()):return old
    started=time.monotonic()
    calibration={**base['meta']['calibration'],**parameters}
    df=r.pd.read_csv(ROOT/f'runtime/history/{symbol}_{tf}.csv.gz',float_precision='round_trip')
    assert hashlib.sha256(df.to_numpy(dtype='float64').tobytes()).hexdigest()==base['meta']['data_hash'],(symbol,tf,'history changed')
    step=TF_SECONDS[tf]
    arrays=tuple(df[k].to_numpy() for k in ('time','open','high','low','close'))
    start=int(r.np.searchsorted(arrays[0],base['meta']['test_from']))
    definitions=[]
    for original in r.fixed_configurations(.85,tf):
        for threshold in POLICY['similarity_thresholds']:
            for multiplier in POLICY['risk_multipliers']:
                cfg={**original,'threshold':threshold,'risk_multiplier':multiplier,'detector_profile':label}
                cfg['config_id']=hashlib.sha256(repr((symbol,tf,cfg['name'],cfg['method'],threshold,multiplier,label,parameters)).encode()).hexdigest()[:24]
                definitions.append(cfg)
    frozen=dict(symbol=symbol,timeframe=tf,as_of=base['as_of'],test_from=base['meta']['test_from'],
        calibration=calibration,detector_profile=label,contains_trade_outcomes=False,policy_hash=POLICY_HASH,
        configurations=[{k:c[k] for k in ('config_id','name','method','variant','threshold','risk_multiplier','detector_profile')} for c in definitions])
    r.atomic_json(ROOT/f'runtime/setups-extra/{symbol}_{tf}_{label}.json',frozen)
    config_hash=hashlib.sha256(json.dumps(frozen,sort_keys=True).encode()).hexdigest()
    scanner=Scanner(symbol,tf,calibration=calibration)
    events={}
    for i,bar in enumerate(df.to_dict('records')):
        if i and arrays[0][i]-arrays[0][i-1]!=step:
            scanner=Scanner(symbol,tf,calibration=calibration)
            scanner.i=i-1
        for raw in scanner.step(bar,detail=False):
            if raw['index']<start:continue
            for event in variants(raw):
                for multiplier in POLICY['risk_multipliers']:
                    label=r.annotate({**event,'height':event['height']*multiplier},arrays,step)
                    if label is not None:events.setdefault((event['name'],event['method'],multiplier),[]).append(label)
    rows=[]
    floor=POLICY['minimum_floor_by_timeframe'][tf]
    for cfg in definitions:
        test=r.summarize(events.get((cfg['name'],cfg['method'],cfg['risk_multiplier']),[]),start,len(df),cfg['threshold'])
        qualified=test['n']>=floor and test['win_rate'] is not None and test['win_rate']>POLICY['win_rate_gt']
        rows.append({k:cfg[k] for k in ('config_id','name','method','threshold','risk_multiplier','base_pattern','display_name','family','variant','detector_profile')})
        rows[-1].update(symbol=symbol,timeframe=tf,test=test,qualified=qualified,minimum_test_samples=floor,
            status='qualified' if qualified else 'insufficient_test_samples' if test['n']<floor else 'win_rate_not_above_55',
            configuration_hash=config_hash,p_value_vs_50=float(r.binomtest(test['wins'],test['n'],p=.5,alternative='greater').pvalue) if test['n'] else 1.)
    result=dict(signature,symbol=symbol,timeframe=tf,results=rows,meta={**base['meta'],'calibration':calibration,'original_calibration':base['meta']['calibration'],'detector_profile':label},
        configuration_hash=config_hash,seconds=round(time.monotonic()-started,1))
    r.atomic_json(path,result)
    return result



PROFILES = list(DENSE['detector_profiles'].items())

def main():
    while True:
        waiting=False
        for tf in ('4h','1h','15m'):
            for symbol in json.loads((JOBS/'plan.json').read_text())['symbols']:
                filename=JOBS/f'{symbol}_{tf}.json'
                if not filename.exists():
                    waiting=True
                    continue
                base=json.loads(filename.read_text())
                floor=POLICY['minimum_floor_by_timeframe'][tf]
                if any(row['test']['n']>=floor and (row['test']['win_rate'] or 0)>.55 for row in base['results']):continue
                original=ROOT.parent/'qualification-extra'/f'{symbol}_{tf}.json'
                if not original.exists():
                    waiting=True
                    continue
                if any(row['qualified'] for row in json.loads(original.read_text())['results']):continue
                refined=ROOT.parent/'qualification-refined'
                prior=[refined/f'{symbol}_{tf}_{label}.json' for label in ('responsive','medium','smooth')]
                if not all(p.exists() for p in prior):
                    if any(p.exists() and any(row['qualified'] for row in json.loads(p.read_text())['results']) for p in prior):continue
                    waiting=True
                    continue
                if any(row['qualified'] for p in prior for row in json.loads(p.read_text())['results']):continue

                for label,parameters in PROFILES:
                    existed=(EXTRA/f'{symbol}_{tf}_{label}.json').exists()
                    result=evaluate(base,label,parameters)
                    qualified=sum(row['qualified'] for row in result['results'])
                    if not existed:
                        print(json.dumps(dict(symbol=symbol,tf=tf,profile=label,qualified=qualified,seconds=result['seconds'])),flush=True)
                    if qualified:break
        if not waiting:break
        time.sleep(15)
    print('DETECTOR PRESET SEARCH COMPLETE',flush=True)


if __name__=='__main__':
    main()
