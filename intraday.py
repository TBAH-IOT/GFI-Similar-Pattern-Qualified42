"""Choose a display pattern independently for each coin and intraday timeframe."""
from functools import lru_cache
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent / "engine"))
from research_model import Scanner, TF_SECONDS
from curve_search import GRID, TEMPLATES, CURVES, WINDOWS
from occurrence_identity import collapse_occurrences, structure_key

FRAMES = ("15m", "1h", "4h")
HORIZON = 48
# Existing detectors use up to 120 candles. Keep additional EMA warm-up.
CONTEXT = 224
FIELDS = ("time", "open", "high", "low", "close", "volume")


def closed_window(bars, tf, now_ms):
    """Only a continuous tail ending at the last exchange close is eligible."""
    step = TF_SECONDS[tf]
    end = now_ms // (1000 * step) * step
    tail = []
    for bar in reversed(bars):
        if not bar.get("closed"):
            continue
        if bar["time"] != end - (len(tail) + 1) * step:
            break
        row = tuple(bar[k] for k in FIELDS)
        _, op, high, low, close, volume = row
        if not np.isfinite(row).all() or not (0 < low <= min(op, close) <= max(op, close) <= high) or volume < 0:
            break
        tail.append(row)
        if len(tail) == CONTEXT + (end // step) % 4:
            break
    # Keep the scanner's four-bar curve stride fixed to UTC as candles roll.
    return tuple(reversed(tail))


def rank(signal):
    return (signal["similarity"], signal["available_at"], signal["id"])


@lru_cache(maxsize=192)
def scan_references(symbol, tf, window):
    """Replay the original detectors. Freeze first confirmation before testing age or exits."""
    bars = [dict(zip(FIELDS, row)) for row in window]
    scanner = Scanner(symbol, tf)
    detections = [s for bar in bars for s in scanner.step(bar) if s["similarity"] >= 85]
    matches = []
    for signal in collapse_occurrences(detections):
        after = bars[signal["index"] + 1:]
        if not after:
            continue
        entry, height = after[0]["open"], signal["height"]
        if entry <= height:
            continue
        status = "EXPIRED" if len(after) >= HORIZON else "OPEN"
        ended_at = after[HORIZON-1]['time'] if len(after) >= HORIZON else None
        for bar in after[:HORIZON]:
            upper, lower = bar["high"] >= entry+height, bar["low"] <= entry-height
            if upper or lower:
                status = "AMBIGUOUS" if upper and lower else "TP" if upper == (signal["sign"] == 1) else "SL"
                ended_at = bar['time']
                break
        # Price levels are used for expiration only. Never advertise a trade
        # or attach accuracy/forecast data from another configuration.
        matches.append({**signal, "status": status,
                        "coverage_kind": "scanner_reference" if status == "OPEN" else "historical_reference",
                        "accuracy_source": "unvalidated_shape", "reference_only": True,
                        "research_only": True, "actionable": False, "prediction": None,
                        "entry": None, "tp": None, "sl": None, "close": None, "pnl": None,
                        "bars_since_detection": len(after), "closed_at": ended_at})
    return sorted(matches, key=rank, reverse=True)


@lru_cache(maxsize=192)
def scan_open(symbol, tf, window):
    return [s for s in scan_references(symbol, tf, window) if s["status"] == "OPEN"]


def scan_history(symbol, tf, window):
    return [s for s in scan_references(symbol, tf, window) if s["status"] != "OPEN"]


def nearest_shape(symbol, tf, window):
    """An unconfirmed comparison, explicitly excluded from active counts."""
    best = None
    for size in WINDOWS:
        if len(window) < size:
            continue
        rows = window[-size:]
        prices = np.array([r[4] for r in rows])
        spread = np.ptp(prices)
        if spread <= 0:
            continue
        curve = np.interp(GRID, np.linspace(0, 1, size), (prices - prices.min()) / spread)
        scores = 1 - np.sqrt(np.mean((TEMPLATES - curve) ** 2, axis=1))
        index = int(scores.argmax())
        item, score = CURVES[index], float(scores[index]) * 100
        if best and score <= best["similarity"]:
            continue
        last = rows[-1][0]
        best = dict(id=f"shape-{symbol}-{tf}-{last}-{size}-{item['name']}", symbol=symbol,
                    ticker=symbol[:-4], tf=tf, name=item["name"], display_name=item["display_name"],
                    method="Nearest close curve", detected_at=last, available_at=last+TF_SECONDS[tf],
                    similarity=score, points=[dict(time=r[0], value=r[4]) for r in rows],
                    status="REFERENCE", coverage_kind="nearest_shape", reference_only=True,
                    accuracy_source="unvalidated_shape", research_only=True, actionable=False,
                    prediction=None, direction=None, entry=None, tp=None, sl=None, close=None, pnl=None)
    return best


def choose(symbol, frames):
    """frames[tf] = (bars, native signals, as-of milliseconds). Never mix symbols or 1d."""
    native, windows, seen = [], {}, set()
    for tf in FRAMES:
        if tf not in frames:
            continue
        bars, signals, now_ms = frames[tf]
        window = windows[tf] = closed_window(bars, tf, now_ms)
        if not window:
            continue
        for s in signals:
            if s.get("symbol") != symbol or s.get("tf") != tf or not s.get("points"):
                continue
            seen.add(structure_key(s))
            if (s.get("status") == "OPEN" and not s.get("bootstrap_snapshot") and not s.get("backfilled")
                    and not s.get("is_demo") and window[0][0] <= s["available_at"] <= window[-1][0]+TF_SECONDS[tf]
                    and window[-1][0] - s["available_at"] < (HORIZON - 1) * TF_SECONDS[tf]
                    and (s.get("actionable") or s.get("reference_only"))):
                native.append(s)
    if native:
        return max(native, key=lambda s: (not s.get("reference_only", False), *rank(s)))
    candidates = [s for tf, window in windows.items() if len(window) >= min(WINDOWS)
                  for s in scan_open(symbol, tf, window) if structure_key(s) not in seen]
    if candidates:
        return max(candidates, key=rank)
    historical = [s for tf, window in windows.items() if len(window) >= min(WINDOWS)
                  for s in scan_history(symbol, tf, window) if structure_key(s) not in seen]
    if historical:
        return max(historical, key=lambda s: (s["available_at"], *rank(s)))
    shapes = [nearest_shape(symbol, tf, w) for tf, w in windows.items()]
    return max(filter(None, shapes), key=rank, default=None)


def choose_each(symbol, frames):
    """Each frame has its own candidate pool, ranking, age and fallback."""
    return {tf: choose(symbol, {tf: frames[tf]}) if tf in frames else None for tf in FRAMES}


def summary(symbol, choice, tf=None):
    if choice is None:
        return dict(symbol=symbol, timeframe=tf, id=None, kind="unavailable", detected=False, active=False, reference_only=False)
    return dict(symbol=symbol, timeframe=choice["tf"], id=choice["id"], name=choice["name"],
                kind=choice.get("coverage_kind", "native"), active=choice["status"] == "OPEN",
                detected=choice.get("coverage_kind") != "nearest_shape",
                reference_only=bool(choice.get("reference_only")), similarity=round(choice["similarity"], 3),
                available_at=choice["available_at"])


def coverage_report(symbol, choices):
    frames = {tf: summary(symbol, choices.get(tf), tf) for tf in FRAMES}
    return dict(symbol=symbol, expected_pairs=len(FRAMES), covered_pairs=sum(r['id'] is not None for r in frames.values()),
                detected_pairs=sum(r['detected'] for r in frames.values()),
                active_pairs=sum(r['active'] for r in frames.values()), frames=frames)


def present(data, choices):
    """Decorate a response only. Pipeline signals, counters and snapshots stay untouched."""
    if data["timeframe"] not in FRAMES:
        return data
    report = coverage_report(data['symbol'], choices)
    choice = choices.get(data["timeframe"])
    result = {**data, "coverage": report["frames"][data["timeframe"]], "coverage_by_timeframe": report["frames"]}
    if (choice and choice.get("coverage_kind") and choice["tf"] == data["timeframe"]
            and not any(s["id"] == choice["id"] for s in data["signals"])):
        result["signals"] = [choice, *data["signals"]]
    return result
