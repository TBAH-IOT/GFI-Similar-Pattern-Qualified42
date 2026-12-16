"""Evaluate the declared similarity/risk grid only where the base catalogue has no pass."""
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
EXTRA=ROOT.parent/'qualification-extra'
EXTRA.mkdir(exist_ok=True)
POLICY=json.loads((ROOT/'qualification-policy.json').read_text())
POLICY_HASH=hashlib.sha256((ROOT/'qualification-policy.json').read_bytes()).hexdigest()


def evaluate(base):
    symbol,tf=base['symbol'],base['timeframe']
    path=EXTRA/f'{symbol}_{tf}.json'
    signature=dict(as_of=base['as_of'],policy_hash=POLICY_HASH,source_hash=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    if path.exists():
        old=json.loads(path.read_text())
        if all(old.get(k)==v for k,v in signature.items()):return old
    started=time.monotonic()
    df=r.pd.read_csv(ROOT/f'runtime/history/{symbol}_{tf}.csv.gz',float_precision='round_trip')
    assert hashlib.sha256(df.to_numpy(dtype='float64').tobytes()).hexdigest()==base['meta']['data_hash'],(symbol,tf,'history changed')
    step=TF_SECONDS[tf]
    arrays=tuple(df[k].to_numpy() for k in ('time','open','high','low','close'))
    start=int(r.np.searchsorted(arrays[0],base['meta']['test_from']))
    definitions=[]
    for original in r.fixed_configurations(.85,tf):
        for threshold in POLICY['similarity_thresholds']:
            for multiplier in POLICY['risk_multipliers']:
                cfg={**original,'threshold':threshold,'risk_multiplier':multiplier}
                cfg['config_id']=hashlib.sha256(repr((symbol,tf,cfg['name'],cfg['method'],threshold,multiplier)).encode()).hexdigest()[:24]
                definitions.append(cfg)
    frozen=dict(symbol=symbol,timeframe=tf,as_of=base['as_of'],test_from=base['meta']['test_from'],
        calibration=base['meta']['calibration'],contains_trade_outcomes=False,policy_hash=POLICY_HASH,
        configurations=[{k:c[k] for k in ('config_id','name','method','variant','threshold','risk_multiplier')} for c in definitions])
    r.atomic_json(ROOT/f'runtime/setups-extra/{symbol}_{tf}.json',frozen)
    config_hash=hashlib.sha256(json.dumps(frozen,sort_keys=True).encode()).hexdigest()
    scanner=Scanner(symbol,tf,calibration=base['meta']['calibration'])
    events={}
    for i,bar in enumerate(df.to_dict('records')):
        if i and arrays[0][i]-arrays[0][i-1]!=step:
            scanner=Scanner(symbol,tf,calibration=base['meta']['calibration'])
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
        rows.append({k:cfg[k] for k in ('config_id','name','method','threshold','risk_multiplier','base_pattern','display_name','family','variant')})
        rows[-1].update(symbol=symbol,timeframe=tf,test=test,qualified=qualified,minimum_test_samples=floor,
            status='qualified' if qualified else 'insufficient_test_samples' if test['n']<floor else 'win_rate_not_above_55',
            configuration_hash=config_hash,p_value_vs_50=float(r.binomtest(test['wins'],test['n'],p=.5,alternative='greater').pvalue) if test['n'] else 1.)
    result=dict(signature,symbol=symbol,timeframe=tf,results=rows,meta=base['meta'],
        configuration_hash=config_hash,seconds=round(time.monotonic()-started,1))
    r.atomic_json(path,result)
    return result


def main():
    waiting=True
    while waiting:
        waiting=False
        processed=False
        for tf in ('4h','1h','15m'):
            for symbol in json.loads((JOBS/'plan.json').read_text())['symbols']:
                filename=JOBS/f'{symbol}_{tf}.json'
                if not filename.exists():
                    waiting=True
                    continue
                base=json.loads(filename.read_text())
                floor=POLICY['minimum_floor_by_timeframe'][tf]
                if any(row['test']['n']>=floor and (row['test']['win_rate'] or 0)>POLICY['win_rate_gt'] for row in base['results']):
                    continue
                path=EXTRA/f'{symbol}_{tf}.json'
                existed=path.exists()
                result=evaluate(base)
                if not existed:
                    print(json.dumps(dict(symbol=symbol,tf=tf,qualified=sum(x['qualified'] for x in result['results']),seconds=result['seconds'])),flush=True)
                    processed=True
        if waiting:
            time.sleep(5 if processed else 15)
    print('EXTENDED CONFIGURATION SEARCH COMPLETE',flush=True)


if __name__=='__main__':
    main()
