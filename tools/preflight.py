"""Verify the qualified-configuration package, source guards and all 126 groups."""
import argparse
import ast
import csv
import gzip
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]


def audit(root,runtime=False):
    manifest=json.loads((root/'SHA256SUMS.json').read_text(encoding='utf-8'))
    for name,digest in manifest.items():
        path=(root/name).resolve()
        assert path.is_relative_to(root.resolve()) and path.is_file(),name
        with path.open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==digest,name
    required=['qualified_catalog.py','qualified_pipeline.py','qualification-policy.json','qualification-dense-policy.json',
        'qualification-coverage.json','qualified-configurations.csv','tools/audit_qualification.py',
        'tools/qualify_universe.py','tools/expand_qualified_configs.py','tools/refine_detector_configs.py',
        'tools/dense_detector_configs.py','tools/build_qualified_registry.py',
        'static/qualified-configurations.js','tests/test_qualification.py']
    assert all((root/name).is_file() and name in manifest for name in required)
    python_files=[*root.glob('*.py'),*(root/'engine').glob('*.py'),*(root/'tools').glob('*.py'),*(root/'tests').glob('*.py')]
    for path in python_files:ast.parse(path.read_text(encoding='utf-8-sig'),filename=str(path))
    sys.path.insert(0,str(root))
    import qualified_catalog as catalog
    data=catalog.registry()
    assets=json.loads((root/'assets.json').read_text(encoding='utf-8'))['assets']
    assert len(assets)==42
    verified=0
    for symbol in assets:
        coverage=catalog.coverage(symbol)
        assert coverage['qualified_pairs']==3,symbol
        for tf,frame in coverage['frames'].items():
            assert frame['qualified_configs']>=1,(symbol,tf)
            if symbol!='BTCUSDT':
                name=f'{symbol}:{tf}'
                path=root/f'runtime/history/{symbol}_{tf}.csv.gz'
                assert path.is_file()
                with path.open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==data['markets'][name]['history_sha256'],name
                with gzip.open(path,'rt',encoding='utf-8') as f:
                    assert next(csv.reader(f))==['time','open','high','low','close','volume']
            verified+=1
    summary=dict(passed=True,manifest_files=len(manifest),python_files_parsed=len(python_files),
        registered_coins=len(assets),verified_groups=verified,
        qualified_configurations=sum(catalog.coverage(symbol)['frames'][tf]['qualified_configs'] for symbol in assets for tf in catalog.FRAMES),
        qualified_non_btc_configurations=len(data['results']),
        btc_frozen_groups=3,non_btc_researched_groups=len(data['markets']))
    if runtime:
        from qualified_pipeline import QualifiedPipeline
        for key in data['markets']:
            symbol,tf=key.split(':')
            pipeline=QualifiedPipeline(tf,root/f'runtime/{symbol}_{tf}-preflight.sqlite3',symbol)
            assert pipeline._load(data['activated_at']) and pipeline.models,key
        summary['qualified_pipeline_groups_loaded']=len(data['markets'])
    return summary


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--runtime',action='store_true')
    args=parser.parse_args()
    print(json.dumps(audit(ROOT,args.runtime),indent=2))
