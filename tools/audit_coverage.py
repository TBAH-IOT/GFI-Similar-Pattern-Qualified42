"""Reproduce the 42 x 3 closed-candle coverage report offline."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import demo_server
import intraday


def report():
    ranking = json.loads((demo_server.LIQUID / 'ranking.json').read_text(encoding='utf-8'))
    rows = []
    for market in ranking['markets']:
        symbol = market['symbol']
        frames = {}
        for tf in intraday.FRAMES:
            data = demo_server.liquid_dataset(symbol, tf)
            frames[tf] = data['candles'], [], data['server_time']
        choices = intraday.choose_each(symbol, frames)
        rows.extend(intraday.summary(symbol, choices[tf], tf) for tf in intraday.FRAMES)
    covered = [r for r in rows if r['id']]
    active = [r for r in rows if r['active']]
    missing = [dict(symbol=r['symbol'],timeframe=r['timeframe']) for r in rows if not r['id']]
    counts = Counter(r['symbol'] for r in covered)
    by_frame = {tf:dict(pairs=len(ranking['markets']),
                covered=sum(r['timeframe']==tf for r in covered),
                detected=sum(r['timeframe']==tf and r['detected'] for r in rows),
                active=sum(r['timeframe']==tf for r in active),
                historical_reference=sum(r['timeframe']==tf and r['kind']=='historical_reference' for r in rows),
                nearest_shape=sum(r['timeframe']==tf and r['kind']=='nearest_shape' for r in rows))
                for tf in intraday.FRAMES}
    return dict(as_of_utc=datetime.fromtimestamp(ranking['as_of_ms']/1000, timezone.utc).isoformat(),
                scope='Binance Spot USDT, one selection for every coin and timeframe, closed candles, no OOS replay',
                coins=len(ranking['markets']), timeframes=list(intraday.FRAMES),
                expected_pairs=len(ranking['markets'])*len(intraday.FRAMES),
                covered_pairs=len(covered), active_pairs=len(active),
                detected_pairs=sum(r['detected'] for r in rows),
                fully_covered_coins=sum(n==len(intraday.FRAMES) for n in counts.values()),
                reference_only=sum(r['reference_only'] for r in covered),
                historical_reference=sum(r['kind']=='historical_reference' for r in rows),
                nearest_shape=sum(r['kind']=='nearest_shape' for r in rows),
                by_timeframe=by_frame, missing=missing, results=rows)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--check', action='store_true', help='Compare with the published snapshot report')
    parser.add_argument('--require-active', action='store_true', help='Also require every pair to have an open detector match')
    args = parser.parse_args()
    audit = report()
    print(json.dumps(audit, indent=2))
    if args.check and audit != json.loads((ROOT/'demo-data/liquid/coverage.json').read_text(encoding='utf-8')):
        raise SystemExit('Coverage differs from the packaged report.')
    if audit['coins'] != 42 or audit['missing'] or audit['detected_pairs'] != audit['expected_pairs']:
        raise SystemExit('Incomplete 42 x 3 detected pattern coverage.')
    if args.require_active and audit['active_pairs'] != audit['expected_pairs']:
        raise SystemExit('Some pairs only have closed historical or unconfirmed nearest-shape references.')
