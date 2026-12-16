"""Download a common closed-candle snapshot for liquid Binance Spot coins."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
import gzip
import json
from pathlib import Path
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
BASE = 'https://data-api.binance.vision'
EXCLUSIONS = {
    'stablecoin_or_fiat': 'USDC USD1 RLUSD U RWUSD FDUSD EUR TUSD USDP DAI USDE USDD AEUR EURI'.split(),
    'tokenized_stock_or_fund': 'NVDAB SOXLB ANTB SPCXB MSTRB CRCLB SNDKB SOXSB MUB EWYB KORUB GOOGLB QQQB SNXXB'.split(),
    'gold': ['XAUT', 'PAXG'],
}
NAMES = {'BANK':'BANK', 'MIRA':'Mira', 'MEME':'Memecoin', 'AVAX':'Avalanche',
         'ARB':'Arbitrum', 'OPG':'OPG', 'AT':'AT', 'XPL':'Plasma', 'LUMIA':'Lumia',
         'QNT':'Quant', 'INJ':'Injective', 'XLM':'Stellar'}


def fetch(path, **params):
    url = BASE + path + ('?' + urlencode(params) if params else '')
    for attempt in range(3):
        try:
            with urlopen(Request(url, headers={'User-Agent':'GFI-Pattern-42/1.0'}), timeout=15) as resp:
                return json.load(resp)
        except (OSError, ValueError):
            if attempt == 2:
                raise
            time.sleep(attempt + 1)


def refresh(count,fixed_universe=False):
    tickers = fetch('/api/v3/ticker/24hr')
    exchange = fetch('/api/v3/exchangeInfo')
    excluded = {base for group in EXCLUSIONS.values() for base in group}
    symbols = {s['symbol']: s for s in exchange['symbols']
               if s['quoteAsset'] == 'USDT' and s['status'] == 'TRADING'
               and s['isSpotTradingAllowed'] and s['baseAsset'] not in excluded}
    top = sorted([t for t in tickers if t['symbol'] in symbols],
                 key=lambda t: (-float(t['quoteVolume']), t['symbol']))[:count]
    if fixed_universe:
        registered=json.loads((ROOT/'assets.json').read_text(encoding='utf-8'))['assets']
        by_symbol={t['symbol']:t for t in tickers}
        if any(s not in symbols or s not in by_symbol for s in registered):
            raise ValueError('An existing market is currently unavailable')
        top=[by_symbol[s] for s in registered]
    if len(top) != count:
        raise ValueError('Not enough eligible markets')
    as_of = min(t['closeTime'] for t in top)
    old = json.loads((ROOT/'assets.json').read_text(encoding='utf-8'))
    if not {'BTCUSDT','NEARUSDT','SOLUSDT'} <= {t['symbol'] for t in top}:
        raise ValueError('The existing baseline markets fell outside the requested universe')

    def download(job):
        symbol, tf, step, limit = job
        end = as_of // (1000*step) * 1000*step - 1
        raw = fetch('/api/v3/klines', symbol=symbol, interval=tf, endTime=end, limit=limit)
        minimum = 1 if tf == '1d' else 24
        if not isinstance(raw, list) or len(raw) < minimum or raw[-1][6] != end:
            raise ValueError(f'Incomplete closed bars: {symbol} {tf}')
        if any(b[0]-a[0] != step*1000 for a,b in zip(raw,raw[1:])):
            raise ValueError(f'Candle gap: {symbol} {tf}')
        return symbol, tf, [[r[0]//1000, *[float(v) for v in r[1:6]]] for r in raw]

    jobs = [(t['symbol'], tf, step, limit) for t in top
            for tf, step, limit in [('15m',900,1000),('1h',3600,1000),('4h',14400,1000),('1d',86400,100)]]
    frames = {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for index, (symbol, tf, rows) in enumerate(pool.map(download, jobs), 1):
            frames.setdefault(symbol, {})[tf] = rows
            if index % 24 == 0:
                print(f'Downloaded {index}/{len(jobs)} datasets', flush=True)
    folder = ROOT/'demo-data/liquid'
    folder.mkdir(exist_ok=True)
    assets, markets = {}, []
    # Publish only after all requests have succeeded.
    for ticker in top:
        symbol = ticker['symbol']
        base = symbols[symbol]['baseAsset']
        tick = next(f['tickSize'] for f in symbols[symbol]['filters'] if f['filterType']=='PRICE_FILTER')
        assets[symbol] = old['assets'].get(symbol, dict(ticker=base, name=NAMES.get(base,base),
            glyph=base[0], description=f'{NAMES.get(base,base)} · {symbol} · Binance Spot'))
        data = dict(symbol=symbol, updated_at=as_of, ticker_as_of_ms=ticker['closeTime'],
            min_move=float(tick), price_precision=max(0,-Decimal(tick).normalize().as_tuple().exponent),
            frames=frames[symbol], **{key:float(ticker[source]) for key,source in {
                'last':'lastPrice','change_24h':'priceChangePercent','high_24h':'highPrice',
                'low_24h':'lowPrice','volume_24h':'volume'}.items()})
        (folder/f'{symbol}.json.gz').write_bytes(gzip.compress(
            json.dumps(data,separators=(',',':'),allow_nan=False).encode(),mtime=0))
        markets.append(dict(symbol=symbol, quoteVolume=ticker['quoteVolume'], closeTime=ticker['closeTime']))
    catalog = dict(assets=assets, similar_assets={s:[p for p in old.get('similar_assets',{}).get(s,[]) if p in assets] for s in assets})
    ranking = dict(source=BASE+'/api/v3/ticker/24hr', as_of_ms=as_of,
        count=count, excluded_bases=sorted(excluded), exclusions=EXCLUSIONS, markets=markets)
    for path, doc in [(ROOT/'assets.json',catalog),(folder/'ranking.json',ranking)]:
        path.write_bytes((json.dumps(doc,ensure_ascii=False,indent=2)+'\n').encode())
    print(f'Saved {len(top)} coins, {len(jobs)} datasets, common as-of {as_of}', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--count',type=int,default=42)
    parser.add_argument('--fixed-universe',action='store_true')
    args = parser.parse_args()
    if args.count < 3:
        parser.error('--count must be at least 3')
    refresh(args.count,args.fixed_universe)
