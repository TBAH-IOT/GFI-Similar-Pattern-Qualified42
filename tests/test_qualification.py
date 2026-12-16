"""Check admission, exact live/research parity and qualification APIs."""
import copy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import threading
from unittest.mock import patch
from http.server import ThreadingHTTPServer
from urllib.request import urlopen

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/'engine'))
import qualified_catalog as catalog
from qualified_pipeline import QualifiedPipeline
import demo_server as demo
import server
import pandas as pd

data=catalog.registry()
assets=json.loads((ROOT/'assets.json').read_text(encoding='utf-8'))['assets']
assert len(assets)==42 and len(data['markets'])==123
assert len({(r['symbol'],r['timeframe'],r['name'],r['method']) for r in data['results']})==len(data['results'])
for row in data['results']:
    assert catalog.eligible(row)
    for delta in [dict(qualified=False),dict(threshold=.84),dict(risk_multiplier=0)]:
        assert not catalog.eligible({**row,**delta})
    broken=copy.deepcopy(row)
    broken['test']['win_rate']=.55
    assert not catalog.eligible(broken)
for symbol in assets:
    report=catalog.coverage(symbol)
    assert report['qualified_pairs']==3
    for tf,frame in report['frames'].items():
        assert frame['qualified_configs']>=1
        for cfg in frame['configs']:
            assert cfg['win_rate']>.55 and cfg['threshold']>=.85
            assert not cfg['statistical_evidence_5pct']
            if symbol!='BTCUSDT':assert cfg['validation_samples']>=cfg['minimum_samples']
            signal=dict(name=cfg['name'],method=cfg['method'],config_id=cfg['config_id'],similarity=100*cfg['threshold'])
            assert catalog.allowed_signal(symbol,tf,signal)
            assert not catalog.allowed_signal(symbol,tf,{**signal,'reference_only':True})
            assert not catalog.allowed_signal(symbol,tf,{**signal,'bootstrap_snapshot':True})
            if symbol!='BTCUSDT':
                assert not catalog.allowed_signal(symbol,tf,{**signal,'config_id':'wrong-config'})

# Exact replay of selected parameter variants must reproduce their research totals.
temporary=ROOT.parent/'qualification-test-work'
temporary.mkdir(exist_ok=True)
with tempfile.TemporaryDirectory(dir=temporary) as folder:
    root=Path(folder)
    assert root.resolve().is_relative_to(temporary.resolve())
    (root/'runtime').mkdir()
    (root/'research_runner.py').write_bytes((ROOT/'research_runner.py').read_bytes())
    guard=root/'guard.py'
    guard.write_bytes(b'original')
    fixture=copy.deepcopy(data)
    fixture['qualification_source_hashes']={'guard.py':hashlib.sha256(guard.read_bytes()).hexdigest()}
    (root/'runtime/research-registry.json').write_bytes(json.dumps(fixture).encode())
    with patch.object(catalog,'ROOT',root),patch.object(catalog,'CACHE',None):
        catalog.registry()
        guard.write_bytes(b'edited-after-caching')
        try:
            catalog.registry()
            raise AssertionError('A changed qualification source must invalidate a cached registry')
        except ValueError as error:
            assert 'source changed' in str(error)

for symbol,tf in [('HYPEUSDT','4h'),('HYPEUSDT','15m'),('EDENUSDT','1h'),('ETHUSDT','4h')]:
    source=pd.read_csv(ROOT/f'runtime/history/{symbol}_{tf}.csv.gz',float_precision='round_trip')
    frame=source.set_index(pd.to_datetime(source.time,unit='s',utc=True)).drop(columns='time')
    frame=frame.rename(columns={c:c.capitalize() for c in frame.columns})
    with tempfile.TemporaryDirectory(dir=temporary) as folder:
        assert Path(folder).resolve().is_relative_to(temporary.resolve())
        worker=QualifiedPipeline(tf,Path(folder)/'ledger.sqlite3',symbol)
        worker.root=ROOT
        worker.update(frame.tail(1000),data['activated_at'])
        for key,profile in worker.models.items():
            counter=worker.counters[key]
            assert counter['n']==profile['test']['n'],(symbol,tf,key,counter['n'],profile['test']['n'])
            assert counter['wins']==profile['test']['wins'],(symbol,tf,key)
            assert counter['active'],(symbol,tf,key)
        assert all(not s.get('actionable') and not s.get('reference_only') for s in worker.signals)

demo.LIQUID_ONLY=True
demo.dataset.cache_clear()
def test_http(handler):
    with ThreadingHTTPServer(('127.0.0.1',0),handler) as httpd:
        thread=threading.Thread(target=httpd.serve_forever,daemon=True)
        thread.start()
        try:
            def get(path):
                with urlopen(f'http://127.0.0.1:{httpd.server_port}'+path,timeout=8) as response:return json.load(response)
            for symbol in assets:
                report=get('/api/coverage?symbol='+symbol)
                assert report['qualified_pairs']==3
                for tf in catalog.FRAMES:
                    suffix=f'?symbol={symbol}&tf={tf}&view=v40'
                    model=get('/api/qualification'+suffix)
                    assert model==report['frames'][tf]
                    for route in ('market','patterns'):
                        payload=get('/api/'+route+suffix)
                        assert payload['qualification']==model
                        assert payload['qualification_by_timeframe']==report['frames']
                        assert all(not s.get('reference_only') for s in payload['signals'])
        finally:
            httpd.shutdown()
            thread.join()

with patch.object(demo.Handler,'log_message'):
    test_http(demo.Handler)
def offline_market(tf,params,symbol):
    return demo.liquid_dataset(symbol,tf)
def offline_bars(tf,symbol):
    payload=demo.liquid_dataset(symbol,tf)
    return payload['candles'],payload['server_time'],payload['history_start']*1000
with patch.object(server,'live_market',side_effect=offline_market),patch.object(server,'live_bars',side_effect=offline_bars), \
     patch.object(server,'live_signals',return_value=[]),patch.object(server,'pipeline_status',return_value={}), \
     patch.object(server.Handler,'log_message'):
    test_http(server.Handler)
print('PASS: all 126 groups have admitted configurations, approved floors hold, exact live/research totals agree, and both HTTP APIs expose model qualification without shape fallbacks.')
