"""Tests against pretend speakers only. Run: python -m unittest -v"""
import http.client, json, pathlib, tempfile, threading, unittest
import server
from simulator import start
class T(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.sims = [start("A"), start("B")]
        self.app = server.App(pathlib.Path(self.tmp.name), [("127.0.0.1", s[1]) for s in self.sims]); self.app.scan()
        self.srv = server.serve(self.app, 0); threading.Thread(target=self.srv.serve_forever, daemon=True).start()
    def tearDown(self):
        self.srv.shutdown(); self.srv.server_close()
        for s in self.app.speakers.values(): s.close()
        for s in self.sims: s[0].shutdown(); s[0].server_close()
        self.tmp.cleanup()
    def req(self, path, body=None, **h):
        p = self.srv.server_port; c = http.client.HTTPConnection("127.0.0.1", p)
        c.request("GET" if body is None else "POST", path, None if body is None else json.dumps(body), {"Host": f"127.0.0.1:{p}", "X-Token": server.TOKEN, **h})
        r = c.getresponse(); return r.status, json.loads(r.read())
    def out(self, i=0): return self.sims[i][2]["audio"]["out"]
    def eq(self, **k): return {**{f: list(self.out()["equalizer"][f]) for f in server.check_eq.__globals__["EQ_FIELDS"]}, **k}
    def test_startup_changes_nothing(self): self.assertEqual([s[3] for s in self.sims], [[], []])
    def test_set_both(self):
        self.assertEqual(self.req("/api/set", {"serials": ["A", "B"], "path": "audio/out/dimm", "value": -12})[0], 200)
        self.assertEqual([self.out(0)["dimm"], self.out(1)["dimm"]], [-12, -12])
    def test_limits(self):
        for p, v in (("audio/out/dimm", 1), ("audio/out/level", 101), ("audio/out/mute", 1), ("audio/out/delay", None), ("device/update/enable", True), ("audio/in/gain", float("nan"))):
            self.assertEqual(self.req("/api/set", {"serials": ["A"], "path": p, "value": v})[0], 400, p)
        self.assertEqual(self.req("/api/eq", {"serials": ["A"], "eq": self.eq(boost=[15.5] + [0.0] * 9)})[0], 400)
        self.assertEqual(self.req("/api/eq", {"serials": ["A"], "eq": self.eq(q=[1.0])})[0], 400)
        self.assertEqual(self.sims[0][3], [])
        for b in (15.0, -15.0): self.assertEqual(self.req("/api/eq", {"serials": ["A"], "eq": self.eq(boost=[b] + [0.0] * 9)})[0], 200); self.assertEqual(self.out()["equalizer"]["boost"][0], b)
    def test_other_sites_blocked(self):
        b = {"serials": ["A"], "path": "audio/out/mute", "value": True}
        self.assertEqual(self.req("/api/set", b, **{"X-Token": "no"})[0], 403)
        self.assertEqual(self.req("/api/set", b, Host="evil.example")[0], 403); self.assertFalse(self.out()["mute"])
    def test_bypass_survives_restart(self):
        on = [True] * 3 + [False] * 7
        self.req("/api/eq", {"serials": ["A"], "eq": self.eq(enabled=on)}); self.req("/api/bypass", {"serials": ["A"], "on": True})
        self.assertFalse(any(self.out()["equalizer"]["enabled"])); self.assertEqual(self.req("/api/commit", {"serials": ["A"]})[0], 400)
        again = server.App(pathlib.Path(self.tmp.name), self.app.sim); again.scan(); again.bypass({"serials": ["A"], "on": False})
        self.assertEqual(self.out()["equalizer"]["enabled"], on)
        for s in again.speakers.values(): s.close()
    def test_presets_keep_volume(self):
        self.req("/api/eq", {"serials": ["A"], "eq": self.eq(boost=[-5.0] + [0.0] * 9)}); self.req("/api/preset-save", {"name": "x"})
        self.req("/api/eq", {"serials": ["A"], "eq": self.eq(boost=[0.0] * 10)}); self.req("/api/set", {"serials": ["A"], "path": "audio/out/dimm", "value": -30})
        self.assertEqual(self.req("/api/preset-load", {"name": "x"})[0], 200)
        self.assertEqual((self.out()["equalizer"]["boost"][0], self.out()["dimm"], self.out(1)["equalizer"]["boost"][0]), (-5, -30, 0))
    def test_restore(self):
        for p, v in (("audio/out/dimm", -30), ("audio/out/delay", 9), ("ui/logo/brightness", 5)): self.req("/api/set", {"serials": ["A"], "path": p, "value": v})
        self.assertEqual(self.req("/api/restore", {"serials": ["A"]})[0], 200)
        self.assertEqual((self.out()["dimm"], self.out()["delay"], self.sims[0][2]["ui"]["logo"]["brightness"]), (0, 0, 100))
    def test_offline(self):
        self.app.speakers["A"].close(); self.app.speakers["A"].port = 1
        st = self.req("/api/state")[1]["speakers"]; self.assertEqual([s["online"] for s in st], [False, True])
        self.assertEqual(self.req("/api/set", {"serials": ["A"], "path": "audio/out/mute", "value": True})[0], 502)
    def test_ab_profiles(self):
        A, B = [-5.0] + [0.0] * 9, [0.0, -3.0] + [0.0] * 8; on = [True] * 2 + [False] * 8; go = lambda **k: self.assertEqual(self.req("/api/ab", k)[0], 200); now = lambda: self.out()["equalizer"]["boost"]
        self.req("/api/eq", {"serials": ["A"], "eq": self.eq(boost=A, enabled=on)}); go(to="b"); self.assertEqual(now(), A)       # a new profile starts as a copy
        self.req("/api/eq", {"serials": ["A"], "eq": self.eq(boost=B)}); go(to="a"); self.assertEqual(now(), A); self.assertEqual(self.req("/api/state")[1]["ab"]["other"]["A"]["boost"], B)
        self.req("/api/bypass", {"serials": ["A"], "on": True}); go(to="b"); self.assertEqual((now(), self.out()["equalizer"]["enabled"]), (B, on)); go(copy=True); go(to="a"); self.assertEqual(now(), B)
    def test_lock(self):
        self.req("/api/preset-save", {"name": "x"}); self.req("/api/lock", {"on": True}); n = len(self.sims[0][3])
        for p, b in (("set", {"serials": ["A"], "path": "audio/out/delay", "value": 5}), ("eq", {"serials": ["A"], "eq": self.eq()}), ("ab", {"to": "b"}), ("preset-load", {"name": "x"}), ("restore", {"serials": ["A"]})):
            self.assertEqual(self.req("/api/" + p, b)[0], 400, p)
        self.assertEqual(len(self.sims[0][3]), n); self.assertEqual(self.req("/api/set", {"serials": ["A"], "path": "audio/out/dimm", "value": -5})[0], 200)
        self.req("/api/lock", {"on": False}); self.assertEqual(self.req("/api/set", {"serials": ["A"], "path": "audio/out/delay", "value": 5})[0], 200)
    def test_house_curve(self):
        self.assertEqual(self.req("/api/target", {"name": "custom", "points": [[100, 4], [30, 6], [1000, 0]]})[0], 200); self.assertEqual(self.req("/api/state")[1]["target"]["points"][0], [30, 6])
        for p in ([[100, 1]], [[100, 99], [200, 0]], [[100, 1], [100, 2]], "x"): self.assertEqual(self.req("/api/target", {"name": "custom", "points": p})[0], 400)
    def test_old_undo_data(self):
        del self.app.store["originals"]["A"]["device/standby/level"]; self.assertEqual(self.req("/api/restore", {"serials": ["A"]})[0], 200)
        self.assertEqual(self.req("/api/set", {"serials": ["A"], "path": "device/standby/level", "value": -70})[0], 200); self.assertEqual(self.req("/api/set", {"serials": ["A"], "path": "device/standby/level", "value": -50})[0], 400)
        self.assertEqual(self.req("/api/layout", {"room": {"w": 1}})[0], 400)
    def test_room(self):
        old = {k: 100 for k in ("w", "d", "h", "rt", "sym", *(a + c for a in "lrs" for c in "xyz"))}; sofa = {"t": "sofa", "x": 9, "y": 9, "z": 0, "w": 190, "d": 90, "h": 80, "r": 2}
        self.assertEqual(self.req("/api/layout", {"room": old})[0], 200)          # rooms saved by earlier versions still load
        new = {**old, "da": 0, "dx": 175, "dy": 27, "dw": 180, "dd": 80, "dh": 75, "mw": 61, "inch": 0, "fin": 1, "items": [sofa]}
        self.assertEqual(self.req("/api/layout", {"room": new})[0], 200); self.assertEqual(self.req("/api/state")[1]["room"], new)
        for bad in ({**new, "items": [sofa] * 13}, {**new, "items": [{**sofa, "t": "x"}]}, {**new, "items": [{**sofa, "w": -1}]}, {**new, "items": 5}, {**new, "zz": 1}):
            self.assertEqual(self.req("/api/layout", {"room": bad})[0], 400)
    def test_hidden_lines_are_remembered(self):
        self.assertEqual(self.req("/api/hide", {"keys": ["L", "RE"]})[0], 200); self.assertEqual(self.req("/api/state")[1]["hide"], ["L", "RE"])
        self.assertEqual(server.App(pathlib.Path(self.tmp.name)).store["hide"], ["L", "RE"]); self.assertEqual(self.req("/api/hide", {"keys": "L"})[0], 400)
    def test_auto_range(self):
        self.assertEqual(self.req("/api/state")[1]["autoEq"], [45, 250])
        for lo, hi in ((19, 250), (45, 20001), (250, 45), (100, 110), (None, 250), ("45", 250)): self.assertEqual(self.req("/api/auto-range", {"lo": lo, "hi": hi})[0], 400)
        self.assertEqual(self.req("/api/auto-range", {"lo": 20, "hi": 20000})[0], 200); self.assertEqual(self.req("/api/state")[1]["autoEq"], [20, 20000])
        self.assertEqual(server.App(pathlib.Path(self.tmp.name)).store["autoEq"], [20, 20000]); self.req("/api/auto-range", {"lo": 45, "hi": 250})
    def test_few_messages(self):
        for s in self.sims: s[0].asked.count = 0
        self.req("/api/state"); self.assertEqual([s[0].asked.count for s in self.sims], [3, 3])      # each message costs a real speaker about 60 ms
        self.req("/api/meter"); self.assertEqual([s[0].asked.count for s in self.sims], [4, 4])
        self.req("/api/set", {"serials": ["A"], "path": "audio/out/dimm", "value": -5}); self.assertEqual(self.sims[0][0].asked.count, 5)
        self.req("/api/eq", {"serials": ["A"], "eq": self.eq(boost=[-3.0] + [0.0] * 9)}); self.assertEqual(self.sims[0][0].asked.count, 7)
        self.assertEqual(self.sims[0][3], [("audio/out/dimm", -5.0), ("audio/out/equalizer/boost", [-3.0] + [0.0] * 9)])
    def test_lost_speaker_does_not_hold_up_the_other(self):
        import time
        b = self.app.speakers["B"]; b.close(); b.online = False; b.host = "10.255.255.1"; b.port = 9      # an address that never answers
        for _ in range(3):
            t = time.time(); s = self.req("/api/state")[1]["speakers"]; self.assertLess(time.time() - t, .5)
            self.assertEqual([x["online"] for x in s], [True, False])
        b.host, b.port = self.app.sim[1]; end = time.time() + 8
        while not b.online and time.time() < end: self.req("/api/state"); time.sleep(.1)
        self.assertTrue(b.online)
if __name__ == "__main__": unittest.main()
