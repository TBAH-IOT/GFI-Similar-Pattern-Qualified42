"""Compare research labels to live settlement and detector modes on the same bars."""
import json
from pathlib import Path
import sys
import tempfile

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import intraday
import demo_server
from research_model import Scanner, TF_SECONDS
from expanding_pipeline import ExpandingPipeline
from research_runner import annotate


checked = 0
for tf in intraday.FRAMES:
    step = TF_SECONDS[tf]
    for sign in (1,-1):
        for case in ('TP','SL','AMBIGUOUS','EXPIRED','PENDING','gap_stop'):
            bars = [dict(time=i*step,open=100.,high=101.,low=99.,close=100.,volume=1.)
                    for i in range(12 if case=='PENDING' else 51)]
            if case in ('TP','AMBIGUOUS'):
                bars[3]['high' if sign==1 else 'low'] = 102. if sign==1 else 98.
            if case in ('SL','AMBIGUOUS'):
                bars[3]['low' if sign==1 else 'high'] = 98. if sign==1 else 102.
            if case == 'gap_stop':
                bars[3].update(open=97. if sign==1 else 103.,
                    high=99. if sign==1 else 104.,low=96. if sign==1 else 101.,
                    close=98. if sign==1 else 103.)
            event = dict(index=0,sign=sign,height=2.)
            arrays = tuple(np.array([b[k] for b in bars]) for k in ('time','open','high','low','close'))
            expected = annotate(event,arrays,step)
            with tempfile.TemporaryDirectory() as folder:
                worker = ExpandingPipeline(tf,Path(folder)/'ledger.sqlite3','NEARUSDT')
                worker.anchor=0
                worker.policy=dict(sample_policy_mode='fixed',min_test_samples=50)
                worker.activated_at=0
                worker.registry_hash='fixture'
                key=('Fixture','Method')
                worker.counters={key:dict(n=0,wins=0,net_sum=0.,ambiguous=0,expired=0,
                    opposite_wins=0,active=False,last_transition=None)}
                worker.pending={'event':dict(event,id='event',name=key[0],method=key[1],available_at=step)}
                outcomes = [row for bar in bars[1:] for row in worker._settle(bar)]
                if case == 'PENDING':
                    assert not outcomes and worker.pending
                else:
                    assert len(outcomes)==1
                    actual=outcomes[0]
                    assert actual[8] == int(expected['win']) and actual[9] == expected['status']
                    assert abs(actual[10]-expected['net_return'])<1e-12
                    assert actual[7] == bars[expected['exit_index']]['time']+step
                checked += 1

registry=json.loads((ROOT/'runtime/research-registry.json').read_text(encoding='utf-8'))
for market,profile in registry['markets'].items():
    symbol,tf=market.split(':')
    bars=demo_server.liquid_dataset(symbol,tf)['candles'][-256:]
    def project(signal):
        return tuple(signal[k] for k in ('index','name','method','score','height','sign'))
    batch=Scanner(symbol,tf,calibration=profile['calibration'])
    expected=[project(s) for bar in bars for s in batch.step(bar,detail=False)]
    live=Scanner(symbol,tf,calibration=profile['calibration'])
    actual=[]
    for start in range(0,len(bars),17):
        actual.extend(project(s) for bar in bars[start:start+17] for s in live.step(bar))
    assert actual==expected,(market,'raw detector mismatch')
    checked += 1

for was_active,wins,n,want in [(False,55,100,False),(True,55,100,True),
        (True,54,100,False),(False,28,50,True),(True,28,49,False)]:
    counter=dict(n=n,wins=wins,active=was_active,last_transition=None)
    ExpandingPipeline.apply_gate(counter,50,0)
    assert counter['active'] is want
    checked += 1
print(f'PASS: {checked} lifecycle, detector-mode and admission-boundary checks. No production OOS replay is claimed.')
