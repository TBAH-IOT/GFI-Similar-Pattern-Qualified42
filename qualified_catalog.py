"""Read eligible configurations and keep admission distinct from occurrences."""
import hashlib
import json
from pathlib import Path
import threading

ROOT=Path(__file__).resolve().parent
FRAMES=('15m','1h','4h')
LOCK=threading.RLock()
CACHE=None


def eligible(row):
    test=row.get('test',{})
    n=test.get('n',0)
    rate=test.get('win_rate')
    minimum=row.get('minimum_test_samples',10**9)
    wins=test.get('wins',-1)
    absolute={'15m':25,'1h':15,'4h':10}.get(row.get('timeframe'),10**9)
    return bool(row.get('qualified') and isinstance(n,int) and n>=max(minimum,absolute) and
                isinstance(wins,int) and 0<=wins<=n and isinstance(rate,(int,float)) and .55<rate<=1 and
                abs(rate-wins/n)<1e-12 and row.get('threshold') in (.85,.90,.95) and
                row.get('risk_multiplier',1) in (.25,.5,.75,1.,1.25,1.5))


def registry():
    global CACHE
    path=ROOT/'runtime/research-registry.json'
    source_stamps=tuple((name,(ROOT/name).stat().st_mtime_ns,(ROOT/name).stat().st_size)
        for name in CACHE[1].get('qualification_source_hashes',{})) if CACHE else ()
    version=(path.stat().st_mtime_ns,path.stat().st_size,source_stamps)
    with LOCK:
        if CACHE and CACHE[0]==version:return CACHE[1]
        data=json.loads(path.read_text(encoding='utf-8'))
        import sys
        sys.path.insert(0,str(ROOT/'engine'))
        from research_model import MODEL_HASH,CATALOG_HASH
        from strategy_catalog import STRATEGY_HASH
        for field,expected in [('model_hash',MODEL_HASH),('catalog_hash',CATALOG_HASH),('strategy_hash',STRATEGY_HASH)]:
            if data.get(field)!=expected:raise ValueError('Invalid qualification registry identity')
        if data.get('evaluation_hash')!=hashlib.sha256((ROOT/'research_runner.py').read_bytes()).hexdigest():
            raise ValueError('Evaluation source changed')
        for name,digest in data.get('qualification_source_hashes',{}).items():
            path=(ROOT/name).resolve()
            if not path.is_relative_to(ROOT) or not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=digest:
                raise ValueError('Qualification source changed: '+name)
        if not data.get('qualification_source_hashes'):
            raise ValueError('Run the complete 42-coin qualification build first')
        source_stamps=tuple((name,(ROOT/name).stat().st_mtime_ns,(ROOT/name).stat().st_size)
            for name in data.get('qualification_source_hashes',{}))
        version=(version[0],version[1],source_stamps)
        CACHE=(version,data)
        return data


def configurations(symbol,tf):
    if tf not in FRAMES:return []
    if symbol=='BTCUSDT':
        baseline=json.loads((ROOT/'btc-baseline.json').read_text(encoding='utf-8'))
        if hashlib.sha256((ROOT/'engine/similar_engine.py').read_bytes()).hexdigest()!=baseline['source_sha256']:
            raise ValueError('Frozen BTC baseline changed')
        output=[]
        for profile in baseline['profiles']:
            if profile['timeframe']!=tf:continue
            for name,cfg in profile['patterns'].items():
                if cfg['win_rate']<=.55:continue
                output.append(dict(config_id='btc-'+tf+'-'+profile['method']+'-'+name,
                    name=name,method=profile['method'],threshold=cfg.get('sim_threshold') or .85,
                    risk_multiplier=1.,validation_samples=None,win_rate=cfg['win_rate'],
                    minimum_samples=None,low_sample=False,source='frozen_btc',mean_net_return=None,
                    statistical_evidence_5pct=False))
        return output
    data=registry()
    output=[]
    for row in data['results']:
        if row['symbol']!=symbol or row['timeframe']!=tf or not eligible(row):continue
        test=row['test']
        base=data['policy']['min_test_samples_by_timeframe'][tf]
        output.append(dict(config_id=row['config_id'],name=row['name'],display_name=row.get('display_name'),
            method=row['method'],threshold=row['threshold'],risk_multiplier=row.get('risk_multiplier',1.),
            validation_samples=test['n'],win_rate=test['win_rate'],minimum_samples=row['minimum_test_samples'],
            low_sample=row['minimum_test_samples']<base,source='historical_oos_exploratory',
            mean_net_return=test.get('mean_net_return'),detector_profile=row.get('detector_profile','original'),
            statistical_evidence_5pct=False))
    return sorted(output,key=lambda r:(-r['validation_samples'],-r['win_rate'],r['name'],r['method']))


def coverage(symbol):
    data=registry()
    frames={}
    for tf in FRAMES:
        configs=configurations(symbol,tf)
        frames[tf]=dict(symbol=symbol,timeframe=tf,status='frozen_baseline' if symbol=='BTCUSDT' else
            'qualified' if configs else 'not_qualified',qualified_configs=len(configs),
            low_sample_configs=sum(c['low_sample'] for c in configs),configs=configs)
    return dict(symbol=symbol,expected_pairs=3,qualified_pairs=sum(bool(r['configs']) for r in frames.values()),
                as_of_ms=data['research_as_of'],activated_at=data['activated_at'],frames=frames)


def decorate(data):
    report=coverage(data['symbol'])
    frame=report['frames'].get(data['timeframe'])
    return {**data,'qualification':frame,'qualification_by_timeframe':report['frames'],
            'qualification_as_of':report['as_of_ms']}


def allowed_signal(symbol,tf,signal):
    if signal.get('reference_only') or signal.get('bootstrap_snapshot'):return False
    for cfg in configurations(symbol,tf):
        if signal['name']==cfg['name'] and signal['method']==cfg['method']:
            if symbol!='BTCUSDT' and signal.get('config_id')!=cfg['config_id']:continue
            return signal.get('similarity',0)>=100*cfg['threshold']
    return False
