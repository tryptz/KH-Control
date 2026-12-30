"""Reads REW sweeps and works out AutoEq."""
import datetime, pathlib
import numpy as np
from rewparse import load
TEMP = pathlib.Path.home() / "REW" / "temp"
GRID = np.geomspace(20, 20000, 400)
FS = 48000

def sweeps():
    fs = sorted(TEMP.glob("*.mdat"), key=lambda p: p.stat().st_mtime, reverse=True) if TEMP.is_dir() else []
    return [{"id": p.name, "time": datetime.datetime.fromtimestamp(p.stat().st_mtime).strftime("%b %d, %I:%M %p")} for p in fs[:40]]

def smooth(f, s, frac, g):
    p = np.concatenate([[0], np.cumsum(10 ** (s / 10))])
    lo = np.minimum(np.searchsorted(f, g * 2 ** (-.5 / frac)), len(f) - 1)
    hi = np.maximum(np.searchsorted(f, g * 2 ** (.5 / frac)), lo + 1)
    return 10 * np.log10((p[hi] - p[lo]) / (hi - lo))

def curve(name):
    if name not in {s["id"] for s in sweeps()}: raise ValueError("That sweep isn't there any more")
    for o in load(str(TEMP / name)):
        if isinstance(o, dict) and o.get("cls") == "roomeqwizard.MeasData":
            d = o["f"]; s = np.array(d["splValues"]["v"], float); f = d["startFreq"] + d["freqStep"] * np.arange(len(s))
            y = smooth(f, s, 12, GRID) - smooth(f, s, 3, np.geomspace(300, 3000, 60)).mean()
            cal = (d.get("meterCal") or {}).get("f", {}).get("sourceName") or ""
            return {"id": name, "name": d.get("shortDesc") or "", "output": d.get("outputName") or "", "cal": cal,
                    "f": GRID.round(2).tolist(), "db": y.round(2).tolist()}
    raise ValueError("REW hasn't finished saving that sweep, or the format isn't supported")

def response(kind, f0, q, db, f=GRID): return 20 * np.log10(np.abs(band(kind, f0, q, db, f)))
def band(kind, f0, q, db, f):
    """One EQ band with its phase, as the speaker plays it."""
    A = 10 ** (db / 40); w = 2 * np.pi * f0 / FS; c, al = np.cos(w), np.sin(w) / (2 * q); r = 2 * np.sqrt(A) * al
    if kind == "PARAMETRIC": b, a = (1 + al * A, -2 * c, 1 - al * A), (1 + al / A, -2 * c, 1 - al / A)
    else:
        k = 1 if kind == "LOSHELF" else -1
        b = (A * ((A + 1) - k * (A - 1) * c + r), k * 2 * A * ((A - 1) - k * (A + 1) * c), A * ((A + 1) - k * (A - 1) * c - r))
        a = ((A + 1) + k * (A - 1) * c + r, -k * 2 * ((A - 1) + k * (A + 1) * c), (A + 1) + k * (A - 1) * c - r)
    z = np.exp(-2j * np.pi * f / FS)
    return (b[0] + b[1] * z + b[2] * z * z) / (a[0] + a[1] * z + a[2] * z * z)

# ---- AutoEq: the algorithm from Tryptify (AutoEqEngine.kt), which grew out of SeapEngine's
MAX_DB, MIN_Q, MAX_Q = 12, .6, 5
def boost_cap(f): return np.where(f > 6000, 3, np.where(f > 3000, 6, MAX_DB))      # treble is boosted less
def priority(f): return np.where(f < 300, 1.5, np.where(f < 4000, 1, np.where(f < 8000, .5, .25)))

def autoeq(f, err, bands=10, lo=20, hi=16000):
    """err: dB above the target at each f. Returns [frequency, q, boost] rows."""
    err, use, w, out = np.array(err, float), (f >= lo) & (f <= hi), priority(f), []
    if not use.any(): return []
    # first pass: each band fixes the biggest error left by the ones before it
    while len(out) < bands:
        v = err.copy(); v[1:-1] = (err[:-2] + err[1:-1] + err[2:]) / 3
        i = int(np.argmax(np.where(use, np.abs(v * w), -1))); f0 = f[i]
        g = float(np.clip(-v[i], -MAX_DB, boost_cap(f0)))
        if abs(g) < .2: break
        low = np.abs(err) < abs(v[i] / 2); a, b = np.flatnonzero(low[:i + 1]), np.flatnonzero(low[i:])      # how wide the error is at half its height
        bw = max(.1, np.log2((f[i + b[0]] if len(b) else f0) / max(1, f[a[-1]] if len(a) else f0)))
        q = min(MAX_Q, max(MIN_Q, 2 ** (bw / 2) / (2 ** bw - 1)))
        if f0 > 5000: q = min(q, 3)
        if g > 0: q = min(q, 2)
        out.append([f0, q, g]); err = err + response("PARAMETRIC", f0, q, g, f)
    # second pass: fit each band again to what all the others leave, up to 4 times round
    w, before = np.where(use, w, 0), np.inf
    for _ in range(4):
        for k, (f0, q, g) in enumerate(out):
            rest = err - response("PARAMETRIC", f0, q, g, f)
            fc = np.repeat(np.clip(f0 * np.array([.71, .84, 1, 1.19, 1.41]), lo, hi), 5)[:, None]
            qc = np.tile(np.clip(q * np.array([.5, .7, 1, 1.4, 2]), MIN_Q, MAX_Q), 5)[:, None]; qc = np.where(fc > 5000, np.minimum(qc, 3), qc)
            one = response("PARAMETRIC", fc, qc, 1., f); gc = -np.sum(w * rest * one, 1, keepdims=True) / (1e-9 + np.sum(w * one * one, 1, keepdims=True))
            gc = np.clip(gc, -MAX_DB, boost_cap(fc)); qc = np.where(gc > 0, np.minimum(qc, 2), qc)
            r = rest + response("PARAMETRIC", fc, qc, gc, f); j = int(np.argmin(np.sum(w * r * r, 1)))
            out[k] = [float(fc[j, 0]), float(qc[j, 0]), float(gc[j, 0])]; err = r[j]
        left = np.sum(w * err * err)
        if before - left < before * .005: break
        before = left
    return sorted(b for b in out if abs(b[2]) >= .2)

def suggest(db, lo=45, hi=250, bands=10):
    """AutoEq for a curve on GRID that shows how far the sound is from the house curve."""
    y = np.array(db, float); y -= y[(GRID >= 250) & (GRID <= 2500)].mean()
    return [{"frequency": round(f, 1), "q": round(q, 2), "boost": round(g, 1)} for f, q, g in autoeq(GRID, y, bands, lo, hi)]
