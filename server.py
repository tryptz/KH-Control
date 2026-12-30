"""KH 80 dashboard. Run:  python server.py        Practice mode with two pretend speakers:  python server.py --sim"""
import argparse, json, pathlib, re, secrets, threading, time, webbrowser
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import parse_qsl, unquote
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import numpy as np
import rew
from link import Link
from measure import DemoRoom, Measurer
from themes import THEMES
from ssc import MAX_BOOST, SSCError, Speaker, WRITABLE, check, check_eq, discover, number

HERE = pathlib.Path(__file__).parent
TOKEN = secrets.token_urlsafe(24)
LOCKED = ("audio/out/level", "audio/out/delay", "audio/out/phase_correction", "audio/in/gain", "audio/in/phase_invert")
TARGETS = {"flat": [[20, 0], [20000, 0]], "tilt": [[20, 2], [200, 1], [1000, 0], [20000, -2]], "warm": [[20, 5], [100, 4], [300, 1], [1000, 0], [20000, -4]]}
FURNITURE = ("panel", "trap", "sofa", "bed", "shelf", "cabinet", "cloud")
PRESET_KEYS = ("audio/out/delay", "audio/out/phase_correction")     # presets never touch volume

def eq_curve(eq):
    return sum((rew.response(t, f, q, b) + g for t, f, q, b, g, on in zip(*(eq[k] for k in ("type", "frequency", "q", "boost", "gain", "enabled"))) if on and t in ("PARAMETRIC", "LOSHELF", "HISHELF")), np.zeros(len(rew.GRID)))

