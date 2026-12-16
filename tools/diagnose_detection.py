"""Measure detector frequency and lifetimes on the packaged closed-candle data."""
from collections import Counter
import json
from pathlib import Path
from statistics import median
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import demo_server
import intraday
from research_runner import annotate
from occurrence_identity import collapse_occurrences
from research_model import Scanner, TF_SECONDS


def diagnose():
    ranking = json.loads((demo_server.LIQUID/'ranking.json').read_text(encoding='utf-8'))
    registry = json.loads((ROOT/'runtime/research-registry.json').read_text(encoding='utf-8'))
    rows, durations = [], {tf:[] for tf in intraday.FRAMES}
    for market in ranking['markets']:
        symbol = market['symbol']
        for tf in intraday.FRAMES:
            bars = demo_server.liquid_dataset(symbol,tf)['candles']
            step = TF_SECONDS[tf]
            scanner = Scanner(symbol,tf)
            raw = [s for bar in bars for s in scanner.step(bar)]
            events = [s for s in collapse_occurrences(raw) if s['index']>=120]
            arrays = tuple(np.array([b[key] for b in bars]) for key in ('time','open','high','low','close'))
            labeled = [annotate(s,arrays,step) for s in events]
            labels = [r for r in labeled if r is not None]
            complete = [r for r in labels if r['status'] not in ('GAP','PENDING')]
            held = [r['holding_bars'] for r in complete]
            durations[tf].extend(held)
            days = max(0,len(bars)-120)*step/86400
            rows.append(dict(symbol=symbol,timeframe=tf,source_bars=len(bars),warmup_bars=120,
                observed_days=round(days,4),raw_detections=len(raw),distinct_occurrences=len(events),
                detections_per_day=round(len(events)/days,4) if days else None,
                completed=len(complete),statuses=dict(Counter(r['status'] for r in labels)),
                median_holding_bars=median(held) if held else None,
                invalid_risk=sum(r is None for r in labeled)))
        print(f"Measured {symbol}", flush=True)
    groups = {}
    for tf in intraday.FRAMES:
        group = [r for r in rows if r['timeframe']==tf]
        rates = [r['detections_per_day'] for r in group if r['detections_per_day'] is not None]
        held = durations[tf]
        groups[tf] = dict(markets=len(group),median_occurrences_per_day=median(rates),
            min_occurrences_per_day=min(rates),max_occurrences_per_day=max(rates),
            median_holding_bars=median(held) if held else None,
            median_holding_hours=median(held)*TF_SECONDS[tf]/3600 if held else None,
            maximum_lifetime_hours=48*TF_SECONDS[tf]/3600,
            status_totals=dict(sum((Counter(r['statuses']) for r in group),Counter())))
    profiles = registry['results']
    return dict(as_of_ms=ranking['as_of_ms'], method='default Scanner, first confirmation per structure, last 1000 closed bars, first 120 bars excluded from frequency',
        interpretation='descriptive geometry benchmark over different calendar spans, no OOS qualification or forward performance estimate',
        by_timeframe=groups,
        registry=dict(markets=list(registry['markets']),configurations=len(profiles),
            qualified=sum(r['qualified'] for r in profiles),
            status_counts=dict(Counter(r['status'] for r in profiles)),
            statistical_evidence_5pct=sum(bool(r.get('statistical_evidence_5pct')) for r in profiles),
            floors=registry['policy'].get('minimum_samples_by_market'),
            holdout_used_to_select_floor=registry['policy'].get('coverage_selection_uses_holdout_outcomes')),
        results=rows)


if __name__ == '__main__':
    data = diagnose()
    path = ROOT/'demo-data/liquid/detection-diagnostics.json'
    path.write_bytes((json.dumps(data,indent=2,allow_nan=False)+'\n').encode())
    data.pop('results')
    print(json.dumps(data,indent=2))
