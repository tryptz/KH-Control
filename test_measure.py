"""Measuring tests against a pretend room with known answers. Run: python -m unittest test_measure"""
import json, pathlib, tempfile, time, unittest
import numpy as np
import measure as M, server
from simulator import start
class T(unittest.TestCase):
    @classmethod
    def setUpClass(c):
        c.tmp = tempfile.TemporaryDirectory(); c.sims = [start("A"), start("B")]; c.app = server.App(pathlib.Path(c.tmp.name), [("127.0.0.1", s[1]) for s in c.sims]); c.app.scan()
        c.m = c.app.measure; c.m.audio = M.FakeAudio(1e6); c.m.interfaces(); c.ids = c.take(c)
    @classmethod
    def tearDownClass(c):
        for s in c.app.speakers.values(): s.close()
        for s in c.sims: s[0].shutdown(); s[0].server_close()
        c.tmp.cleanup()
    def take(self, which="both"):
        self.m.start({"which": which}); t = time.time()
        while self.m.job["running"] and time.time() - t < 60: time.sleep(.05)
        return list(self.m.job["ids"])
    def view(self, kind, i=0, **k): v = self.m.view({"id": self.ids[i], "kind": kind, **k}); json.dumps(v, allow_nan=False); return v
    def test_response(self):
        n = 1 << 17
        for i in (0, 1):
            q = self.view("response", i); g = M.grid(); true = M.dB(M.band_mean(np.fft.rfftfreq(n, 1 / 48000), np.abs(np.fft.rfft(self.m.audio.room(48000, i), n)) ** 2, 12, g))
            self.assertLess(np.abs(np.array(q["db"]) + q["level"] - true)[(g > 25) & (g < 19000)].max(), .3)
    def test_decay_distortion_reflection(self):
        rows = {w["f"]: w for w in self.view("decay")["rows"]}; self.assertAlmostEqual(rows[63]["t30"], .5, delta=.03)
        d = self.view("distortion"); k = int(np.argmin(np.abs(np.array(d["f"]) - 1000))); self.assertAlmostEqual(d["h2"][k], -40, delta=1); self.assertLess(d["h3"][k], -65)
        w = self.view("timing")["reflections"][0]; self.assertAlmostEqual(w["ms"], 3, delta=.05); self.assertAlmostEqual(w["db"], -12, delta=.5)
    def test_all_views(self):
        for k in M.Measurer.VIEWS: self.view(k)
        for f in (1, 3, 24, 48): self.view("response", frac=f)
        self.assertGreater(len(self.m.export({"id": self.ids[0]})["text"].splitlines()), 400)
    def test_match(self):
        q = {"id": self.ids[0], "left": "A", "right": "B"}; r = self.m.match(q); self.assertAlmostEqual(r["ms"], .5, delta=.01); self.assertAlmostEqual(r["db"], 2, delta=.1)
        for _ in (1, 2): self.m.match_apply(q)                      # twice gives the same result as once
        o = [s[2]["audio"]["out"] for s in self.sims]; self.assertEqual([x["delay"] for x in o], [24, 0]); self.assertEqual(o[0]["level"], 100); self.assertAlmostEqual(o[1]["level"], 98, delta=.1)
    def test_average_and_files(self):
        i = self.m.average({"ids": self.ids})["id"]; self.assertEqual(len(self.m.view({"id": i})["db"]), 480); self.m.rename({"id": i, "name": "x"}); self.assertIn("x", [s["name"] for s in self.m.store.list()])
        with self.assertRaises(ValueError): self.m.view({"id": i, "kind": "decay"})
        self.m.delete({"id": i}); self.assertNotIn(i, [s["id"] for s in self.m.store.list()])
        for bad in ("../settings", "m-20260101-000000-L", "x.mdat"):
            with self.assertRaises(ValueError): self.m.view({"id": bad})
    def test_silent_speaker_not_saved(self):
        a = self.m.audio; old = a._mic; a._mic = lambda play, fs: old(np.concatenate([play[:, :1] * 0, play[:, 1:]], 1), fs)
        try: ids = self.take()
        finally: a._mic = old
        self.assertEqual([i[-1] for i in ids], ["R"]); self.assertIn("Left speaker wasn't heard", self.m.job["warnings"][0])
    def test_limits(self):
        for b in ({"level": -5}, {"in_ch": 0}, {"secs": 99}, {"device": "nope"}):
            with self.assertRaises(ValueError): self.m.configure(b)
        with self.assertRaises(ValueError): self.m.set_cal({"name": "x", "text": "hello"})
    def test_live(self):
        self.m.live({"on": True, "noise": "left"}); d = self.m.live_data(); json.dumps(d, allow_nan=False); self.assertTrue(d["on"])
        self.m.spl({"reading": 75}); self.assertAlmostEqual(self.m.live_data()["c"], 75, delta=.2); self.m.spl({}); self.m.live({}); self.assertFalse(self.m.live_data()["on"])
    def test_eq_is_taken_out(self):
        self.app.label({"serials": ["A"], "name": "left"}); self.app.label({"serials": ["B"], "name": "Right"})
        plain = self.app.sweep(self.ids[0]); self.assertEqual((plain["side"], plain["eqOn"], plain["guess"]), ("left", False, False)); self.assertEqual(max(map(abs, plain["then"])), 0)
        s = self.app.speakers["A"]; old = s.eq(); on = {**old, "boost": [-6.0, 2.0] + [0.0] * 8, "enabled": [True, True] + [False] * 8}; s.set_eq(on)
        try:
            want = server.eq_curve(on); self.assertLess(want.min(), -5.5); i = self.take("left")[0]; s.set_eq(old)      # changed afterwards: the measurement keeps its own
            r = self.app.sweep(i); self.assertTrue(r["eqOn"]); self.assertFalse(r["guess"]); np.testing.assert_allclose(r["then"], want, atol=.01)
            m = self.m.store.get(i); [x.pop("eqSet") for x in m["snap"].values()]; s.set_eq(on)                          # like one from before this was saved
            r = self.app.sweep(i); self.assertTrue(r["guess"]); s.set_eq(old); np.testing.assert_allclose(self.app.sweep(i)["then"], want, atol=.01)
            avg = self.app.sweep(self.m.average({"ids": [i, self.ids[0]]})["id"]); self.assertTrue(avg["eqOn"]); self.assertIsNone(avg["then"])
            json.dumps(self.app.suggest(i), allow_nan=False)
        finally: s.set_eq(old)
    def test_auto_eq(self):
        R, G = server.rew.response, server.rew.GRID; db = sum(R("PARAMETRIC", f, q, g) for f, q, g in ((48, 5, 7), (70, 5, -8), (125, 3, 6), (180, 4, -5), (1000, 3, 5)))
        for lo, hi in ((45, 250), (45, 200), (500, 2000), (20, 20000)):
            r = server.rew.suggest(db, lo, hi); eq = sum(R("PARAMETRIC", b["frequency"], b["q"], b["boost"]) for b in r); k = (G >= lo) & (G <= hi); y = db - db[(G >= 250) & (G <= 2500)].mean()
            self.assertTrue(0 < len(r) <= 10 and all(lo <= b["frequency"] <= hi and .6 <= b["q"] <= 5 and -12 <= b["boost"] <= 12 for b in r), r)
            self.assertTrue(all(b["q"] <= 2 for b in r if b["boost"] > 0)); self.assertLess(np.std((y + eq)[k]), np.std(y[k]) / 2, (lo, hi))
            far = (G < lo / 2) | (G > hi * 2); self.assertLess(np.abs(eq[far]).max(initial=0), 1)                       # leaves the rest alone
        self.assertEqual(server.rew.suggest(db * 0), [])
        self.assertTrue(all(b["boost"] <= 3 for b in server.rew.suggest(R("PARAMETRIC", 9000, 2, -10), 7000, 20000)))        # treble is boosted less
