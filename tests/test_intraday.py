"""Regressions for independent 42 x 3 selection and both HTTP APIs."""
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
each = engine.choose_each(SYMBOL, frames)
assert each['1h'] is native and each['4h'] is ref and each['15m'] is None
assert engine.coverage_report(SYMBOL,each)['covered_pairs'] == 2
assert engine.present(dict(symbol=SYMBOL,timeframe='4h',signals=[]), each)['coverage']['id'] == ref['id']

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
with patch.object(engine, 'scan_open', return_value=[]), patch.object(engine, 'scan_history', return_value=[]):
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
        return [dict(native, index=0, sign=1, height=2, available_at=bar['time']+3600)] if self.index == 0 else []


with patch.object(engine, 'Scanner', FixtureScanner):
    def replay(bars):
        return engine.scan_open(SYMBOL, '1h', engine.closed_window(bars, '1h', NOW))

    assert replay(bars_for('1h',48))[0]['bars_since_detection'] == 47
    assert not replay(bars_for('1h',49))
    expired = engine.scan_history(SYMBOL,'1h',engine.closed_window(bars_for('1h',49),'1h',NOW))
    assert len(expired)==1 and expired[0]['status']=='EXPIRED'
    for edge in (dict(low=98), dict(high=102), dict(low=98,high=102)):
        bars = bars_for('1h',48)
        bars[-1].update(edge)
        assert not replay(bars)
        history=engine.scan_history(SYMBOL,'1h',engine.closed_window(bars,'1h',NOW))
        expected='AMBIGUOUS' if len(edge)==2 else 'SL' if 'low' in edge else 'TP'
        assert len(history)==1 and history[0]['status']==expected
    engine.scan_open.cache_clear()
    engine.scan_references.cache_clear()

# Verify the original V41 mode still prioritizes the same native occurrence.
assert demo.snapshot_choice('BTCUSDT')['tf'] == '1h'
assert 'coverage_kind' not in demo.snapshot_choice('BTCUSDT')
demo.LIQUID_ONLY = True
demo.dataset.cache_clear()
demo.snapshot_choice.cache_clear()
demo.snapshot_choices.cache_clear()
ranking = json.loads((demo.LIQUID/'ranking.json').read_text(encoding='utf-8'))['markets']
assert len(set(row['symbol'] for row in ranking)) == len(ranking) == 42
assert len(demo.CATALOG['assets']) == 42
assert [float(m['quoteVolume']) for m in ranking] == sorted((float(m['quoteVolume']) for m in ranking), reverse=True)
kinds = {}
for market in ranking:
    symbol = market['symbol']
    choices = demo.snapshot_choices(symbol)
    for tf, choice in choices.items():
        assert choice and choice['symbol'] == symbol and choice['tf'] == tf
        assert choice['coverage_kind'] in ('scanner_reference','historical_reference','nearest_shape')
        assert choice['reference_only'] and not choice['actionable'] and choice['prediction'] is None
        assert choice.get('configured_win_rate') is None
        if choice['coverage_kind'] == 'scanner_reference':
            assert choice['status'] == 'OPEN' and choice['similarity'] >= 85
            assert 0 < choice['bars_since_detection'] < 48
        elif choice['coverage_kind'] == 'historical_reference':
            assert choice['status'] in ('TP','SL','EXPIRED','AMBIGUOUS')
            assert choice['similarity'] >= 85 and choice['closed_at'] is not None
            assert not engine.summary(symbol,choice,tf)['active']
        else:
            assert choice['status'] == 'REFERENCE'
            assert not engine.summary(symbol,choice,tf)['active']
        kinds[choice['coverage_kind']] = kinds.get(choice['coverage_kind'],0)+1
        view = demo.view_dataset(symbol, tf, 'v40')
        assert view['signals'] == [choice] and view['coverage']['id'] == choice['id']
        assert len(view['coverage_by_timeframe']) == 3
        assert all(p['time'] <= choice['detected_at'] for p in choice['points'])
        assert not demo.dataset(symbol,tf)['signals'], 'Must not mutate stored data'
    assert not demo.view_dataset(symbol,'1d','v40')['signals']
assert sum(kinds.values()) == 126


def check_http(handler):
    with ThreadingHTTPServer(('127.0.0.1',0),handler) as httpd:
        thread = threading.Thread(target=httpd.serve_forever,daemon=True)
        thread.start()
        try:
            def get(route, symbol, tf='1h'):
                url = f'http://127.0.0.1:{httpd.server_port}/api/{route}?symbol={symbol}&tf={tf}&view=v40'
                with urlopen(url, timeout=8) as response:
                    return json.load(response)
            for row in ranking:
                symbol = row['symbol']
                coverage = get('coverage',symbol)
                assert coverage['expected_pairs'] == coverage['covered_pairs'] == 3
                for tf in engine.FRAMES:
                    choice = demo.snapshot_choices(symbol)[tf]
                    for route in ('market','patterns'):
                        payload = get(route,symbol,tf)
                        assert payload['coverage'] == coverage['frames'][tf]
                        assert payload['coverage_by_timeframe'] == coverage['frames']
                        assert payload['symbol'] == symbol and payload['timeframe'] == tf
                        assert payload['signals'][0]['id'] == choice['id']
                        assert all(s['symbol'] == symbol and s['tf'] == tf for s in payload['signals'])
                        assert all(not s['actionable'] for s in payload['signals'])
            assert not get('market',SYMBOL,'1d')['signals']
        finally:
            httpd.shutdown()
            thread.join()


with patch.object(demo.Handler,'log_message'):
    check_http(demo.Handler)

def offline_bars(tf, symbol):
    d = demo.liquid_dataset(symbol, tf)
    return d['candles'], d['server_time'], d['history_start']*1000


now = demo.compact_snapshot(SYMBOL)['updated_at']
with patch.object(server, 'exchange_time', return_value=now), \
     patch.object(server, 'RESEARCH_MARKETS', set()), \
     patch.object(server, 'live_bars', side_effect=offline_bars), \
     patch.object(server, 'asset_metadata', side_effect=lambda s: {'symbol':s}), \
     patch.object(server.Handler,'log_message'), \
     patch.object(server, 'cached_upstream', return_value=dict(closeTime=now,
           lastPrice='1',priceChangePercent='1',highPrice='1',lowPrice='1',volume='1')):
    check_http(server.Handler)

print('PASS: 126/126 independent selections, open/historical/nearest states, exits, gaps, no look-ahead, both HTTP APIs across all 42 coins.')