class App:
    def __init__(self, data, sim=()):
        self.data, self.sim, self.speakers, self.lock = data, list(sim), {}, threading.RLock()
        self.pool, self.waking = ThreadPoolExecutor(16), set()      # speakers are slow to answer, so they are always asked at the same time
        data.mkdir(parents=True, exist_ok=True)
        self.store = {"names": {}, "presets": {}, "originals": {}, "bypass": {}, "maxLevel": 100, "unsaved": [], "locked": False, "ab": {"slot": "a", "a": {}, "b": {}}, "target": "flat", "custom": TARGETS["tilt"], "room": None, "sides": {}, "theme": "dusk", "hosts": [], "hide": [], "guessedEq": {}, "autoEq": [45, 250], "link": False, "phones": {}, "pc": None}
        self.on_theme = lambda name: None
        f = data / "settings.json"
        if f.exists(): self.store.update(json.loads(f.read_text("utf-8")))
        self.measure = Measurer(self, DemoRoom(self) if self.sim else None); self.link = Link(self)
    def practice(self):
        """Practice mode, the first time: names the pretend speakers and gives them a simulated measurement each, so there is something to look at."""
        self.scan()
        if not self.store["names"]: self.store["names"] = dict(zip(sorted(self.speakers), ("Left", "Right"))); self.persist()
        try:
            if not any(s["app"] for s in self.measure.store.list()): self.measure.simulate("Simulated")
        except Exception: pass      # practice mode is still useful without them
    def persist(self):
        with self.lock:
            t = self.data / "settings.tmp"; t.write_text(json.dumps(self.store, indent=1), "utf-8"); t.replace(self.data / "settings.json")
    def each(self, speakers, fn): return list(self.pool.map(fn, speakers))
    def wake(self, s):
        """Tries a lost speaker in the background, so it never holds up the others."""
        with self.lock:
            if s.serial in self.waking: return
            self.waking.add(s.serial)
        def go():
            try: s.get("device/name")
            except SSCError: pass
            finally: self.waking.discard(s.serial)
        self.pool.submit(go)
    def scan(self, b=None):
        """{"known": true} only tries the addresses that worked last time, which takes a moment instead of seconds."""
        def add(where):
            host, port = where
            if any(s.host == host and s.port == port and s.online for s in list(self.speakers.values())): return
            s = Speaker(host, port)
            try:
                s.identify(); original = s.settings() if s.serial not in self.store["originals"] else None
            except SSCError: return s.close()
            with self.lock:
                old = self.speakers.get(s.serial)
                if old and old.online: return s.close()
                self.speakers[s.serial] = s
                if original: self.store["originals"][s.serial] = original; self.persist()
        self.each(self.sim or [(h, 45) for h in (self.store["hosts"] if (b or {}).get("known") else discover())], add)
        hosts = sorted({*self.store["hosts"], *(s.host for s in self.speakers.values())})[-8:]
        if not self.sim and hosts != self.store["hosts"]: self.store["hosts"] = hosts; self.persist()
        return self.state()
    def state(self):
        def one(s):
            base = {"serial": s.serial, "info": s.info, "label": self.store["names"].get(s.serial, ""), "bypass": s.serial in self.store["bypass"], "unsaved": s.serial in self.store["unsaved"]}
            if not s.online: self.wake(s); return {**base, "online": False, "error": "Speaker not responding"}
            try: return {**base, "online": True, **s.everything()}
            except SSCError as e: return {**base, "online": False, "error": str(e)}
        return {"speakers": self.each(sorted(self.speakers.values(), key=lambda s: (self.store["names"].get(s.serial, "").lower(), s.serial)), one), "presets": sorted(self.store["presets"]),
                "maxLevel": self.store["maxLevel"], "maxBoost": MAX_BOOST, "locked": self.store["locked"], "target": {"name": self.store["target"], "points": self.target()},
                "ab": {"slot": self.store["ab"]["slot"], "other": self.store["ab"]["b" if self.store["ab"]["slot"] == "a" else "a"]}, "room": self.store["room"], "sides": self.store["sides"], "hide": self.store["hide"], "autoEq": self.store["autoEq"], "sim": bool(self.sim)}
    def meter(self):
        def one(s):
            try: return s.serial, s.meter()
            except SSCError: return s.serial, None
        return {i: m for i, m in self.each([s for s in list(self.speakers.values()) if s.online], one) if m}
    def pick(self, b):
        ids = b.get("serials")
        if not isinstance(ids, list) or not ids or any(i not in self.speakers for i in ids): raise ValueError("Choose a connected speaker")
        return [self.speakers[i] for i in ids]
    def unbypass(self, serial):
        with self.lock:
            if self.store["bypass"].pop(serial, None) is not None: self.persist()
    def changed(self, serial, saved=False):
        with self.lock:
            if (serial in self.store["unsaved"]) == saved:
                (self.store["unsaved"].remove if saved else self.store["unsaved"].append)(serial); self.persist()
    def guard(self):
        if self.store["locked"]: raise ValueError("Calibration is locked. Unlock it in Settings first.")
    def target(self): return TARGETS.get(self.store["target"]) or self.store["custom"]
    # --- actions
    def lock_(self, b): self.store["locked"] = b.get("on") is True; self.persist(); return {}
    def set_theme(self, b):
        if b.get("name") not in THEMES: raise ValueError("Unknown theme")
        self.store["theme"] = b["name"]; self.persist(); self.on_theme(b["name"]); return {}
    def set_target(self, b):
        name = b.get("name")
        if name not in (*TARGETS, "custom"): raise ValueError("Unknown house curve")
        if name == "custom" and "points" in b:
            p = b["points"]
            if not isinstance(p, list) or not 2 <= len(p) <= 500 or any(not isinstance(q, list) or len(q) != 2 for q in p): raise ValueError("A house curve needs 2 to 500 lines of frequency and dB")
            p = sorted([float(number(f, 1, 48000, "Frequency")), float(number(d, -12, 12, "House curve dB"))] for f, d in p)
            if any(a[0] == c[0] for a, c in zip(p, p[1:])): raise ValueError("The house curve has the same frequency twice")
            self.store["custom"] = p
        self.store["target"] = name; self.persist(); return {}
    def hide(self, b):
        k = b.get("keys")
        if not isinstance(k, list) or len(k) > 20 or any(not isinstance(x, str) or len(x) > 8 for x in k): raise ValueError("Bad request")
        self.store["hide"] = k; self.persist(); return {}
    def auto_range(self, b):
        """The part of the sound AutoEq may work on."""
        lo, hi = (float(number(b.get(k), 20, 20000, "AutoEq range in Hz")) for k in ("lo", "hi"))
        if hi < lo * 1.25: raise ValueError("The AutoEq range is too narrow. Make the second number at least a quarter higher than the first.")
        self.store["autoEq"] = [lo, hi]; self.persist(); return {}
    def side(self, name):
        i = self.store["sides"].get(name) or next((i for i, n in self.store["names"].items() if name in n.lower()), None); return self.speakers.get(i)
    def sweep(self, id):
        """A measurement, plus "then": what the EQ was doing to it, so the page can show it without EQ and with any other EQ."""
        r = self.measure.curve(id); eqs = r.pop("eqs", {}); out = re.search(r"OUT(\d+)$", r["output"]); c = self.measure.cfg
        if out and "side" not in r: r["side"] = {c["left"]: "left", c["right"]: "right"}.get(int(out[1]))
        s = r.get("side") and self.side(r["side"]); known = s and eqs.get(s.serial); r["guess"] = False
        if r.get("eqOn") and s and not known:          # measured before the app noted the whole EQ: take the one in the speaker, and keep to it
            known = self.store["guessedEq"].get(id)
            if not known and s.online and s.serial not in self.store["bypass"]:
                known = s.eq(); self.store["guessedEq"][id] = known; self.persist()
            r["guess"] = True
        r["then"] = eq_curve(known).round(2).tolist() if known else None
        return r
    def suggest(self, id):
        m = self.sweep(id)
        p = np.array(self.target(), float); t = np.interp(np.log(rew.GRID), np.log(p[:, 0]), p[:, 1]); mid = np.interp(np.log(np.geomspace(300, 3000, 60)), np.log(p[:, 0]), p[:, 1]).mean()
        return rew.suggest(np.array(m["db"]) - np.array(m["then"] or 0) - (t - mid), *self.store["autoEq"])
    def layout(self, b):
        if "room" in b:
            r = b["room"]; keys = {"w", "d", "h", "rt", "sym", *(a + c for a in "lrs" for c in "xyz")}
            more = {"da", "dx", "dy", "dw", "dd", "dh", "mw", "inch", "fin"}  # desk, screen width, unit, speaker colour
            if not isinstance(r, dict) or not keys <= set(r) <= keys | more | {"items"}: raise ValueError("Room data is incomplete")
            room = {k: number(v, 0, 2000, "Room size") for k, v in r.items() if k != "items"}
            things = r.get("items", [])
            if not isinstance(things, list) or len(things) > 12: raise ValueError("Use up to 12 things in the room")
            for i in things:
                if not isinstance(i, dict) or set(i) != {"t", "x", "y", "z", "w", "d", "h", "r"} or i["t"] not in FURNITURE: raise ValueError("Unknown thing in the room")
            room["items"] = [{k: v if k == "t" else number(v, 0, 2000, "Size") for k, v in i.items()} for i in things]
            self.store["room"] = room
        if "sides" in b: self.store["sides"] = {k: str((b["sides"] or {}).get(k, ""))[:40] for k in ("left", "right")}
        self.persist(); return {}
    def ab(self, b):
        """Two EQ profiles. Switching keeps what is playing now, then plays the other one."""
        self.guard(); st = self.store["ab"]; other = "b" if st["slot"] == "a" else "a"; sp = [s for s in self.speakers.values() if s.online]
        if not sp: raise ValueError("No speaker is connected")
        if b.get("to") not in ("a", "b") and not b.get("copy"): raise ValueError("Choose profile A or B")
        on = [s.serial for s in sp if s.serial in self.store["bypass"]]
        if on: self.bypass({"serials": on, "on": False})
        now = dict(self.each(sp, lambda s: (s.serial, s.eq()))); st[st["slot"]].update(now)
        if b.get("copy"): st[other].update(now)
        elif b["to"] != st["slot"]:
            st["slot"] = other; self.persist()
            def play(s):
                if s.serial in st[other]: s.set_eq(check_eq(st[other][s.serial], len(now[s.serial]["q"]), trusted=True)); self.changed(s.serial)
                else: st[other][s.serial] = now[s.serial]
            self.each(sp, play)
        self.persist(); return {}
    def set(self, b):
        v = check(b.get("path"), b.get("value"), self.store["maxLevel"])
        if b["path"] in LOCKED: self.guard()
        r = dict(self.each(self.pick(b), lambda s: (s.serial, s.set(b["path"], v))))
        if b["path"] not in ("audio/out/dimm", "audio/out/mute"): [self.changed(i) for i in r]
        return r
    def eq(self, b):
        self.guard()
        def one(s):
            r = s.set_eq(b.get("eq"), lambda now: check_eq(b.get("eq"), len(now["q"]))); self.unbypass(s.serial); self.changed(s.serial); return s.serial, r
        return dict(self.each(self.pick(b), one))
    def bypass(self, b):
        on = b.get("on") is True
        def one(s):
            saved, eq = self.store["bypass"].get(s.serial), s.eq()
            if on and saved is None:
                with self.lock: self.store["bypass"][s.serial] = eq["enabled"]; self.persist()     # saved first, so it can always be undone
                s.set_eq({**eq, "enabled": [False] * len(eq["enabled"])})
            elif not on and saved is not None:
                s.set_eq({**eq, "enabled": saved}); self.unbypass(s.serial)
        self.each(self.pick(b), one); return {}
    def find(self, b):
        def blink(s):
            try:
                old = s.get("ui/logo/brightness")
                try:
                    for v in (0, 100) * 4: s.set("ui/logo/brightness", v); time.sleep(.4)
                finally: s.set("ui/logo/brightness", old)
            except SSCError: pass
        for s in self.pick(b): threading.Thread(target=blink, args=(s,)).start()
        return {}
    def label(self, b):
        name = str(b.get("name", ""))[:30]
        for s in self.pick(b): self.store["names"][s.serial] = name
        self.persist(); return {}
    def preset_save(self, b):
        name = str(b.get("name", "")).strip()[:40]
        if not name: raise ValueError("Give the preset a name")
        snap = {}
        for s in self.speakers.values():
            if not s.online: continue
            st = s.settings(); eq = st["eq"]
            if s.serial in self.store["bypass"]: eq = {**eq, "enabled": self.store["bypass"][s.serial]}
            snap[s.serial] = {"eq": eq, **{k: st[k] for k in PRESET_KEYS}}
        if not snap: raise ValueError("No speaker is connected")
        self.store["presets"][name] = snap; self.persist(); return {}
    def preset_load(self, b):
        self.guard(); p = self.store["presets"].get(b.get("name"))
        if p is None: raise ValueError("That preset no longer exists")
        done = [s for i, s in self.speakers.items() if i in p]
        if not done: raise ValueError("This preset was saved for other speakers")
        self.each(done, lambda s: self.apply(s, p[s.serial], PRESET_KEYS))
        return {"applied": len(done)}
    def preset_delete(self, b): self.store["presets"].pop(b.get("name"), None); self.persist(); return {}
    def apply(self, s, st, keys):
        eq = check_eq(st["eq"], len(st["eq"]["q"]), trusted=True)      # values that came from this speaker
        now = s.read(keys)
        for k in keys:
            if k in st and st[k] != now[k]: s.set(k, check(k, st[k], 120))          # older undo data lacks newer settings
        s.set_eq(eq); self.unbypass(s.serial); self.changed(s.serial)
    def restore(self, b):
        self.guard()
        self.each(self.pick(b), lambda s: self.apply(s, self.store["originals"][s.serial], WRITABLE))
        return {}
    def commit(self, b):
        for s in self.pick(b):
            if s.serial in self.store["bypass"]: raise ValueError("Turn EQ bypass off before saving to the speaker")
        for s in self.pick(b): s._call("device/save_settings", True); self.changed(s.serial, saved=True)
        return {}

