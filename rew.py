"""Reads REW sweeps and works out cut-only EQ."""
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

def response(kind, f0, q, db, f=GRID):
    A = 10 ** (db / 40); w = 2 * np.pi * f0 / FS; c, al = np.cos(w), np.sin(w) / (2 * q); r = 2 * np.sqrt(A) * al
    if kind == "PARAMETRIC": b, a = (1 + al * A, -2 * c, 1 - al * A), (1 + al / A, -2 * c, 1 - al / A)
    else:
        k = 1 if kind == "LOSHELF" else -1
        b = (A * ((A + 1) - k * (A - 1) * c + r), k * 2 * A * ((A - 1) - k * (A + 1) * c), A * ((A + 1) - k * (A - 1) * c - r))
        a = ((A + 1) + k * (A - 1) * c + r, -k * 2 * ((A - 1) + k * (A + 1) * c), (A + 1) + k * (A - 1) * c - r)
    z = np.exp(-2j * np.pi * f / FS)
    return 20 * np.log10(np.abs((b[0] + b[1] * z + b[2] * z * z) / (a[0] + a[1] * z + a[2] * z * z)))

def suggest(db, lo=45, hi=250, bands=6, max_cut=9):
    """Cuts only, and only for peaks between lo and hi Hz. Counts an octave either side, so a cut near the edge can't dig a hole next door."""
    y = np.array(db); k = (GRID >= lo / 2) & (GRID <= hi * 2); g, y = GRID[k], y[k]; inside = (g >= lo) & (g <= hi)
    def cost(total): e = y + total; return np.sum(np.where((e > 0) & inside, e ** 2, 0) + .8 * np.where(total < 0, np.minimum(e, 0) ** 2 - np.minimum(y, 0) ** 2, 0), axis=-1)
    tries = [(f0, q, -cut) for f0 in np.geomspace(lo, hi, max(12, round(19 * np.log2(hi / lo)))) for q in (1, 1.5, 2.5, 4, 6, 9) for cut in np.arange(1.5, max_cut + .1, 1.5)]
    f0, q, cut = np.array(tries).T[:, :, None]; r = response("PARAMETRIC", f0, q, cut, g)      # every possible cut, worked out once
    out, total, start = [], np.zeros_like(g), cost(np.zeros_like(g))
    for _ in range(bands):
        c = cost(total + r); i = int(np.argmin(c))
        if cost(total) - c[i] < .03 * max(start, 1): break
        out.append(tries[i]); total = total + r[i]
    return [{"frequency": round(float(f), 1), "q": q, "boost": float(c)} for f, q, c in sorted(out)]
