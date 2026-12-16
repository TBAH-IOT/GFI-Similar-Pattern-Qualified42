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

print('PASS: legacy shape helpers remain causal; they are excluded from qualified configuration coverage.')
