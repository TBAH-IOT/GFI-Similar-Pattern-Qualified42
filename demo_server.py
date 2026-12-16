"""Offline snapshot server with the Qualified42 configuration catalog."""
import argparse
import copy
from functools import lru_cache
import gzip
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading
from urllib.parse import parse_qs, urlparse
import webbrowser

from occurrence_horizon import OccurrenceHorizonService
from occurrence_horizon_v40 import OccurrenceHorizonV40
import intraday
import qualified_catalog

ROOT=Path(__file__).resolve().parent
V39_HORIZON = OccurrenceHorizonService(ROOT)
V40_HORIZON = OccurrenceHorizonV40(ROOT)
CATALOG = json.loads((ROOT/'assets.json').read_text(encoding='utf-8'))
LIQUID = ROOT/'demo-data/liquid'
LIQUID_ONLY = False


@lru_cache(maxsize=4)
def compact_snapshot(symbol):
    path = LIQUID/f'{symbol}.json.gz'
    if not path.is_file():
        raise ValueError('Chưa có snapshot cho coin này.')
    with gzip.open(path, 'rt', encoding='utf-8') as f:
        return json.load(f)


def liquid_dataset(symbol, tf):
    raw = compact_snapshot(symbol)
    bars = [dict(zip(intraday.FIELDS, row), closed=True) for row in raw['frames'][tf]]
    asset = dict(CATALOG['assets'][symbol], symbol=symbol, quote='USDT',
                 price_precision=raw['price_precision'], min_move=raw['min_move'])
    now = raw['updated_at']
    meta = dict(status='snapshot' if tf in intraday.FRAMES else 'disabled',
                evaluated_bars=0, expected_bars=0, qualified_models=0, pattern_count=0)
    return dict(symbol=symbol, asset=asset, timeframe=tf, candles=bars, signals=[], pipeline=meta,
                mode='snapshot', source='Binance Spot', snapshot_as_of=now, server_time=now,
                updated_at=now, history_start=bars[0]['time'], data_end=bars[-1]['time'],
                as_of=bars[-1]['time'], dataset_rows=len(bars), has_next=False, scanned_bars=0,
                **{k: raw[k] for k in ('last','change_24h','high_24h','low_24h','volume_24h')})

@lru_cache(maxsize=16)
def dataset(symbol,tf):
    path=ROOT/'demo-data'/f'{symbol}_{tf}.json.gz'
    if LIQUID_ONLY or not path.is_file():
        return liquid_dataset(symbol, tf)
    with gzip.open(path,'rt',encoding='utf-8') as source: return json.load(source)

@lru_cache(maxsize=128)
def snapshot_choice(symbol):
    frames = {}
    for tf in intraday.FRAMES:
        try:
            data = dataset(symbol, tf)
        except ValueError:
            continue
        frames[tf] = data['candles'], data['signals'], data['server_time']
    return intraday.choose(symbol, frames)


@lru_cache(maxsize=128)
def snapshot_choices(symbol):
    frames = {}
    for tf in intraday.FRAMES:
        try:
            data = dataset(symbol, tf)
        except ValueError:
            continue
        frames[tf] = data['candles'], data['signals'], data['server_time']
    return intraday.choose_each(symbol, frames)


def view_dataset(symbol, tf, view):
    """Return an isolated snapshot with the requested occurrence policy."""
    data = copy.deepcopy(dataset(symbol, tf))
    if data['signals'] and tf in intraday.FRAMES and view in ('v39', 'v40'):
        service = V40_HORIZON if view == 'v40' else V39_HORIZON
        service.observe(symbol, tf, data.get('candles', []))
        data['signals'] = [service.extend(signal, symbol, tf) for signal in data.get('signals', [])]
    data['signals'] = [{**s,'actionable':False} for s in data['signals'] if qualified_catalog.allowed_signal(symbol, tf, s)]
    return qualified_catalog.decorate(data)

