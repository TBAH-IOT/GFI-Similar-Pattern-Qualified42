"""Publish only configurations that pass the declared 42 x 3 admission policy."""
import csv
import gzip
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import research_runner as r

JOBS=ROOT.parent/'qualification-jobs'
POLICY=json.loads((ROOT/'qualification-policy.json').read_text())


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def qualifying(row,floor):
    return row['test']['n']>=floor and row['test']['win_rate'] is not None and row['test']['win_rate']>POLICY['win_rate_gt']


def build():
    plan=json.loads((JOBS/'plan.json').read_text())
    expected=[(symbol,tf) for symbol in plan['symbols'] for tf in plan['timeframes']]
    missing=[f'{s}:{tf}' for s,tf in expected if not (JOBS/f'{s}_{tf}.json').exists()]
    if missing:raise ValueError('Unfinished base research: '+', '.join(missing))
    sources=['research_runner.py','tools/qualify_universe.py','tools/expand_qualified_configs.py',
        'tools/refine_detector_configs.py','tools/dense_detector_configs.py','qualification-policy.json',
        'qualification-dense-policy.json','research-settings.json','qualified_catalog.py','qualified_pipeline.py',
        'tools/build_qualified_registry.py']
    report=dict(schema=4,model_version=r.VERSION,model_hash=r.MODEL_HASH,catalog_hash=r.CATALOG_HASH,
        strategy_hash=r.STRATEGY_HASH,evaluation_hash=sha(ROOT/'research_runner.py'),
        qualification_source_hashes={name:sha(ROOT/name) for name in sources},
        research_as_of=plan['as_of'],created_at=int(time.time()*1000),policy=dict(r.POLICY),
        qualification_policy=POLICY,markets={},results=[],coverage_by_market={},
        historical_holdout_reused=True,
        evaluation_note=POLICY['holdout_reuse_caution'])
    report['policy']['coverage_target_per_market']=1
    report['policy']['configuration_selection']='Original calibration preferred, then declared similarity/risk and detector presets for uncovered groups; historical holdout selection is exploratory.'
    report['policy']['configuration_selection_uses_holdout_outcomes']=True
    report['policy']['research_design_reused_holdout']=True
    report['policy']['risk_distance']='full pattern height multiplied by the registered risk_multiplier, with symmetric TP and SL'
    report['policy']['coverage_floor_note']='User-authorized sample ladders, with absolute floors 15m=25, 1h=15, 4h=10. Reduced samples are labeled.'
    report['policy']['candidate_similarity_thresholds']=POLICY['similarity_thresholds']
    report['policy']['sample_ladder_by_timeframe']=POLICY['sample_ladder_by_timeframe']
    report['policy']['minimum_samples_by_market']={}
    evidence=ROOT/'research-evidence'
    evidence.mkdir(exist_ok=True)
    all_pvalues=[]
    selected_sources={}
    missing=[]
    for symbol,tf in expected:
        base=json.loads((JOBS/f'{symbol}_{tf}.json').read_text())
        assert base['as_of']==plan['as_of'] and base['model_hash']==r.MODEL_HASH
        assert base['settings_hash']==sha(ROOT/'research-settings.json')
        pools=[('original',base)]
        extra=ROOT.parent/'qualification-extra'/f'{symbol}_{tf}.json'
        if extra.exists():pools.append(('risk_similarity_grid',json.loads(extra.read_text())))
        for label in ('responsive','medium','smooth'):
            path=ROOT.parent/'qualification-refined'/f'{symbol}_{tf}_{label}.json'
            if path.exists():pools.append((label,json.loads(path.read_text())))
        for label in ('dense','dense_smoothed'):
            path=ROOT.parent/'qualification-dense'/f'{symbol}_{tf}_{label}.json'
            if path.exists():pools.append((label,json.loads(path.read_text())))
        minimum=POLICY['minimum_floor_by_timeframe'][tf]
        chosen=next(((stage,pool) for stage,pool in pools if any(qualifying(row,minimum) for row in pool['results'])),None)
        payload=dict(base=base,additional=[dict(stage=stage,research=pool) for stage,pool in pools[1:]])
        (evidence/f'{symbol}_{tf}.json.gz').write_bytes(gzip.compress(json.dumps(payload,separators=(',',':'),allow_nan=False).encode(),mtime=0))
        # Include every completed candidate search in the multiple-testing family.
        for _,pool in pools:all_pvalues.extend(row['p_value_vs_50'] for row in pool['results'])
        if chosen is None:
            missing.append(f'{symbol}:{tf}')
            chosen=('unqualified',base)
        stage,pool=chosen
        floor=next((n for n in POLICY['sample_ladder_by_timeframe'][tf] if any(qualifying(row,n) for row in pool['results'])),minimum)
        groups={}
        for row in pool['results']:
            groups.setdefault((row['name'],row['method']),[]).append(row)
        rows=[]
        for key,candidates in groups.items():
            passed=[row for row in candidates if qualifying(row,floor)]
            order=lambda row:(row.get('risk_multiplier',1.)==1.,row['threshold']==.85,
                -abs(row.get('risk_multiplier',1.)-1.),row['test']['n'],row['test']['win_rate'] or 0)
            best=dict(max(passed or candidates,key=order))
            best.update(qualified=bool(passed),minimum_test_samples=floor,
                risk_multiplier=best.get('risk_multiplier',1.),detector_profile=best.get('detector_profile','original'),
                qualification_stage=stage,statistical_evidence_5pct=False,
                low_sample=best['test']['n']<r.MIN_TEST_SAMPLES_BY_TF[tf],
                status='qualified' if passed else 'insufficient_test_samples' if best['test']['n']<floor else 'win_rate_not_above_55')
            rows.append(best)
        key=f'{symbol}:{tf}'
        meta={**pool['meta'],'minimum_test_samples':floor,'qualification_stage':stage}
        meta['history_sha256']=sha(ROOT/f'runtime/history/{symbol}_{tf}.csv.gz')
        meta['calibration_selection']='original frozen setup' if stage in ('original','risk_similarity_grid') else 'declared detector preset selected by historical holdout qualification'
        if pool.get('configuration_hash'):meta['configuration_hash']=pool['configuration_hash']
        report['markets'][key]=meta
        report['results'].extend(rows)
        report['policy']['minimum_samples_by_market'][key]=floor
        report['coverage_by_market'][key]=dict(qualified_configurations=sum(x['qualified'] for x in rows),
            minimum_samples=floor,nominal_minimum=r.MIN_TEST_SAMPLES_BY_TF[tf],stage=stage)
        selected_sources[key]=stage
    # A conservative family-size bound is recorded; no significance is claimed.
    report['tested_configurations']=len(all_pvalues)
    report['policy']['multiple_testing']='All attempted configurations are included in research-evidence; no independent significance claimed.'
    report['activated_at']=int(r.get_api('/api/v3/time')['serverTime'])
    r.atomic_json(ROOT/'research-results.json',report)
    registry={**report,'results':[row for row in report['results'] if row['qualified']]}
    r.atomic_json(ROOT/'runtime/research-registry.json',registry)
    with (ROOT/'research-results.csv').open('w',newline='',encoding='utf-8-sig') as out:
        writer=csv.writer(out)
        writer.writerow(['symbol','timeframe','name','method','threshold','risk_multiplier','detector_profile','minimum_samples','n','wins','win_rate','mean_net_return','qualified','low_sample','stage'])
        for row in report['results']:
            writer.writerow([row['symbol'],row['timeframe'],row['name'],row['method'],row['threshold'],row['risk_multiplier'],
                row['detector_profile'],row['minimum_test_samples'],row['test']['n'],row['test']['wins'],row['test']['win_rate'],
                row['test']['mean_net_return'],row['qualified'],row['low_sample'],row['qualification_stage']])
    print(json.dumps(dict(researched_groups=len(expected),passed_groups=len(expected)-len(missing),
        missing=missing,qualified_configurations=len(registry['results']),tested_configurations=report['tested_configurations'],
        stages=selected_sources),indent=2))
    if missing:raise SystemExit('Some groups still need research; no false qualification was issued.')


if __name__=='__main__':
    build()