class Handler(BaseHTTPRequestHandler):
    app = remote = None         # remote: only on a phone, see link.py
    POST = {k: k.replace("-", "_") for k in ("set", "eq", "bypass", "find", "label", "preset-save", "preset-load", "preset-delete", "restore", "commit", "scan", "ab", "layout", "hide", "auto-range")} | {"lock": "lock_", "target": "set_target", "theme": "set_theme"}
    MPOST = {"config": "configure", "cal": "set_cal", "live": "live", "spl": "spl", "start": "start", "stop": "cancel", "average": "average", "rename": "rename", "delete": "delete", "match": "match_apply"}
    wbufsize = 1 << 16          # headers and body leave together
    def log_message(self, *a): pass
    def reply(self, code, body, kind="application/json"):
        body = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        for k, v in (("Content-Type", kind + "; charset=utf-8"), ("Content-Length", len(body)), ("Cache-Control", "no-store"),
                     ("X-Frame-Options", "DENY"), ("X-Content-Type-Options", "nosniff")): self.send_header(k, str(v))
        self.end_headers(); self.wfile.write(body)
    def allowed(self, api=True):
        # Only this PC's own page may give orders: other websites can't read the token or fake the host.
        host = self.headers.get("Host", "")
        ok = re.fullmatch(r"(127\.0\.0\.1|localhost):%d" % self.server.server_port, host) and (not api or secrets.compare_digest(self.headers.get("X-Token", ""), TOKEN))
        if not ok: self.reply(403, {"error": "Reload the dashboard page"})
        return ok
    def run(self, fn):
        try: self.reply(200, fn())
        except (ValueError, KeyError) as e: self.reply(400, {"error": str(e)})
        except SSCError as e: self.reply(502, {"error": str(e)})
        except Exception as e: self.reply(500, {"error": f"{type(e).__name__}: {e}"})
    def do_GET(self):
        path, _, q = self.path.partition("?")
        if path == "/":
            if self.allowed(False): self.reply(200, (HERE / "index.html").read_text("utf-8").replace("__TOKEN__", TOKEN).replace("__THEMES__", json.dumps(THEMES)).replace("__THEME__", self.app.store["theme"]).encode(), "text/html")
            return
        if path in ("/font/400.ttf", "/font/600.ttf", "/font/700.ttf"):
            if self.allowed(False): self.reply(200, (HERE / "fonts" / path[6:]).read_bytes(), "font/ttf")
            return
        if not self.allowed(): return
        if self.remote and path == "/api/pc": return self.run(self.remote.state)
        if self.remote and self.remote.on: return self.reply(*self.remote.send("GET", self.path))
        if path == "/api/ping": self.reply(200, {})
        elif path == "/api/link": self.run(self.app.link.state)
        elif path == "/api/state": self.run(self.app.state)
        elif path == "/api/meter": self.run(self.app.meter)
        elif path == "/api/sweeps": self.run(self.app.measure.store.list)
        elif path == "/api/sweep": self.run(lambda: self.app.sweep(unquote(q)))
        elif path == "/api/suggest": self.run(lambda: self.app.suggest(unquote(q)))
        elif path == "/api/preset": self.run(lambda: self.app.store["presets"][unquote(q)])
        elif path.startswith("/api/m/"):
            m, a = self.app.measure, dict(parse_qsl(q))
            fn = {"state": lambda: m.state("refresh" in a), "live": m.live_data, "view": lambda: m.view(a), "export": lambda: m.export(a), "match": lambda: m.match(a)}.get(path[7:])
            self.run(fn) if fn else self.reply(404, {"error": "Not found"})
        else: self.reply(404, {"error": "Not found"})
    def do_POST(self):
        if not self.allowed(): return
        special = {"/api/link": self.app.link.change, **({"/api/pc": self.remote.change} if self.remote else {})}.get(self.path)
        name = self.POST.get(self.path.removeprefix("/api/")); part = self.MPOST.get(self.path.removeprefix("/api/m/")) if self.path.startswith("/api/m/") else None
        n = int(self.headers.get("Content-Length") or 0)
        if not (name or part or special) or n > 400_000: return self.reply(404, {"error": "Not found"})
        raw = self.rfile.read(n)
        if self.remote and self.remote.on and self.path != "/api/pc": return self.reply(*self.remote.send("POST", self.path, raw))
        def go():
            b = json.loads(raw or b"{}")
            if not isinstance(b, dict): raise ValueError("Bad request")
            if special: return special(b)
            if part: return getattr(self.app.measure, part)(b)
            return getattr(self.app, name)(b)
        self.run(go)

def serve(app, port):
    Handler.app = app
    return ThreadingHTTPServer(("127.0.0.1", port), Handler)

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--sim", action="store_true"); ap.add_argument("--port", type=int, default=8980); ap.add_argument("--no-open", action="store_true")
    a = ap.parse_args(); sim = ()
    if a.sim:
        from simulator import start
        sim = [("127.0.0.1", start(f"SIM{i}", .06)[1]) for i in (1, 2)]
    app = App(HERE / ("data-sim" if a.sim else "data"), sim)
    if a.sim: app.practice()
    app.link.resume(); srv = serve(app, a.port); url = f"http://127.0.0.1:{a.port}/"
    threading.Thread(target=app.scan, daemon=True).start()
    print(f"KH 80 dashboard: {url}\nClose this window to stop it.", flush=True)
    if not a.no_open: webbrowser.open(url)
    try: srv.serve_forever()
    except KeyboardInterrupt: pass
