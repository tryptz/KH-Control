"""Sweep measurements: plays and records through the audio interface, then works out what REW shows."""
import json, os, re, threading, time
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import rew
from rewparse import load

MAX_LEVEL = -10            # dBFS, loudest test signal allowed
F1, F2 = 20.0, 22000.0
GAP, NOISE = 1.6, 1.0      # seconds of silence after each sweep / before the first
ID = re.compile(r"m-\d{8}-\d{6}-(L|R|LR|AVG)")

# ------------------------------------------------------------------ audio
class Audio:
    """All driver calls run on one thread, because ASIO drivers insist on it."""
    def __init__(self): self.ex, self.sd, self.live = ThreadPoolExecutor(1), None, None
    def _lib(self):
        if not self.sd:
            os.environ["SD_ENABLE_ASIO"] = "1"
            import sounddevice; self.sd = sounddevice
        return self.sd
    def _devices(self):
        sd = self._lib()
        if not self.live: sd._terminate(); sd._initialize()          # notice newly plugged-in interfaces
        api = [a["name"] for a in sd.query_hostapis()]; out = []
        for i, d in enumerate(sd.query_devices()):
            kind = "ASIO" if "ASIO" in api[d["hostapi"]] else "WASAPI" if "WASAPI" in api[d["hostapi"]] else None
            if kind: out.append({"id": i, "key": f"{kind}: {d['name']}", "api": kind, "in": d["max_input_channels"], "out": d["max_output_channels"], "rate": d["default_samplerate"]})
        return out
    def devices(self): return self.ex.submit(self._devices).result(20)
    def _open(self, cfg, fs, cb):
        sd = self._lib(); extra = sd.WasapiSettings(auto_convert=True) if cfg["api"] == "WASAPI" else None
        nout = max(cfg["outs"])
        return sd.Stream(samplerate=fs, device=(cfg["in_id"], cfg["out_id"]), channels=(cfg["in_ch"], nout), dtype="float32", callback=cb, extra_settings=(extra, extra) if extra else None)
    def run(self, cfg, fs, play, stop, progress):
        """Plays (frames x channels) and records one channel in step. Stops at once if the mic input overloads."""
        def go():
            rec, st, done = np.zeros(len(play), np.float32), {"i": 0, "bad": False, "clip": 0}, threading.Event()
            def cb(ind, outd, n, _t, status):
                i = st["i"]; k = min(n, len(play) - i); outd.fill(0)
                if status: st["bad"] = True
                if k > 0 and not stop.is_set():
                    outd[:k, :play.shape[1]] = play[i:i + k]; x = ind[:k, cfg["in_ch"] - 1]; rec[i:i + k] = x
                    st["clip"] += int(np.count_nonzero(np.abs(x) > .995)); st["i"] = i + k
                    if st["clip"] < 20 and i + k < len(play): return
                done.set()
            with self._open(cfg, fs, cb):
                last, moved = 0, time.time()
                while not done.wait(.1):
                    progress(st["i"])
                    if st["i"] != last: last, moved = st["i"], time.time()
                    elif time.time() - moved > 5: raise ValueError("The audio interface stopped responding")
                time.sleep(.1)
            if stop.is_set(): raise ValueError("Measurement stopped")
            if st["clip"] >= 20: raise ValueError("The mic input overloaded, so the sweep was stopped. Turn the mic gain down and try again.")
            if st["bad"]: raise ValueError("Audio dropped out during the sweep. Close other audio programs and try again.")
            return rec
        try: return self.ex.submit(go).result()
        except ValueError: raise
        except Exception as e: raise ValueError(f"Couldn't use the audio interface. Close REW and other audio programs, then try again. ({e})") from e
    def live_start(self, cfg, fs, noise):
        self.live_stop()
        def go():
            st = {"buf": np.zeros(1 << 16, np.float32), "n": 0, "j": 0}
            def cb(ind, outd, n, _t, status):
                outd.fill(0); x = ind[:, cfg["in_ch"] - 1]; b = st["buf"]; b[:-n] = b[n:]; b[-n:] = x; st["n"] += n
                if noise is not None:
                    outd[:, cfg["noise_ch"] - 1] = np.take(noise, np.arange(st["j"], st["j"] + n), mode="wrap"); st["j"] = (st["j"] + n) % len(noise)
            s = self._open(cfg, fs, cb); s.start(); return s, st
        try: s, st = self.ex.submit(go).result(20)
        except Exception as e: raise ValueError(f"Couldn't use the audio interface. Close REW and other audio programs, then try again. ({e})") from e
        self.live = {"s": s, "st": st, "fs": fs, "t": time.time()}
    def live_stop(self):
        l, self.live = self.live, None
        if l: self.ex.submit(lambda: (l["s"].stop(), l["s"].close())).result(20)
    def live_data(self):
        l = self.live
        if not l: return None
        l["t"] = time.time(); return l["st"]["buf"].copy(), l["fs"], l["st"]["n"]

