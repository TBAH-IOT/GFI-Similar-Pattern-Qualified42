"""Verify that each registered coin/timeframe has an admitted configuration."""
import argparse
import csv
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import qualified_catalog as catalog


def audit():
    assets=json.loads((ROOT/'assets.json').read_text(encoding='utf-8'))['assets']
    registry=catalog.registry()
    groups=[]
    for symbol in assets:
        report=catalog.coverage(symbol)
        for tf in catalog.FRAMES:
            frame=report['frames'][tf]
            configs=frame['configs']
            groups.append(dict(symbol=symbol,timeframe=tf,status=frame['status'],
                qualified_configurations=len(configs),low_sample_configurations=frame['low_sample_configs'],
                minimum_samples=registry['policy']['minimum_samples_by_market'].get(f'{symbol}:{tf}'),
                selected_config=configs[0] if configs else None))
    missing=[dict(symbol=g['symbol'],timeframe=g['timeframe']) for g in groups if not g['qualified_configurations']]
    byframe={tf:dict(expected=len(assets),passed=sum(g['timeframe']==tf and g['qualified_configurations']>0 for g in groups),
        configurations=sum(g['qualified_configurations'] for g in groups if g['timeframe']==tf),
        low_sample_groups=sum(g['timeframe']==tf and g['low_sample_configurations']>0 for g in groups))
        for tf in catalog.FRAMES}
    return dict(definition='A coin/timeframe is covered only if at least one configuration is admitted by the gate. Occurrences and shape references are not counted.',
        research_as_of_ms=registry['research_as_of'],activated_at=registry['activated_at'],
        coins=len(assets),expected_pairs=len(assets)*3,passed_pairs=len(groups)-len(missing),
        newly_evaluated_groups=sum(g['status']=='qualified' for g in groups),
        frozen_btc_groups=sum(g['status']=='frozen_baseline' for g in groups),
        qualified_configurations=sum(g['qualified_configurations'] for g in groups),
        low_sample_groups=sum(g['low_sample_configurations']>0 for g in groups),
        groups_below_previous_floor=sum(g['symbol']!='BTCUSDT' and g['minimum_samples']<{'15m':50,'1h':30,'4h':20}[g['timeframe']] for g in groups),
        nonpositive_mean_net_configurations=sum((r['test'].get('mean_net_return') or 0)<=0 for r in registry['results']),
        by_timeframe=byframe,missing=missing,groups=groups)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--write',action='store_true')
    parser.add_argument('--check',action='store_true')
    args=parser.parse_args()
    result=audit()
    if args.write:
        (ROOT/'qualification-coverage.json').write_bytes((json.dumps(result,ensure_ascii=False,indent=2)+'\n').encode())
        (ROOT/'demo-data/liquid/coverage.json').write_bytes((json.dumps(result,ensure_ascii=False,indent=2)+'\n').encode())
        with (ROOT/'qualified-configurations.csv').open('w',newline='',encoding='utf-8-sig') as out:
            writer=csv.writer(out)
            writer.writerow(['symbol','timeframe','source','config_id','name','method','similarity_threshold','risk_multiplier','test_n','win_rate','mean_net_return','minimum_samples','low_sample'])
            for group in result['groups']:
                cfg=group['selected_config'] or {}
                writer.writerow([group['symbol'],group['timeframe'],cfg.get('source'),cfg.get('config_id'),
                    cfg.get('name'),cfg.get('method'),cfg.get('threshold'),cfg.get('risk_multiplier'),
                    cfg.get('validation_samples'),cfg.get('win_rate'),cfg.get('mean_net_return'),cfg.get('minimum_samples'),cfg.get('low_sample')])
    if args.check and result!=json.loads((ROOT/'qualification-coverage.json').read_text(encoding='utf-8')):
        raise SystemExit('Qualification report differs from current registry')
    preview={k:v for k,v in result.items() if k!='groups'}
    print(json.dumps(preview,indent=2))
    if result['coins']!=42 or result['passed_pairs']!=126:
        raise SystemExit('Not every one of the 126 groups has an admitted configuration')


if __name__=='__main__':
    main()
