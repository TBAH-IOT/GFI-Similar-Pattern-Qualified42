"""Resumable full-listing research for the registered non-BTC universe."""
import os
os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['OMP_NUM_THREADS']='1'
os.environ['MKL_NUM_THREADS']='1'

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
JOBS=ROOT.parent/'qualification-jobs'
JOBS.mkdir(exist_ok=True)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def work(job):
    symbol,tf,as_of=job
    import research_runner as r
    path=JOBS/f'{symbol}_{tf}.json'
    progress=JOBS/f'{symbol}_{tf}.progress.json'
    r.PROGRESS=progress
    started=time.monotonic()
    r.atomic_json(progress,dict(stage='loading',symbol=symbol,timeframe=tf,as_of=as_of))
    try:
        df=r.load_history(symbol,tf,as_of)
        r.atomic_json(progress,dict(stage='researching',symbol=symbol,timeframe=tf,bars=len(df),as_of=as_of))
        rows,meta=r.backtest(symbol,tf,df,save_setup=True)
        report=dict(markets={f'{symbol}:{tf}':meta},results=rows)
        r.apply_market_coverage_policy(report)
        result=dict(symbol=symbol,timeframe=tf,as_of=as_of,
            model_hash=r.MODEL_HASH,evaluation_hash=digest(ROOT/'research_runner.py'),
            settings_hash=digest(ROOT/'research-settings.json'),results=rows,meta=meta,
            coverage=report['coverage_by_market'][f'{symbol}:{tf}'],seconds=round(time.monotonic()-started,1))
        r.atomic_json(path,result)
        r.atomic_json(progress,dict(stage='complete',symbol=symbol,timeframe=tf,bars=len(df),
            qualified=sum(x['qualified'] for x in rows),seconds=result['seconds']))
        return dict(symbol=symbol,tf=tf,bars=len(df),qualified=sum(x['qualified'] for x in rows),
                    floor=meta['minimum_test_samples'],seconds=result['seconds'])
    except Exception as error:
        r.atomic_json(progress,dict(stage='error',symbol=symbol,timeframe=tf,error=repr(error)))
        return dict(symbol=symbol,tf=tf,error=repr(error))


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--workers',type=int,default=2)
    args=parser.parse_args()
    import research_runner as r
    settings=json.loads((ROOT/'research-settings.json').read_text())
    signature=dict(model_hash=r.MODEL_HASH,evaluation_hash=digest(ROOT/'research_runner.py'),
        settings_hash=digest(ROOT/'research-settings.json'))
    planpath=JOBS/'plan.json'
    if planpath.exists():
        plan=json.loads(planpath.read_text())
        if any(plan[k]!=v for k,v in signature.items()):
            raise ValueError('Existing research plan has a different model or policy')
    else:
        plan=dict(signature,as_of=int(r.get_api('/api/v3/time')['serverTime']),
            symbols=settings['symbols'],timeframes=['4h','1h','15m'])
        r.atomic_json(planpath,plan)
    pending=[]
    for tf in plan['timeframes']:
        for symbol in plan['symbols']:
            path=JOBS/f'{symbol}_{tf}.json'
            if path.exists():
                result=json.loads(path.read_text())
                if result['as_of']==plan['as_of'] and all(result[k]==v for k,v in signature.items()):
                    continue
            pending.append((symbol,tf,plan['as_of']))
    print(f"Plan {len(plan['symbols'])} non-BTC coins x 3 frames, {len(pending)} jobs pending, as-of {plan['as_of']}",flush=True)
    errors=[]
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        futures={pool.submit(work,job):job for job in pending}
        for index,future in enumerate(as_completed(futures),1):
            try:
                result=future.result()
            except Exception as e:
                result=dict(job=futures[future],error=repr(e))
            print(json.dumps(dict(completed=index,total=len(pending),**result)),flush=True)
            if 'error' in result:errors.append(result)
    if errors:
        raise SystemExit(f'{len(errors)} jobs failed. Completed jobs are preserved for resume.')
    print('ALL RESEARCH JOBS COMPLETE',flush=True)


if __name__=='__main__':
    main()
