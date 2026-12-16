"""Offline regression checks for one-per-coin intraday selection and both APIs."""
import json
from pathlib import Path
import sys
import threading
from http.server import ThreadingHTTPServer
from urllib.request import urlopen
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import demo_server as demo
import intraday as engine
import server


def bars_for(tf, count=60, price=100):
    step = engine.TF_SECONDS[tf]
    return [dict(time=NOW//1000 - (count-i)*step, open=price, high=price+1, low=price-1,
                 close=price, volume=1, closed=True) for i in range(count)]


NOW = 1800000000000
SYMBOL = 'ETHUSDT'
native = dict(symbol=SYMBOL, id='native', tf='1h', name='N', status='OPEN', similarity=87,
              available_at=NOW//1000-3600, points=[dict(time=NOW//1000-7200, value=99)], actionable=True)
ref = dict(native, tf='4h', id='reference', reference_only=True, actionable=False,
           available_at=NOW//1000-14400, similarity=100)
frames = {'1h': (bars_for('1h'), [native], NOW), '4h': (bars_for('4h'), [ref], NOW)}
assert engine.choose(SYMBOL, frames) is native
assert engine.choose(SYMBOL, {'4h': frames['4h']}) is ref
assert engine.choose(SYMBOL, {'1d': (bars_for('1d'), [dict(native,tf='1d')], NOW)}) is None
assert engine.choose(SYMBOL, {'1h': (bars_for('1h')[:-1], [native], NOW)}) is None
for changes in (dict(status='TP'), dict(status='EXPIRED'), dict(bootstrap_snapshot=True),
                dict(symbol='BTCUSDT'), dict(backfilled=True), dict(actionable=False),
                dict(available_at=NOW//1000-48*3600), dict(available_at=NOW//1000+3600)):
    assert engine.choose(SYMBOL, {'1h': (bars_for('1h'), [dict(native,**changes)], NOW)}) is None

data = bars_for('1h', 24)
data[0]['close'] = 99
window = engine.closed_window(data, '1h', NOW)
assert len(window) == 24
assert engine.closed_window(data + [dict(data[-1], time=NOW//1000, high=1e9, closed=False)], '1h', NOW) == window
assert len(engine.closed_window(data[:12]+data[13:], '1h', NOW)) == 11
assert not engine.closed_window(data[:-1] + [dict(data[-1], close=float('nan'))], '1h', NOW)
with patch.object(engine, 'scan_open', return_value=[]):
    comparison = engine.choose(SYMBOL, {'1h': (data, [], NOW)})
    assert comparison['coverage_kind'] == 'nearest_shape'
    assert not engine.summary(SYMBOL, comparison)['active']
    assert comparison['reference_only'] and not comparison['actionable'] and comparison['direction'] is None

# A later candle touching either boundary or the 48th closed bar retires a match.
class FixtureScanner:
    def __init__(self, *args):
        self.index = -1

    def step(self, bar):
        self.index += 1
        return [dict(native, index=0, height=2, available_at=bar['time']+3600)] if self.index == 0 else []


with patch.object(engine, 'Scanner', FixtureScanner):
    def replay(bars):
        return engine.scan_open(SYMBOL, '1h', engine.closed_window(bars, '1h', NOW))

    assert replay(bars_for('1h',48))[0]['bars_since_detection'] == 47
    assert not replay(bars_for('1h',49))
    for edge in (dict(low=98), dict(high=102), dict(low=98,high=102)):
        bars = bars_for('1h',48)
        bars[-1].update(edge)
        assert not replay(bars)
    engine.scan_open.cache_clear()

# Verify the original V41 handoff remains intact.
assert demo.snapshot_choice('BTCUSDT')['tf'] == '1h'
assert 'coverage_kind' not in demo.snapshot_choice('BTCUSDT')
demo.LIQUID_ONLY = True
demo.dataset.cache_clear()
demo.snapshot_choice.cache_clear()
ranking = json.loads((demo.LIQUID/'ranking.json').read_text(encoding='utf-8'))['markets']
assert len(set(row['symbol'] for row in ranking)) == len(ranking) == 30
assert [float(m['quoteVolume']) for m in ranking] == sorted((float(m['quoteVolume']) for m in ranking), reverse=True)
for market in ranking:
    symbol = market['symbol']
    choice = demo.snapshot_choice(symbol)
    assert choice and choice['symbol'] == symbol and choice['tf'] in engine.FRAMES
    assert choice['status'] == 'OPEN' and choice['coverage_kind'] == 'scanner_reference'
    assert choice['reference_only'] and not choice['actionable']
    assert choice['prediction'] is None and choice['configured_win_rate'] is None
    assert choice['similarity'] >= 85 and 0 < choice['bars_since_detection'] < 48
    count = 0
    for tf in (*engine.FRAMES, '1d'):
        view = demo.view_dataset(symbol, tf, 'v40')
        count += len(view['signals'])
        assert not demo.dataset(symbol, tf)['signals'], 'Must not mutate the stored snapshot'
        if tf == choice['tf']:
            assert view['signals'] == [choice] and view['coverage']['id'] == choice['id']
            assert all(p['time'] <= choice['detected_at'] for p in choice['points'])
        else:
            assert not view['signals']
    assert count == 1


def check_http(handler):
    with ThreadingHTTPServer(('127.0.0.1',0),handler) as httpd:
        thread = threading.Thread(target=httpd.serve_forever,daemon=True)
        thread.start()
        try:
            def get(route, tf='auto'):
                url = f'http://127.0.0.1:{httpd.server_port}/api/{route}?symbol={SYMBOL}&tf={tf}&view=v40'
                with urlopen(url, timeout=5) as response:
                    return json.load(response)
            coverage = get('coverage')
            assert coverage['active'] and coverage['reference_only']
            for route in ('market','patterns'):
                payload = get(route)
                assert payload['coverage'] == coverage and payload['timeframe'] == coverage['timeframe']
                assert payload['signals'][0]['id'] == coverage['id']
                assert not get(route,'1d')['signals']
        finally:
            httpd.shutdown()
            thread.join()


check_http(demo.Handler)
eth = demo.compact_snapshot(SYMBOL)
def offline_bars(tf, symbol):
    d = demo.liquid_dataset(symbol, tf)
    return d['candles'], d['server_time'], d['history_start']*1000


with patch.object(server, 'exchange_time', return_value=eth['updated_at']), \
     patch.object(server, 'live_bars', side_effect=offline_bars), \
     patch.object(server, 'asset_metadata', return_value={'symbol':SYMBOL}), \
     patch.object(server, 'cached_upstream', return_value=dict(closeTime=eth['updated_at'],
           lastPrice='1',priceChangePercent='1',highPrice='1',lowPrice='1',volume='1')):
    check_http(server.Handler)

print('PASS: 30/30, one active reference per coin, native priority, 48-bar exits, no look-ahead, live and snapshot APIs.')
