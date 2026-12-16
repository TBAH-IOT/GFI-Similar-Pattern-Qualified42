"""Incremental evaluation of approved configurations with declared risk multipliers."""
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
from contextlib import closing

sys.path.insert(0,str(Path(__file__).resolve().parent/'engine'))

import pandas as pd
import numpy as np

from qualified_catalog import eligible,registry
from expanding_pipeline import ExpandingPipeline
from research_model import Scanner,TF_SECONDS
from strategy_catalog import variants,BY_STRATEGY
from eligibility import minimum_samples
from pipeline import scan_cutoff


class QualifiedPipeline(ExpandingPipeline):
    def _tail(self,start,now_ms):
        """Fetch missing live bars without modifying frozen research inputs."""
        from research_runner import get_api
        step=TF_SECONDS[self.tf]
        records=[]
        for begin in range(start*1000,now_ms+1,1000*step*1000):
            raw=get_api('/api/v3/klines',symbol=self.symbol,interval=self.tf,
                startTime=begin,endTime=min(now_ms,begin+1000*step*1000-1),limit=1000)
            for row in raw:
                if int(row[6])>=now_ms:continue
                ts=int(row[0])//1000
                op,high,low,close,volume=[float(v) for v in row[1:6]]
                expected=start+len(records)*step
                if ts!=expected or not np.isfinite([op,high,low,close,volume]).all() or not (
                    0<low<=min(op,close)<=max(op,close)<=high) or volume<0:
                    raise ValueError('Invalid or missing closed candle in live backfill')
                records.append(dict(time=ts,open=op,high=high,low=low,close=close,volume=volume))
        if start < (now_ms//(1000*step))*step and (not records or records[-1]['time']+step != (now_ms//(1000*step))*step):
            raise ValueError('Live backfill did not reach the latest closed candle')
        return pd.DataFrame(records)

    def _load(self,now_ms):
        # The common loader checks geometry/strategy/evaluation identities.
        # The qualification loader also checks the extended research/runtime sources.
        registry()
        if not super()._load(now_ms):return False
        self.models={key:row for key,row in self.models.items() if eligible(row)}
        self.counters={key:value for key,value in self.counters.items() if key in self.models}
        self.return_history={key:value for key,value in self.return_history.items() if key in self.models}
        return True

    def update(self,df,now_ms):
        step=TF_SECONDS[self.tf]
        if not self._load(now_ms) or not self.models:
            with self.lock:
                self.signals=[]
                self.meta.update(status='no_qualified_patterns',qualified_models=0,checked_at=now_ms)
            return []
        current=df.rename(columns={c:c.lower() for c in df.columns}).copy()
        current['time']=[int(t.timestamp()) for t in current.index]
        current=current.reset_index(drop=True)
        boot=self.scanner is None
        if boot:
            history=pd.read_csv(self.root/f'runtime/history/{self.symbol}_{self.tf}.csv.gz',float_precision='round_trip')
            pieces=[history,current]
            if len(current) and int(current.time.iloc[0])>int(history.time.iloc[-1])+step:
                pieces.append(self._tail(int(history.time.iloc[-1])+step,now_ms))
            source=pd.concat(pieces,ignore_index=True).drop_duplicates('time',keep='last').sort_values('time')
            source=source[(source.time+step)*1000<=now_ms].reset_index(drop=True)
            self.scanner=Scanner(self.symbol,self.tf,calibration=self.calibration)
        else:
            source=current[current.time>self.last_time].reset_index(drop=True)
            if len(source) and int(source.time.iloc[0])>self.last_time+step:
                source=self._tail(self.last_time+step,now_ms)
        cutoff=scan_cutoff(now_ms)
        with self.lock:
            self.meta.update(status='backfilling' if boot else 'catching_up' if len(source) else 'live',
                expected_bars=len(source),evaluated_bars=0,checked_at=now_ms,error=None,
                oos_qualified_models=len(self.models),minimum_samples=self.min_samples)
        records=[]
        for position,bar in enumerate(source.to_dict('records'),1):
            ts=int(bar['time'])
            if self.last_time is not None and ts-self.last_time!=step:
                next_index=self.scanner.i+1
                self.scanner=Scanner(self.symbol,self.tf,calibration=self.calibration)
                self.scanner.i=next_index-1
                self.pending.clear()
            if ts>=self.anchor:records.extend(self._settle(bar))
            for raw in self.scanner.step(bar):
                for signal in variants(raw):
                    key=(signal['name'],signal['method'])
                    profile=self.models.get(key)
                    if not profile or ts<self.anchor or signal['score']<profile['threshold'] or signal['id'] in self.pending:
                        continue
                    signal={**signal,'height':signal['height']*profile.get('risk_multiplier',1.)}
                    signal.update(config_id=profile['config_id'],registry_hash=self.registry_hash,
                        backfilled=signal['available_at']*1000<self.activated_at,
                        actionable=signal['available_at']*1000>=self.activated_at and self.counters[key]['active'],
                        active_at_detection=self.counters[key]['active'],accuracy_source='expanding_oos',
                        display_name=BY_STRATEGY[signal['name']]['display_name'],
                        risk_multiplier=profile.get('risk_multiplier',1.),detector_profile=profile.get('detector_profile','original'))
                    self.pending[signal['id']]=dict(signal)
                    if signal['available_at']>=cutoff:self.found.append(signal)
            self.last_time=ts
            if position%1000==0:
                with self.lock:self.meta.update(evaluated_bars=position,checked_at=now_ms)
        self.found=[s for s in self.found if s['available_at']>=cutoff]
        as_of=(self.last_time+step) if self.last_time is not None else now_ms//1000
        self.min_samples=minimum_samples(self.tf,self.anchor,as_of,self.policy,f'{self.symbol}:{self.tf}')
        metrics=[]
        for key,counter in self.counters.items():
            self.apply_gate(counter,self.min_samples,as_of)
            n=counter['n']
            metrics.append(dict(name=key[0],method=key[1],config_id=self.models[key]['config_id'],**counter,
                win_rate=counter['wins']/n if n else None,opposite_win_rate=counter['opposite_wins']/n if n else None,
                mean_net_return=counter['net_sum']/n if n else None,minimum_samples=self.min_samples))
        by_key={(m['name'],m['method']):m for m in metrics}
        signals=[]
        for s in self.found:
            m=by_key[s['name'],s['method']]
            if not m['active']:continue
            signals.append({**s,'configured_win_rate':m['win_rate'],'validation_samples':m['n'],
                'minimum_samples':self.min_samples,'accuracy_anchor':self.anchor,
                'mean_net_return':m['mean_net_return'],'statistical_evidence_5pct':False,
                'reference_only':False,'research_only':True,'prediction':None,
                'forecast_status':'not_built_for_qualified_configuration'})
        if records:
            with closing(sqlite3.connect(self.database,timeout=30)) as conn:
                conn.execute('PRAGMA journal_mode=WAL')
                conn.execute('CREATE TABLE IF NOT EXISTS expanding_observations (registry_hash TEXT,symbol TEXT,tf TEXT,id TEXT,pattern TEXT,method TEXT,entry_at INTEGER,exit_at INTEGER,win INTEGER,status TEXT,net_return REAL,PRIMARY KEY(registry_hash,symbol,tf,id))')
                conn.executemany('INSERT OR REPLACE INTO expanding_observations VALUES (?,?,?,?,?,?,?,?,?,?,?)',records)
                conn.commit()
        with self.lock:
            self.signals=sorted(signals,key=lambda s:(s['available_at'],s['id']),reverse=True)
            self.meta.update(status='live' if any(m['active'] for m in metrics) else 'no_qualified_patterns',
                checked_at=now_ms,last_available_at=as_of,qualified_models=sum(m['active'] for m in metrics),
                oos_qualified_models=len(self.models),pattern_count=len(signals),metrics=metrics,
                completed_observations=sum(m['n'] for m in metrics),evaluated_bars=len(source),
                expected_bars=len(source),minimum_samples=self.min_samples,error=None)
        return self.signals