class FakeAudio(Audio):
    """Pretend room with known answers. Right is 0.5 ms later and 2 dB louder than left."""
    DELAY, GAIN, LAT = (0.004, 0.0045), (1.0, 10 ** (2 / 20)), 0.031
    def __init__(self, speed=8): super().__init__(); self.speed = speed; self.rng = np.random.default_rng(1)
    def devices(self): return [{"id": 0, "key": "ASIO: Pretend interface", "api": "ASIO", "in": 2, "out": 2, "rate": 48000.0}]
    def room(self, fs, ch):
        n = int(1.2 * fs); h = np.zeros(n); f = np.fft.rfftfreq(n, 1 / fs)
        def at(t, g): return g * np.fft.irfft(np.exp(-2j * np.pi * f * t), n)
        d = self.DELAY[ch] + self.LAT; h = at(d, 1) + at(d + .0030, .25)                     # direct sound and a -12 dB reflection
        t = np.arange(n) / fs - d; on = t > 0
        h += np.where(on, .012 * np.exp(-6.9078 * t / .5) * np.sin(2 * np.pi * 63 * t), 0)    # 63 Hz mode, 0.5 s decay
        tail = np.random.default_rng(5 + ch).normal(size=n) * np.where(t > .005, np.exp(-6.9078 * t / .4), 0) * .004
        return (h + tail) * self.GAIN[ch] * .3
    def _mic(self, play, fs):
        y = np.zeros(len(play)); n = 1 << int(np.ceil(np.log2(len(play) + 2 * fs)))
        for ch in range(min(2, play.shape[1])):
            x = play[:, ch].astype(float); a = np.abs(x).max()
            if a: x = x + .01 * x * x / a * 2 * 1.0                                          # 1 % second harmonic
            y += np.fft.irfft(np.fft.rfft(x, n) * np.fft.rfft(self.room(fs, ch), n), n)[:len(play)]
        return (y + self.rng.normal(size=len(y)) * 1e-5).astype(np.float32)
    def run(self, cfg, fs, play, stop, progress):
        for i in range(0, len(play), fs // 2):
            progress(i)
            if stop.wait(.5 / self.speed): raise ValueError("Measurement stopped")
        return self._mic(play, fs)
    def live_start(self, cfg, fs, noise):
        x = np.zeros((1 << 16, 2), np.float32)
        if noise is not None: x[:, min(cfg["noise_ch"], 2) - 1] = np.resize(noise, 1 << 16)
        self.live = {"s": None, "fs": fs, "t": time.time(), "st": {"buf": self._mic(x, fs), "n": 0}}
    def live_stop(self): self.live = None

class DemoRoom(FakeAudio):
    """Practice mode's room: bass like a small untreated room, played through the pretend speakers with the EQ, level and delay they have now."""
    # room modes for left and right: Hz, width, dB
    MODES = (((43, 5, 8), (68, 4.5, -9), (98, 6, 5), (126, 5, 7), (163, 4, -7), (215, 4, 4.5), (330, 3, -3.5)), ((44, 5, 7), (71, 4, -7.5), (101, 6, 6), (131, 5, 5), (172, 4, -8), (222, 4, 5), (350, 3, -3)))
    ECHOES = ((.0011, .16), (.0034, .13), (.0057, -.11), (.0092, .09), (.0131, -.07), (.0187, .06))        # desk, side wall, ceiling...: seconds later, how loud
    def __init__(self, app, speed=8): super().__init__(speed); self.app = app
    def room(self, fs, ch):
        n = int(1.2 * fs); f = np.fft.rfftfreq(n, 1 / fs); d = self.DELAY[ch] + self.LAT; s = 1j * np.maximum(f, .1) / 52
        H = np.exp(-2j * np.pi * f * d) * (s * s / (s * s + 1.2 * s + 1)) * rew.band("HISHELF", 7000, .6, -2., f)      # the speaker's own low end, and air
        for f0, q, g in self.MODES[ch]: H = H * rew.band("PARAMETRIC", f0, q, float(g), f)
        H = H * (1 + sum(g * np.exp(-2j * np.pi * f * t * (1 + .07 * ch)) / (1 + 1j * f / 5000) for t, g in self.ECHOES))
        t = np.arange(n) / fs - d; tail = np.random.default_rng(5 + ch).normal(size=n) * np.where(t > .004, np.exp(-6.9078 * t / .35), 0) * .0025
        return (np.fft.irfft(H, n) + tail) * (1, 10 ** (.8 / 20))[ch] * .3
    def _mic(self, play, fs):
        play = np.array(play, float)
        for ch, side in enumerate(("left", "right")[:play.shape[1]]):
            s = self.app.side(side)
            if not s or not play[:, ch].any(): continue
            st = s.settings(); eq = st["eq"]; n = 1 << int(np.ceil(np.log2(len(play) + fs))); f = np.fft.rfftfreq(n, 1 / fs)
            H = np.exp(-2j * np.pi * f * st["audio/out/delay"] / 48000) * 10 ** ((st["audio/out/level"] - 100) / 20) * (not st["audio/out/mute"])
            for kind, f0, q, g, gain, on in zip(*(eq[k] for k in ("type", "frequency", "q", "boost", "gain", "enabled"))):
                if on and kind in ("PARAMETRIC", "LOSHELF", "HISHELF"): H = H * rew.band(kind, f0, q, float(g), f) * 10 ** (gain / 20)
            play[:, ch] = np.fft.irfft(np.fft.rfft(play[:, ch], n) * H, n)[:len(play)]
        return super()._mic(play, fs)

# ------------------------------------------------------------------ signal processing
def sweep(fs, T, level):
    n = int(T * fs); f2 = min(F2, .46 * fs); L = T / np.log(f2 / F1); t = np.arange(n) / fs
    x = np.sin(2 * np.pi * F1 * L * (np.exp(t / L) - 1)); a, b = int(.06 * fs), int(.005 * fs)
    x[:a] *= .5 - .5 * np.cos(np.pi * np.arange(a) / a); x[-b:] *= .5 + .5 * np.cos(np.pi * np.arange(b) / b)
    return x * 10 ** (level / 20), L

def pink(fs, level, seconds=10):
    n = int(fs * seconds); f = np.fft.rfftfreq(n, 1 / fs); rng = np.random.default_rng(3)
    s = np.where((f > 40) & (f < 20000), 1 / np.sqrt(np.maximum(f, 1)), 0) * np.exp(2j * np.pi * rng.random(len(f)))
    x = np.fft.irfft(s, n); return (x / np.sqrt(np.mean(x ** 2)) * 10 ** (level / 20)).clip(-.7, .7).astype(np.float32)

def deconvolve(y, x, fs):
    n = 1 << int(np.ceil(np.log2(len(y) + len(x)))); X = np.fft.rfft(x, n); f = np.fft.rfftfreq(n, 1 / fs); p = np.abs(X) ** 2
    m = p[(f > 30) & (f < 15000)].max(); f2 = min(F2, .46 * fs)
    out = np.clip(np.maximum(np.log2(F1 * .8 / np.maximum(f, 1e-3)), np.log2(np.maximum(f, 1e-3) / f2)) / .15, 0, 1)
    return np.fft.irfft(np.fft.rfft(y, n) * np.conj(X) / (p + m * 10 ** (-9 + 9 * out)), n)

def envelope(x, fs, lo=1000):
    n = len(x); f = np.abs(np.fft.fftfreq(n, 1 / fs)); h = np.zeros(n); h[0] = 1; h[1:n // 2] = 2; h[n // 2] = 1
    return np.abs(np.fft.ifft(np.fft.fft(x) * h / np.sqrt(1 + (lo / np.maximum(f, 1e-9)) ** 8)))

def arrival(ir, fs):
    """Sample position (with fraction) of the direct sound: the first strong peak, not a louder late reflection."""
    e = envelope(ir, fs); m = int(np.argmax(e)); a = max(m - int(.005 * fs), 1)
    for k in range(a, m + 1):
        if e[k] >= .5 * e[m] and e[k] >= e[k - 1] and e[k] >= e[(k + 1) % len(e)]: break
    y0, y1, y2 = e[k - 1], e[k], e[(k + 1) % len(e)]; d = y0 - 2 * y1 + y2
    return k + (.5 * (y0 - y2) / d if d else 0)

def tukey(ir, i0, fs, pre, post, n):
    x = np.zeros(n); a, b = max(i0 - int(pre * fs), 0), min(i0 + int(post * fs), len(ir)); w = np.ones(b - a)
    r = max(int((i0 - a) * .25), 1); w[:r] = .5 - .5 * np.cos(np.pi * np.arange(r) / r)
    r = max(int((b - i0) * .25), 1); w[-r:] = .5 + .5 * np.cos(np.pi * np.arange(r) / r)
    x[:b - a] = ir[a:b] * w; return x, i0 - a

def band_mean(f, p, frac, g):
    c = np.concatenate([[0], np.cumsum(p)]); lo = np.minimum(np.searchsorted(f, g * 2 ** (-.5 / frac)), len(f) - 1)
    hi = np.maximum(np.searchsorted(f, g * 2 ** (.5 / frac)), lo + 1); return (c[hi] - c[lo]) / (hi - lo)
dB = lambda p: 10 * np.log10(np.maximum(p, 1e-30))
r = lambda a, n=2: np.round(np.asarray(a, float), n).tolist()
MID = np.geomspace(300, 3000, 60)

# ------------------------------------------------------------------ stored measurements
class Store:
    def __init__(self, folder): self.dir = folder; self.cache = {}
    def save(self, id, meta, **arrays):
        self.dir.mkdir(parents=True, exist_ok=True); np.savez_compressed(self.dir / (id + ".npz"), meta=json.dumps(meta), **arrays)
    def path(self, id):
        p = self.dir / (str(id) + ".npz")
        if not ID.fullmatch(str(id)) or not p.exists(): raise ValueError("That measurement isn't there any more")
        return p
    def meta(self, id):
        with np.load(self.path(id)) as z: return json.loads(str(z["meta"]))
    def list(self):
        out = []
        for p in sorted(self.dir.glob("m-*.npz"), reverse=True) if self.dir.is_dir() else []:
            try: m = self.meta(p.stem); out.append({"id": p.stem, "name": m["name"], "time": m["time"], "app": True, "avg": m.get("avg", False)})
            except Exception: continue
        return out + [{**s, "name": "REW " + s["time"], "app": False, "avg": False} for s in rew.sweeps()]
    def rename(self, id, name):
        with np.load(self.path(id)) as z: a = {k: z[k] for k in z.files if k != "meta"}; m = json.loads(str(z["meta"]))
        m["name"] = name; self.save(id, m, **a); self.cache.pop(id, None)
    def get(self, id):
        if id in self.cache: return self.cache[id]
        if str(id).endswith(".mdat"): m = self._rew(id)
        else:
            with np.load(self.path(id)) as z: m = {**json.loads(str(z["meta"])), **{k: z[k].astype(float) for k in z.files if k != "meta"}}
        if len(self.cache) > 12: self.cache.pop(next(iter(self.cache)))
        self.cache[id] = m; return m
    def _rew(self, id):
        if id not in {s["id"] for s in rew.sweeps()}: raise ValueError("That sweep isn't there any more")
        for o in load(str(rew.TEMP / id)):
            if isinstance(o, dict) and o.get("cls") == "roomeqwizard.MeasData":
                d = o["f"]; q = (d.get("irData") or {}).get("f"); s = q and q["ir"]["f"]
                if not s: break
                v = lambda x: x["f"].get("value") if isinstance(x, dict) else x
                c = (d.get("meterCal") or {}).get("f", {}); w = (d.get("sweep") or {}).get("f", {})
                cal = np.array([c["freqArray"]["v"], c["gainArray"]["v"]], float) if c.get("freqArray") else np.zeros((2, 0))
                return {"name": "REW " + str(d.get("shortDesc") or ""), "fs": int(d["sampleRate"]), "ir": np.array(s["data"]["v"]), "i0": float(s["absMaxIndex"]), "L": float(w.get("L") or 0),
                        "cal": cal, "calName": c.get("sourceName") or "", "snr": v(q.get("signalToNoisedB")), "peak": None, "gain": 0.0, "time": ""}
        raise ValueError("REW hasn't finished saving that sweep, or it has no impulse response")

# ------------------------------------------------------------------ analysis
def grid(n=480): return np.geomspace(20, 20000, n)
def caldb(m, f): return np.interp(f, m["cal"][0], m["cal"][1]) if m["cal"].shape[1] else np.zeros_like(f)
def spectrum(m, pre=.125, post=.5):
    n = 1 << 17 if m["fs"] < 60000 else 1 << 18; x, k = tukey(m["ir"], int(round(m["i0"])), m["fs"], pre, post, n)
    return np.fft.rfftfreq(n, 1 / m["fs"]), np.fft.rfft(x), x, k

def response(m, frac=12):
    g = grid()
    if m.get("avg"):
        p = 10 ** (m["db"] / 10); y = dB(band_mean(m["f"], p, frac, g)) if frac < 12 else np.interp(np.log(g), np.log(m["f"]), m["db"]); mid = 0.0
        return {"f": r(g), "db": r(y), "level": float(m["level"])}
    f, H, x, k = spectrum(m); P = np.abs(H) ** 2 * 10 ** (-np.interp(f, *m["cal"]) / 10 if m["cal"].shape[1] else 0)
    y = dB(band_mean(f, P, frac, g)); mid = float(dB(band_mean(f, P, 3, MID)).mean()); fs = m["fs"]
    # what is left 0.8 s later is noise, seen through the same window
    late = int(round(m["i0"])) + int(.8 * fs); nz = None
    if late + int(.5 * fs) < len(m["ir"]):
        z, _ = tukey(m["ir"], late, fs, .125, .5, len(x)); nz = r(dB(band_mean(f, np.abs(np.fft.rfft(z)) ** 2, frac, g)) - caldb(m, g) - mid)
    pos = m["i0"] - (int(round(m["i0"])) - k); w = 2 * np.pi * f / fs
    Hp = H * np.exp(1j * w * pos); ph = np.interp(g, f, np.unwrap(np.angle(Hp)))
    t = (np.arange(len(x)) - pos) / fs; gd = np.real(np.fft.rfft(x * t) * np.conj(H)); a2 = np.abs(H) ** 2
    fr = max(min(frac, 12), 3); G = band_mean(f, gd, fr, g) / np.maximum(band_mean(f, a2, fr, g), 1e-30)
    # minimum phase from the magnitude, to show which parts EQ can really fix
    n = len(x); lm = np.log(np.maximum(np.abs(H), np.abs(H).max() * 1e-5)); c = np.fft.irfft(lm, n); c[1:n // 2] *= 2; c[n // 2 + 1:] = 0
    mp = np.fft.irfft(np.exp(np.fft.rfft(c)), n); Hm = np.fft.rfft(mp); gm = np.real(np.fft.rfft(mp * np.arange(n) / fs) * np.conj(Hm))
    Gm = band_mean(f, gm, fr, g) / np.maximum(band_mean(f, np.abs(Hm) ** 2, fr, g), 1e-30)
    return {"f": r(g), "db": r(y - mid), "level": mid, "noise": nz, "phase": r((np.degrees(ph) + 180) % 360 - 180, 1), "gd": r(G * 1e3), "egd": r((G - Gm) * 1e3)}

def timing(m):
    fs, i0 = m["fs"], int(round(m["i0"])); ir = m["ir"]; s = ir[i0 - int(.002 * fs):i0 + int(.02 * fs)]; pk = np.abs(s).max()
    e = envelope(ir, fs); e = dB((e[i0 - int(.002 * fs):i0 + int(.06 * fs)] / e[i0]) ** 2); t = lambda a: r((np.arange(len(a)) / fs - .002) * 1e3, 3)
    refl, a = [], int(.002 * fs)
    for j in range(a + int(.0003 * fs), min(a + int(.03 * fs), len(e) - 12)):
        if e[j] > -25 and e[j] == e[j - 10:j + 11].max(): ms = (j - a) / fs * 1e3; refl.append({"ms": round(ms, 2), "db": round(float(e[j]), 1), "cm": round(ms * 34.3)})
    st = np.cumsum(s); return {"t": t(s), "ir": r(s / pk * 100, 1), "step": r(st / np.abs(st).max() * 100, 1), "et": r((np.arange(0, len(e), 2) / fs - .002) * 1e3, 3), "etc": r(np.maximum(e[::2], -60), 1), "reflections": sorted(refl, key=lambda q: -q["db"])[:6]}

def decay(m):
    ir, fs = m["ir"], m["fs"]; i0 = int(round(m["i0"])); X = np.fft.rfft(ir); f = np.fft.rfftfreq(len(ir), 1 / fs); rows = []
    for fc in (63, 125, 250, 500, 1000, 2000, 4000, 8000):
        lo, hi = fc / 2 ** .5, fc * 2 ** .5; y = np.fft.irfft(X / np.sqrt((1 + (lo / np.maximum(f, 1e-9)) ** 12) * (1 + (f / hi) ** 12)), len(ir))[i0:]
        p = y ** 2; end = min(len(p), int(1.4 * fs)); N = p[int(end * .75):end].mean(); w = int(max(.01, 2 / fc) * fs); env = np.convolve(p, np.ones(w) / w, "same")
        st = int(np.argmax(env[:int(.15 * fs)])); below = np.nonzero(env[st:end] < N * 2)[0]; e = st + (int(below[0]) if len(below) else end - st)
        s = np.maximum(np.cumsum((p[:e] - N)[::-1])[::-1], 0); s = dB(s / max(s[0], 1e-30)); t = np.arange(e) / fs; room = float(dB(env[st] / N))
        def fit(a, b):
            k = (s <= a) & (s >= b)
            if k.sum() < 20 or room < -b + 8: return None
            q = np.polyfit(t[k], s[k], 1)[0]; return round(-60 / q, 2) if q < 0 else None
        q = np.maximum(p[:e] - N, 0); tot = q.sum() or 1e-30; early = lambda ms: q[:int(ms / 1000 * fs)].sum() / tot
        c = lambda ms: round(float(dB(early(ms) / max(1 - early(ms), 1e-9))), 1)
        rows.append({"f": fc, "edt": fit(0, -10), "t20": fit(-5, -25), "t30": fit(-5, -35), "c50": c(50), "c80": c(80), "d50": round(float(early(50) * 100)), "ts": round(float((q * t).sum() / tot * 1e3))})
    return {"rows": rows}

def waterfall(m):
    fs, i0 = m["fs"], int(round(m["i0"])); g = np.geomspace(20, 20000, 160); z = []; times = np.arange(0, 501, 10); n = 1 << 16 if fs < 60000 else 1 << 17
    rise, fall = int(.01 * fs), int(.3 * fs); w = np.concatenate([.5 - .5 * np.cos(np.pi * np.arange(rise) / rise), .5 + .5 * np.cos(np.pi * np.arange(fall) / fall)]); f = np.fft.rfftfreq(n, 1 / fs)
    for ms in times:
        a = i0 + int(ms / 1000 * fs) - rise; s = m["ir"][a:a + len(w)]; z.append(dB(band_mean(f, np.abs(np.fft.rfft(s * w[:len(s)], n)) ** 2, 12, g)) - caldb(m, g))
    z = np.array(z); return {"f": r(g, 1), "t": times.tolist(), "z": np.maximum(z - z[0].max(), -60).round(1).tolist()}

def distortion(m):
    if not m["L"]: raise ValueError("Distortion needs a log sweep")
    fs, i0, L = m["fs"], int(round(m["i0"])), m["L"]; n = 1 << 17 if fs < 60000 else 1 << 18; f = np.fft.rfftfreq(n, 1 / fs); g = np.geomspace(40, 10000, 200); P = {}
    for h in range(1, 6):
        c = i0 - int(round(L * np.log(h) * fs))
        if c < int(.02 * fs): break
        gap = L * np.log(h / (h - 1)) if h > 1 else .5; P[h] = np.abs(np.fft.rfft(tukey(m["ir"], c, fs, .02, min(.25, gap * .8), n)[0])) ** 2
    lev = lambda h, f0: dB(band_mean(f, P[h], 6, f0)) - caldb(m, f0); base = lev(1, g); out = {}; tot = np.zeros(len(g)); top = min(20000, .45 * fs)
    for h in list(P)[1:]:
        y = lev(h, g * h) - base; ok = g * h < top; tot += np.where(ok, 10 ** (y / 10), 0); out[f"h{h}"] = [round(float(v), 1) if o else None for v, o in zip(y, ok)]
    z = np.abs(np.fft.rfft(tukey(m["ir"], i0 + int(.9 * fs), fs, .02, .25, n)[0])) ** 2
    return {"f": r(g, 1), "thd": r(dB(tot), 1), **out, "floor": r(dB(band_mean(f, z, 6, np.minimum(2 * g, top))) - caldb(m, 2 * g) - base, 1)}

def summary(m):
    q = response(m, 12); f, y = np.array(q["f"]), np.array(q["db"]); s = np.array(response(m, 3)["db"]); sm = np.array(response(m, 1)["db"]); pk = []
    for k in range(6, len(f) - 6):
        if 50 < f[k] < 1000:
            d = y[k] - sm[k]
            if d > 4 and y[k] == y[k - 6:k + 7].max(): pk.append({"kind": "peak", "f": round(float(f[k])), "db": round(float(y[k]), 1)})
            if d < -6 and y[k] == y[k - 6:k + 7].min(): pk.append({"kind": "dip", "f": round(float(f[k])), "db": round(float(y[k]), 1)})
    low = np.nonzero(s[f < 300] < -6)[0]; b = lambda a, c: round(float(y[(f >= a) & (f < c)].mean()), 1)
    out = {"name": m["name"], "level": round(q["level"], 1), "low6": round(float(f[f < 300][low[-1]])) if len(low) else None, "bass": b(50, 100), "upperbass": b(100, 300), "treble": b(3000, 10000), "air": b(10000, 18000),
           "spread": round(float(s[(f > 100) & (f < 16000)].std()), 1), "peaks": sorted(pk, key=lambda p: -abs(p["db"]))[:8], "snr": m.get("snr") and round(m["snr"], 1), "peak": m.get("peak"), "cal": m.get("calName", ""), "avg": bool(m.get("avg"))}
    if not m.get("avg"):
        v = [w["t20"] for w in decay(m)["rows"] if w["f"] in (500, 1000, 2000) and w["t20"]]; out["rt"] = round(float(np.mean(v)), 2) if v else None; out["reflections"] = timing(m)["reflections"][:3]
    return out

def parse_cal(text):
    pts = []
    for line in text.splitlines():
        q = re.split(r"[\s,;]+", line.strip())
        try: pts.append((float(q[0]), float(q[1])))
        except (ValueError, IndexError): continue
    a = np.array(sorted(pts)).T if pts else np.zeros((2, 0))
    if a.shape[1] < 5 or a.shape[1] > 5000 or not np.isfinite(a).all() or np.abs(a[1]).max() > 40 or a[0].min() <= 0: raise ValueError("That doesn't look like a mic calibration file")
    return a

# ------------------------------------------------------------------ the measuring service behind the Measure page
def in_band(x, fs):
    p = np.abs(np.fft.rfft(x)) ** 2; f = np.fft.rfftfreq(len(x), 1 / fs); return 2 * p[(f > 100) & (f < 10000)].sum() / len(x) ** 2

def weight(f, kind):
    f2 = np.maximum(f, 1.) ** 2; c = 12194 ** 2 * f2 / ((f2 + 20.6 ** 2) * (f2 + 12194 ** 2))
    return c * 1.0072 if kind == "C" else c * f2 / np.sqrt((f2 + 107.7 ** 2) * (f2 + 737.9 ** 2)) * 1.2589

class Measurer:
    FRESH = {"running": True, "progress": 0, "text": "Starting", "error": None}
    SECS, VIEWS = (3, 5.5, 11, 22), {"response": response, "timing": timing, "decay": decay, "waterfall": waterfall, "distortion": distortion, "summary": summary}
    def __init__(self, app, audio=None):
        self.app, self.audio, self.store = app, audio or Audio(), Store(app.data / "measurements")
        self.stop, self.lock, self.job, self.found = threading.Event(), threading.Lock(), {"running": False}, []
        self.cfg = {"device": "", "in_ch": 1, "left": 1, "right": 2, "level": -24, "secs": 5.5, "calName": "", "spl": None, **app.store.get("measure", {})}
        self.calfile = app.data / "mic-calibration.txt"
    def _save(self): self.app.store["measure"] = self.cfg; self.app.persist()
    def interfaces(self):
        d = self.audio.devices(); out = [{"key": x["key"], "in_id": x["id"], "out_id": x["id"], "in": x["in"], "out": x["out"], "rate": int(x["rate"]), "api": x["api"]} for x in d if x["api"] in ("ASIO", "Android") and x["in"] and x["out"]]
        out.sort(key=lambda x: "FL Studio" in x["key"]); hw = lambda s: s[s.find("(") + 1:]; w = []
        for a in d:
            for b in d:
                if a["api"] == b["api"] == "WASAPI" and a["in"] and b["out"]: w.append((hw(a["key"]) != hw(b["key"]), {"key": f"Windows: {a['key'][8:]} to {b['key'][8:]}", "in_id": a["id"], "out_id": b["id"], "in": a["in"], "out": b["out"], "rate": int(b["rate"]), "api": "WASAPI"}))
        self.found = out + [x for _, x in sorted(w, key=lambda q: q[0])]
        if self.found and self.cfg["device"] not in [x["key"] for x in self.found]: self.cfg["device"] = self.found[0]["key"]
        return self.found
    def state(self, refresh=False):
        if (refresh or not self.found) and not self.job["running"]: self.interfaces()
        return {"interfaces": self.found, "cfg": self.cfg, "job": self.job, "live": bool(self.audio.live), "maxLevel": MAX_LEVEL, "secs": self.SECS}
    def configure(self, b):
        new = dict(self.cfg)
        if "device" in b:
            if b["device"] not in [x["key"] for x in self.found]: raise ValueError("That audio interface isn't connected")
            if b["device"] != new["device"]: new.update(device=b["device"], spl=None)
        for k, hi in (("in_ch", 64), ("left", 64), ("right", 64)):
            if k in b:
                if type(b[k]) is not int or not 1 <= b[k] <= hi: raise ValueError("Choose a channel")
                if k == "in_ch" and b[k] != new[k]: new["spl"] = None
                new[k] = b[k]
        if "level" in b:
            if type(b["level"]) not in (int, float) or not -60 <= b["level"] <= MAX_LEVEL: raise ValueError(f"Test level must be -60 to {MAX_LEVEL} dB")
            new["level"] = b["level"]
        if "secs" in b:
            if b["secs"] not in self.SECS: raise ValueError("Choose a sweep length")
            new["secs"] = b["secs"]
        self.cfg = new; self._save(); return self.state()
    def set_cal(self, b):
        if b.get("text"):
            parse_cal(str(b["text"])); self.calfile.write_text(str(b["text"]), "utf-8"); self.cfg["calName"] = str(b.get("name", ""))[:80]
        else: self.cfg["calName"] = ""
        self._save(); return self.state()
    def cal(self): return parse_cal(self.calfile.read_text("utf-8")) if self.cfg["calName"] and self.calfile.exists() else np.zeros((2, 0))
    def _cfg(self):
        d = next((x for x in self.found or self.interfaces() if x["key"] == self.cfg["device"]), None); c = self.cfg
        if not d: raise ValueError("No audio interface found. Connect it, then press Refresh.")
        if c["in_ch"] > d["in"]: raise ValueError(f"This interface has {d['in']} input(s). Choose another mic input.")
        if max(c["left"], c["right"]) > d["out"]: raise ValueError(f"This interface has {d['out']} outputs. Choose other speaker outputs.")
        if c["left"] == c["right"]: raise ValueError("Left and right must use different outputs")
        return {**d, "in_ch": c["in_ch"], "outs": [c["left"], c["right"]]}, d["rate"]
    # --- live level and spectrum
    def live(self, b):
        with self.lock:
            if self.job["running"]: raise ValueError("Wait for the measurement to finish")
            if not b.get("on"): self.audio.live_stop(); return {}
            cfg, fs = self._cfg(); side = b.get("noise"); cfg["noise_ch"] = self.cfg["right" if side == "right" else "left"]
            self.audio.live_start(cfg, fs, pink(fs, self.cfg["level"]) if side in ("left", "right") else None)
            threading.Thread(target=self._watch, args=(self.audio.live,), daemon=True).start(); return {}
    def _watch(self, mine):
        while self.audio.live is mine:
            time.sleep(1)
            if self.audio.live is mine and time.time() - mine["t"] > 6: self.audio.live_stop()      # page closed: don't leave noise playing
    def live_data(self):
        d = self.audio.live_data()
        if not d: return {"on": False}
        x, fs, _ = d; x = x.astype(float); w = np.hanning(len(x)); P = 2 * np.abs(np.fft.rfft(x * w)) ** 2 / (len(x) * (w ** 2).sum()); f = np.fft.rfftfreq(len(x), 1 / fs)
        c = self.cal(); P = P * 10 ** (-np.interp(f, *c) / 10) if c.shape[1] else P; P[f < 15] = 0
        g = np.geomspace(20, min(20000, .45 * fs), 60); band = [P[(f >= a * 2 ** -.0835) & (f < a * 2 ** .0835)].sum() for a in g]; o = self.cfg["spl"]; add = o or 0
        return {"on": True, "f": r(g, 1), "db": r(dB(band) + add, 1), "rms": round(float(dB(P.sum())) + add, 1), "a": round(float(dB((P * weight(f, "A") ** 2).sum())) + add, 1), "c": round(float(dB((P * weight(f, "C") ** 2).sum())) + add, 1),
                "raw": round(float(dB(np.mean(x ** 2))), 1), "peak": round(float(20 * np.log10(max(np.abs(x).max(), 1e-9))), 1), "spl": o is not None}
    def spl(self, b):
        v = b.get("reading")
        if v is None: self.cfg["spl"] = None
        else:
            if type(v) not in (int, float) or not 30 <= v <= 120: raise ValueError("Type the meter's reading, 30 to 120 dB")
            d = self.live_data()
            if not d["on"]: raise ValueError("Start the test noise first, then type what your sound meter shows")
            self.cfg["spl"] = round(v - (d["c"] - (self.cfg["spl"] or 0)), 1)
        self._save(); return self.state()
    # --- sweeps
    def snapshot(self):
        out = {}
        for i, s in list(self.app.speakers.items()):
            try: st = s.settings(); out[i] = {"delay": st["audio/out/delay"], "level": st["audio/out/level"], "eq": any(e and (b or g) for e, b, g in zip(st["eq"]["enabled"], st["eq"]["boost"], st["eq"]["gain"])), "eqSet": st["eq"]}
            except Exception: continue
        return out
    def start(self, b):
        which = b.get("which")
        if which not in ("both", "left", "right"): raise ValueError("Choose a speaker")
        with self.lock:
            if self.job["running"]: raise ValueError("A measurement is already running")
            self.audio.live_stop(); cfg, fs = self._cfg(); cal = self.cal(); self.stop.clear()
            self.job = {**self.FRESH, "ids": [], "warnings": []}
            threading.Thread(target=self._job, args=(cfg, fs, cal, dict(self.cfg), ["left", "right"] if which == "both" else [which], str(b.get("name", "")).strip()[:40]), daemon=True).start()
        return self.state()
    def simulate(self, name):
        """A measurement of both pretend speakers, without the wait."""
        audio, speed = self.audio, self.audio.speed; audio.speed = 1e6
        try: self.interfaces(); cfg, fs = self._cfg(); self.job = {**self.FRESH, "ids": [], "warnings": []}; self._job(cfg, fs, self.cal(), dict(self.cfg), ["left", "right"], name); self.job = {"running": False}
        finally: audio.speed = speed
    def cancel(self, b): self.stop.set(); self.audio.live_stop(); return {}
    def close(self): self.stop.set(); self.audio.live_stop()
    def _job(self, cfg, fs, cal, c, sides, name):
        j = self.job
        try:
            snap = self.snapshot(); x, L = sweep(fs, c["secs"], c["level"]); n, gap, lead = len(x), int(GAP * fs), int(NOISE * fs); step = n + gap
            play = np.zeros((lead + step * len(sides), max(cfg["outs"])), np.float32)
            for k, s in enumerate(sides): play[lead + k * step:lead + k * step + n, c[s] - 1] = x
            def prog(i): j["progress"] = round(i / len(play) * 90); j["text"] = "Listening to the room" if i < lead else f"Sweeping the {sides[min((i - lead) // step, len(sides) - 1)]} speaker"
            rec = self.audio.run(cfg, fs, play, self.stop, prog).astype(float); quiet = in_band(rec[lead // 3:lead], fs); stamp = time.strftime("%Y%m%d-%H%M%S"); now = time.strftime("%b %d, %I:%M %p")
            j["text"] = "Working out the results"
            for k, s in enumerate(sides):
                y = rec[lead + k * step:lead + (k + 1) * step]; ir = deconvolve(y, x, fs); at = arrival(ir, fs); pre = int(L * np.log(6.2) * fs); a = int(at) - pre
                ir = np.take(ir, np.arange(a, a + pre + int(1.5 * fs)), mode="wrap"); S = s.capitalize(); snr = float(dB(in_band(y[:n], fs) / max(quiet, 1e-30)))
                clear = 20 * np.log10(np.abs(ir).max() / max(np.sqrt(np.mean(ir[pre + int(1.0 * fs):] ** 2)), 1e-30))
                if clear < 28 or snr < 6: j["warnings"].append(f"{S} speaker wasn't heard, so nothing was saved for it. Check that it's on, its cable is in output {c[s]}, and it isn't muted."); continue
                if snr < 25: j["warnings"].append(f"{S}: the sweep was only {snr:.0f} dB above the room noise. Raise the test level or use a longer sweep.")
                m = {"name": (name + " " if name else "") + S, "time": now, "fs": fs, "i0": at - a, "L": L, "calName": c["calName"], "snr": snr, "peak": round(float(20 * np.log10(np.abs(y).max())), 1), "side": s, "at": at / fs, "snap": snap,
                     "level": c["level"], "splRef": c["level"] - 3.01 + c["spl"] if c["spl"] is not None else None}
                i = f"m-{stamp}-{S[0]}"; self.store.save(i, m, ir=ir.astype(np.float32), cal=cal); j["ids"].append(i)
            if not c["calName"]: j["warnings"].append("No mic calibration file is loaded, so the treble and bass may be off.")
        except ValueError as e: j["error"] = str(e)
        except Exception as e: j["error"] = f"{type(e).__name__}: {e}"
        finally: j["progress"] = 100; j["running"] = False
    # --- stored results
    def view(self, q):
        kind = q.get("kind", "response"); m = self.store.get(q.get("id", ""))
        if kind not in self.VIEWS: raise ValueError("Unknown view")
        if m.get("avg") and kind not in ("response", "summary"): raise ValueError("An average has no timing information. Choose a single measurement.")
        if kind == "response":
            f = int(q.get("frac", 12))
            if f not in (1, 2, 3, 6, 12, 24, 48): raise ValueError("Unknown smoothing")
            out = response(m, f)
        else: out = self.VIEWS[kind](m)
        if kind in ("response", "summary"): out["spl"] = round(out["level"] + m["splRef"], 1) if m.get("splRef") is not None else None
        return {**out, "name": m["name"], "cal": m.get("calName", "")}
    def curve(self, id):
        if str(id).endswith(".mdat"): return rew.curve(id)
        m = self.store.get(id); q = response(m, 12); snap = m.get("snap") or {}
        return {"id": id, "name": m["name"], "output": m["name"], "cal": m.get("calName", ""), "f": rew.GRID.round(2).tolist(), "db": r(np.interp(np.log(rew.GRID), np.log(q["f"]), q["db"])), "eqOn": bool(m.get("eqOn")) or any(s["eq"] for s in snap.values()), "side": m.get("side"), "eqs": {i: s.get("eqSet") for i, s in snap.items()}, "avg": bool(m.get("avg"))}
    def average(self, b):
        ids = b.get("ids")
        if not isinstance(ids, list) or not 2 <= len(ids) <= 20: raise ValueError("Tick at least two measurements to average")
        g = np.geomspace(20, 20000, 1500); tot, lev, names, on = 0, [], [], False
        for i in ids:
            m = self.store.get(i)
            if m.get("avg"): raise ValueError("Average single measurements, not averages")
            on |= any(s["eq"] for s in (m.get("snap") or {}).values()); f, H, _, _ = spectrum(m); P = np.abs(H) ** 2 * (10 ** (-np.interp(f, *m["cal"]) / 10) if m["cal"].shape[1] else 1); mid = float(dB(band_mean(f, P, 3, MID)).mean())
            tot = tot + band_mean(f, P, 48, g) / 10 ** (mid / 10); lev.append(mid); names.append(m.get("calName") or "")
        id = "m-" + time.strftime("%Y%m%d-%H%M%S") + "-AVG"
        self.store.save(id, {"name": (str(b.get("name", "")).strip()[:40] or f"Average of {len(ids)}"), "time": time.strftime("%b %d, %I:%M %p"), "avg": True, "eqOn": on, "level": float(np.mean(lev)), "calName": names[0] if len(set(names)) == 1 else ""}, f=g, db=dB(tot / len(ids)))
        return {"id": id}
    def rename(self, b):
        n = str(b.get("name", "")).strip()[:60]
        if not n: raise ValueError("Give it a name")
        self.store.rename(b.get("id"), n); return {}
    def delete(self, b): self.store.path(b.get("id")).unlink(); self.store.cache.pop(b["id"], None); return {}
    def export(self, q):
        m = self.store.get(q.get("id", "")); x = response(m, 48); L = [f"* {m['name']}", "* Exported by KH 80 Control. Relative level, 1/48 octave smoothing", "* Freq(Hz) SPL(dB)" + (" Phase(degrees)" if x.get("phase") else "")]
        ph = x.get("phase") or [None] * len(x["f"]); return {"name": m["name"], "text": "\n".join(L + [f"{f} {d}" + (f" {p}" if p is not None else "") for f, d, p in zip(x["f"], x["db"], ph)])}
    # --- left/right matching
    def match(self, q):
        """Compares left and right from one take. Uses the speaker settings noted at that time, so applying twice is harmless."""
        stamp = str(q.get("id", ""))[:17]; l, rr = (self.store.get(f"{stamp}-{c}") for c in "LR"); out = {"ms": round((rr["at"] - l["at"]) * 1e3, 3), "db": round(response(rr, 3)["level"] - response(l, 3)["level"], 1)}
        out["cm"] = round(abs(out["ms"]) * 34.3, 1); ids = [q.get("left"), q.get("right")]
        if all(ids):
            snap = l.get("snap") or {}
            if ids[0] == ids[1]: raise ValueError("Choose a different speaker for left and right")
            if any(i not in snap for i in ids): raise ValueError("Both speakers must be connected while measuring. Connect them and measure again.")
            if abs(out["ms"]) > 10: raise ValueError("The two speakers are over 10 ms apart, which isn't believable. Measure again.")
            if abs(out["db"]) > 6: raise ValueError("The two speakers differ by over 6 dB. Check cables and gain knobs first, then measure again.")
            d = [snap[ids[0]]["delay"], snap[ids[1]]["delay"]]; v = [snap[ids[0]]["level"], snap[ids[1]]["level"]]; n = round(out["ms"] * 48)
            d = [d[0] + max(n, 0), d[1] + max(-n, 0)]; low = min(d); d = [i - low for i in d]; v = [v[0] - max(-out["db"], 0), v[1] - max(out["db"], 0)]       # only ever turns the louder one down
            out["plan"] = {ids[0]: {"audio/out/delay": d[0], "audio/out/level": round(v[0], 1)}, ids[1]: {"audio/out/delay": d[1], "audio/out/level": round(v[1], 1)}}
        return out
    def match_apply(self, b):
        self.app.guard(); p = self.match(b).get("plan")
        if not p: raise ValueError("Choose which speaker is left and which is right")
        for i in p: self.app.pick({"serials": [i]})
        for i, st in p.items():
            for k, v in st.items(): self.app.set({"serials": [i], "path": k, "value": v})
        return {"plan": p}
