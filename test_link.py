"""The phone link, with a pretend phone and pretend speakers. Run: python -m unittest test_link"""
import json, pathlib, tempfile, threading, time, unittest, http.client
import link, server
from simulator import start
class T(unittest.TestCase):
    def setUp(self):
        self.tmp = [tempfile.TemporaryDirectory(), tempfile.TemporaryDirectory()]; self.sim = start("A")
        self.pc = server.App(pathlib.Path(self.tmp[0].name), [("127.0.0.1", self.sim[1])]); self.pc.scan(); self.pc.link.port = 0
        self.phone = server.App(pathlib.Path(self.tmp[1].name)); self.r = link.Remote(self.phone, lambda: self.found); self.found = []
    def tearDown(self):
        self.pc.link.close()
        for s in self.pc.speakers.values(): s.close()
        self.sim[0].shutdown(); self.sim[0].server_close(); [t.cleanup() for t in self.tmp]
    def on(self): self.pc.link.change({"on": True}); self.assertEqual(self.pc.link.error, ""); return self.pc.link.srv.server_port
    def add(self):
        port = self.on(); code = self.pc.link.change({"add": True})["code"]; self.r.change({"host": "127.0.0.1", "port": port, "code": code, "name": "My phone"}); return port
    def raw(self, method, path, body=b"", head={}):
        c = http.client.HTTPConnection("127.0.0.1", self.pc.link.srv.server_port, timeout=5); c.request(method, path, body or None, head); r = c.getresponse(); return r.status, json.loads(r.read())
    def head(self, method, path, body=b"", n=None, key=None):
        p = self.phone.store["pc"]; n = n or time.time_ns() // 1000 + 10; s = self.pc.link.session
        return {"X-Phone": p["id"], "X-Session": s, "X-Count": str(n), "X-Sign": link.mac(key or bytes.fromhex(p["key"]), s, n, method, path, link.digest(body))}
    def test_off_at_first(self): self.pc.link.resume(); self.assertFalse(self.pc.link.state()["on"]); self.assertIsNone(self.pc.link.srv)
    def test_phone_controls_speaker(self):
        self.add(); self.assertTrue(self.r.on); self.assertEqual([p["name"] for p in self.pc.link.state()["phones"]], ["My phone"])
        self.assertEqual(json.loads(self.r.send("GET", "/api/state")[1])["speakers"][0]["serial"], "A")
        self.assertEqual(self.r.send("POST", "/api/set", b'{"serials":["A"],"path":"audio/out/dimm","value":-20}')[0], 200); self.assertEqual(self.sim[2]["audio"]["out"]["dimm"], -20)
        self.assertEqual(self.r.send("POST", "/api/set", b'{"serials":["A"],"path":"audio/out/dimm","value":5}')[0], 400)      # the PC's limits still hold
    def test_through_the_phones_own_page(self):
        self.add(); H = type("P", (server.Handler,), {"app": self.phone, "remote": self.r}); srv = server.ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
        def req(path, body=None):
            c = http.client.HTTPConnection("127.0.0.1", srv.server_port); c.request("POST" if body else "GET", path, body, {"X-Token": server.TOKEN}); r = c.getresponse(); return r.status, json.loads(r.read())
        try:
            self.assertEqual(req("/api/state")[1]["speakers"][0]["serial"], "A"); self.assertEqual(req("/api/link")[0], 404); self.assertEqual(req("/api/pc")[1], {"on": True, "name": link.socket.gethostname()})
            self.assertEqual(req("/api/pc", '{"leave":true}')[1]["on"], False); self.assertEqual(req("/api/state")[1]["speakers"], [])
        finally: srv.shutdown(); srv.server_close()
    def test_strangers_are_refused(self):
        port = self.on(); self.assertEqual(self.raw("GET", "/api/state")[0], 401); self.assertEqual(self.raw("GET", "/")[0], 401); self.assertEqual(self.raw("POST", "/pair", b'{"half":"5"}')[0], 400)      # no code shown, so nobody can join
        self.pc.link.change({"add": True}); self.assertEqual(self.raw("POST", "/pair", b'{"half":"1"}')[0], 400); self.assertEqual(self.raw("POST", "/pair", b'[]')[0], 400); self.pc.link.close(); self.add()
        b = b'{"serials":["A"],"path":"audio/out/dimm","value":-30}'; log = len(self.sim[3])
        self.assertEqual(self.raw("POST", "/api/set", b, self.head("POST", "/api/set", b, key=b"x" * 32))[0], 401)      # wrong key
        self.assertEqual(self.raw("POST", "/api/set", b.replace(b"-30", b"-01"), self.head("POST", "/api/set", b))[0], 401)      # changed on the way
        self.assertEqual(len(self.sim[3]), log); h = self.head("POST", "/api/set", b); self.assertEqual(self.raw("POST", "/api/set", b, h)[0], 200); self.assertEqual(self.raw("POST", "/api/set", b, h)[0], 401)      # sent twice
        self.assertEqual(self.raw("GET", "/api/link", head=self.head("GET", "/api/link", n=time.time_ns()))[0], 404)      # a phone can't add phones
        self.assertNotIn(self.phone.store["pc"]["key"], json.dumps(self.pc.link.state()) + json.dumps(self.pc.state()))
    def test_codes(self):
        port = self.on(); code = self.pc.link.change({"add": True})["code"]; bad = f"{(int(code) + 1) % 10 ** 6:06d}"; go = lambda c: self.r.change({"host": "127.0.0.1", "port": port, "code": c, "name": "x"})
        for _ in range(link.TRIES):
            with self.assertRaises(ValueError): go(bad)
        with self.assertRaises(ValueError): go(code)      # used up by guessing
        code = self.pc.link.change({"add": True})["code"]; self.pc.link.code["until"] = 0
        with self.assertRaises(ValueError): go(code)
        code = self.pc.link.change({"add": True})["code"]; go(code)
        with self.assertRaises(ValueError): go(code)      # works once
        with self.assertRaises(ValueError): self.r.change({"host": "8.8.8.8", "code": "123456"})
    def test_restart_move_and_remove(self):
        port = self.add(); self.r.n += 10 ** 9; self.assertEqual(self.r.send("GET", "/api/state")[0], 200)
        self.pc.link.resume(); new = self.pc.link.srv.server_port; self.pc.link.session = "other"; self.pc.link.recent.clear(); self.found = [{"host": "127.0.0.1", "port": new, "name": "x"}]
        self.assertTrue(self.r.reach()); self.assertEqual(self.phone.store["pc"]["port"], new); again = link.Remote(self.phone, lambda: []); self.assertTrue(again.reach())      # the phone app was reopened
        self.pc.link.change({"remove": self.phone.store["pc"]["id"]}); self.assertEqual(self.r.send("GET", "/api/state")[0], 401); self.pc.link.close(); self.found = []; self.assertEqual(self.r.send("GET", "/api/state")[0], 502); self.assertFalse(self.r.reach())
    def test_off_and_on_again(self):
        self.pc.link.port = self.add(); self.pc.link.change({"on": False}); self.assertEqual(self.r.send("GET", "/api/ping")[0], 502)
        for _ in range(3): self.on(); self.assertTrue(self.r.reach()); self.pc.link.change({"on": False})
    def test_many_at_once(self):
        self.add(); out = []; ts = [threading.Thread(target=lambda: out.append(self.r.send("GET", "/api/ping")[0])) for _ in range(30)]; [t.start() for t in ts]; [t.join() for t in ts]; self.assertEqual(out, [200] * 30)
    def test_find(self):
        port = self.on(); got = link.find(.6, self.pc.link.udp.getsockname()[1], ("127.0.0.1",)); self.assertEqual([(g["host"], g["port"]) for g in got], [("127.0.0.1", port)])
if __name__ == "__main__": unittest.main()