class Handler(SimpleHTTPRequestHandler):
    def __init__(self,*args,**kwargs): super().__init__(*args,directory=str(ROOT/'static'),**kwargs)
    def do_GET(self):
        route=urlparse(self.path)
        if route.path=='/':
            query = route.query or 'v=41&build=github-v41'
            self.send_response(302);self.send_header('Location',f'index.html?{query}#chart-panel');self.end_headers();return
        if not route.path.startswith('/api/'): return super().do_GET()
        try:
            catalog=CATALOG
            if route.path=='/api/assets': result={**catalog,'pattern_timeframes':['15m','1h','4h'],'timeframes':['15m','1h','4h','1d']}
            elif route.path=='/api/health':
                result={'ok':True,'mode':'snapshot','liquid_only':LIQUID_ONLY,
                        'liquid':json.loads((LIQUID/'ranking.json').read_text(encoding='utf-8'))}
                if not LIQUID_ONLY:
                    result['manifest']=json.loads((ROOT/'demo-data/manifest.json').read_text(encoding='utf-8'))
            elif route.path=='/api/research': result={'progress':{'status':'complete'},'report':json.loads((ROOT/'research-results.json').read_text(encoding='utf-8'))}
            elif route.path == '/api/btc-baseline':
                result = json.loads((ROOT/'btc-baseline.json').read_text(encoding='utf-8'))
            elif route.path == '/api/research.csv':
                body = (ROOT/'research-results.csv').read_bytes()
                self.send_response(200)
                self.send_header('Content-Type', 'text/csv; charset=utf-8')
                self.send_header('Content-Disposition', 'attachment; filename="gfi-near-sol-price-patterns.csv"')
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            elif route.path=='/api/catalog': result=json.loads((ROOT/'pattern-catalog.json').read_text(encoding='utf-8'))
            else:
                params=parse_qs(route.query);symbol=params.get('symbol',['BTCUSDT'])[0].upper();tf=params.get('tf',['1h'])[0]
                if symbol not in catalog['assets']: raise ValueError('Coin không hợp lệ.')
                if route.path == '/api/coverage':
                    return self.json_response(qualified_catalog.coverage(symbol))
                if route.path == '/api/qualification':
                    if tf not in intraday.FRAMES:
                        raise ValueError('Cấu hình chỉ hỗ trợ 15m, 1h và 4h.')
                    report=qualified_catalog.coverage(symbol)
                    return self.json_response(report['frames'].get(tf) or report)
                if tf == 'auto' and route.path in ('/api/market', '/api/patterns'):
                    tf = '1h'
                if tf not in [*intraday.FRAMES,'1d']: raise ValueError('Khung không hợp lệ.')
                view=params.get('view',['v39'])[0]
                data=view_dataset(symbol,tf,view)
                if route.path=='/api/market': result=data
                elif route.path=='/api/patterns': result={key:data[key] for key in ['symbol','timeframe','signals','server_time','source','pipeline','mode','qualification','qualification_by_timeframe','qualification_as_of'] if key in data}
                elif route.path=='/api/tick': result={**{key:data[key] for key in ['symbol','timeframe','last','change_24h','high_24h','low_24h','volume_24h','updated_at','source','mode']},'candles':data['candles'][-3:]}
                else: self.send_error(404);return
            self.json_response(result)
        except (ValueError,FileNotFoundError) as error: self.json_response({'error':str(error)},400)
    def json_response(self,data,status=200):
        body=json.dumps(data,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode('utf-8')
        self.send_response(status);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(body)

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--host',default='127.0.0.1');parser.add_argument('--port',type=int,default=8767);parser.add_argument('--open',action='store_true')
    group=parser.add_mutually_exclusive_group()
    group.add_argument('--liquid',action='store_true',help='Use the synchronized 42-coin snapshot (default)')
    group.add_argument('--legacy',action='store_true',help='Use the original V41 snapshots for BTC, NEAR and SOL')
    args=parser.parse_args()
    LIQUID_ONLY = not args.legacy
    address=f'http://{args.host}:{args.port}'
    httpd=ThreadingHTTPServer((args.host,args.port),Handler)
    print(f'GFI pre-scanned snapshot demo: {address}',flush=True)
    print('Offline snapshot with the Qualified42 configuration catalog. Prices and occurrences are frozen.',flush=True)
    if args.open: threading.Timer(.3,lambda:webbrowser.open(address)).start()
    try: httpd.serve_forever()
    except KeyboardInterrupt: pass
    finally: httpd.server_close()