class Practice(unittest.TestCase):
    def test_simulated_measurements(self):
        """AutoEq in practice mode really evens out the pretend room, and the next measurement shows it."""
        with tempfile.TemporaryDirectory() as tmp:
            sims = [start("A"), start("B")]; app = server.App(pathlib.Path(tmp), [("127.0.0.1", s[1]) for s in sims])
            try:
                app.practice(); got = [s for s in app.measure.store.list() if s["app"]]; self.assertEqual(sorted(s["name"] for s in got), ["Simulated Left", "Simulated Right"]); self.assertFalse(app.measure.job["running"])
                app.practice(); self.assertEqual(len([s for s in app.measure.store.list() if s["app"]]), 2)      # only the first time
                g, s = server.rew.GRID, app.side("left"); k = (g > 45) & (g < 250); i = next(x["id"] for x in got if x["name"].endswith("Left")); before = np.array(app.sweep(i)["db"]); self.assertGreater(np.std(before[k]), 3)
                eq = s.eq(); r = app.suggest(i)
                for n, b in enumerate(r): eq["type"][n] = "PARAMETRIC"; eq["enabled"][n] = True; eq["frequency"][n], eq["q"][n], eq["boost"][n] = b["frequency"], b["q"], b["boost"]
                s.set_eq(eq); time.sleep(1.1); app.measure.simulate("After"); m = app.sweep(next(x["id"] for x in app.measure.store.list() if x["name"] == "After Left")); after = np.array(m["db"])
                self.assertLess(np.std(after[k]), np.std(before[k]) / 2); np.testing.assert_allclose((after - np.array(m["then"]))[k], before[k], atol=.8)      # taking the EQ out again gives the first one back
                s.set("audio/out/mute", True); time.sleep(1.1); app.measure.simulate("Muted"); self.assertNotIn("Muted Left", [x["name"] for x in app.measure.store.list()])
            finally:
                for x in app.speakers.values(): x.close()
                for x in sims: x[0].shutdown(); x[0].server_close()
if __name__ == "__main__": unittest.main()
