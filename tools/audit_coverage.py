"""Reproduce the synchronized top-30 intraday coverage report offline."""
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
        choice = intraday.choose(symbol, frames)
        rows.append(intraday.summary(symbol, choice))
    active = [r for r in rows if r['active']]
    return dict(as_of_utc=datetime.fromtimestamp(ranking['as_of_ms']/1000, timezone.utc).isoformat(),
                scope='Binance Spot USDT, closed candles, scanner only, no OOS replay',
                coins=len(rows), active_coins=len(active),
                by_timeframe=dict(Counter(r['timeframe'] for r in active)),
                reference_only=sum(r['reference_only'] for r in active),
                nearest_shape=sum(r['kind']=='nearest_shape' for r in rows),
                missing=[r['symbol'] for r in rows if not r['active']], results=rows)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--check', action='store_true', help='Compare with the published snapshot report')
    args = parser.parse_args()
    audit = report()
    print(json.dumps(audit, indent=2))
    if args.check and audit != json.loads((ROOT/'demo-data/liquid/coverage.json').read_text(encoding='utf-8')):
        raise SystemExit('Coverage differs from the packaged report.')
    if not audit['coins'] or audit['missing']:
        raise SystemExit('Incomplete active coverage.')
