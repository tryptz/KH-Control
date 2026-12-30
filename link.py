"""Phone link: lets the Android app use the speakers through this PC, over the home network.

Off until it is switched on in Settings. A phone is added once with a 6-digit code. After that every request is
signed with a key only that phone and this PC know, so nobody else on the network can control anything. The key itself
is never sent: both sides work it out (Diffie-Hellman, RFC 3526 group 14). Requests are signed, not hidden: someone on
the same Wi-Fi could see that the volume changed, but couldn't change it."""
import collections, hashlib, hmac, http.client, io, ipaddress, json, os, secrets, socket, threading, time
from http.server import ThreadingHTTPServer

PORT = 48980               # TCP for the link, UDP so that phones can find it
CODE_SECS, TRIES, MAX_PHONES, WINDOW = 300, 5, 10, 5_000_000
ASK = b"KH Control: who is there?"
P = int(
    "FFFFFFFFFFFFFFFFC90FDAA22168C234C4C6628B80DC1CD129024E088A67CC74020BBEA63B139B22514A08798E3404DDEF9519B3CD3A431B302B0A6DF25F1437"
    "4FE1356D6D51C245E485B576625E7EC6F44C42E9A637ED6B0BFF5CB6F406B7EDEE386BFB5A899FA5AE9F24117C4B1FE649286651ECE45B3DC2007CB8A163BF05"
    "98DA48361C55D39A69163FA8FD24CF5F83655D23DCA3AD961C62F356208552BB9ED529077096966D670C354E4ABC9804F1746C08CA18217C32905E462E36CE3B"
    "E39E772C180E86039B2783A2EC07A28FB5C55DF06F4C52C9DE2BCBF6955817183995497CEA956AE515D2261898FA051015728E5A8AACAA68FFFFFFFFFFFFFFFF", 16)

def mac(key, *parts): return hmac.new(key, "|".join(map(str, parts)).encode(), hashlib.sha256).hexdigest()
def digest(b): return hashlib.sha256(b).hexdigest()
def half():
    x = secrets.randbits(256); return x, pow(2, x, P)
def shared(x, other):
    y = int(str(other), 16)
    if not 1 < y < P - 1: raise ValueError("The phone and the PC couldn't agree on a key")
    return hashlib.sha256(pow(y, x, P).to_bytes(256, "big")).digest()
def same(a, b): return hmac.compare_digest(str(a).encode(), str(b).encode())
def name_of(s, other): return "".join(c for c in str(s) if c.isprintable())[:40].strip() or other

# ------------------------------------------------------------------ on the PC
class Link:
    def __init__(self, app, port=PORT):
        self.app, self.port, self.srv, self.udp, self.answering, self.lock = app, port, None, None, None, threading.RLock()
        self.session, self.last, self.recent, self.error, self.code, self.pending = secrets.token_hex(8), {}, {}, "", None, {}
    def state(self):
        c = self.code if self.code and time.time() < self.code["until"] else None
        return {"on": bool(self.srv), "error": self.error, "name": socket.gethostname(), "code": c and c["code"], "phones": [{"id": i, "name": p["name"], "seen": time.time() - self.last.get("t" + i, 0) < 15} for i, p in self.app.store["phones"].items()]}
    def change(self, b):
        """From this PC's own page only."""
        if "on" in b: self.app.store["link"] = b["on"] is True; self.app.persist(); self.resume()
        if b.get("add"):
            if not self.srv: raise ValueError("Switch the phone link on first")
            if len(self.app.store["phones"]) >= MAX_PHONES: raise ValueError(f"Remove a phone first. {MAX_PHONES} is the most.")
            self.code = {"code": f"{secrets.randbelow(10 ** 6):06d}", "until": time.time() + CODE_SECS, "tries": 0}
        if b.get("remove"): self.app.store["phones"].pop(b["remove"], None); self.app.persist()
        return self.state()
    def resume(self):
        self.close(); self.error = ""
        if not self.app.store["link"]: return
        try:
            self.srv = Server(("0.0.0.0", self.port), handler(self)); threading.Thread(target=self.srv.serve_forever, daemon=True).start()
            self.udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); self.udp.bind(("0.0.0.0", self.port)); self.udp.settimeout(.3)
            self.answering = threading.Thread(target=self._answer, args=(self.udp,), daemon=True); self.answering.start()
        except OSError as e: self.close(); self.error = f"Another program is using the phone link's port. Close other copies of KH Control, then switch it off and on. ({e})"
    def close(self):
        s, u, self.srv, self.udp, self.code = self.srv, self.udp, None, None, None
        if u:
            if self.answering: self.answering.join(2); self.answering = None      # it must have let go of the port first
            u.close()
        if s: s.shutdown(); s.server_close()
    def _answer(self, udp):
        while self.udp is udp:
            try: data, a = udp.recvfrom(200)
            except (ConnectionError, TimeoutError): continue      # Windows reports a phone that has gone away like this
            except OSError: return
            if data == ASK and near(a[0]):
                try: udp.sendto(json.dumps({"kh": 1, "name": socket.gethostname(), "port": self.srv.server_port}).encode(), a)
                except (OSError, AttributeError): pass
    def pair(self, b):
        """Two steps: swap halves of a key, then the phone proves it was given the code."""
        with self.lock:
            c = self.code
            if not c or time.time() > c["until"]: raise ValueError("That code has run out. Press Add a phone on the PC for a new one.")
            if "half" in b:
                x, mine = half(); t = secrets.token_hex(8); self.pending = {**dict(list(self.pending.items())[-4:]), t: shared(x, b["half"])}
                return {"half": f"{mine:x}", "step": t}
            k = self.pending.pop(b.get("step"), None)
            if not k: raise ValueError("Start again")
            if not same(b.get("proof"), mac(k, "phone", c["code"])):
                c["tries"] += 1
                if c["tries"] >= TRIES: self.code = None
                raise ValueError("Wrong code" if self.code else "Wrong code too many times. Press Add a phone on the PC for a new one.")
            i = secrets.token_hex(8); self.code = None; self.pending = {}
            self.app.store["phones"][i] = {"name": name_of(b.get("name"), "Phone"), "key": mac(k, "key", c["code"])}; self.app.persist()
            return {"id": i, "proof": mac(k, "pc", c["code"]), "name": socket.gethostname()}
    def check(self, h, method, path, body):
        """The phone's key if this request is really from it and is not a repeat, else None and what the phone should use."""
        i = h.get("X-Phone", ""); p = self.app.store["phones"].get(i)
        if not p: return None, {"gone": True}
        key = bytes.fromhex(p["key"])
        try: n = int(h.get("X-Count", ""))
        except ValueError: return None, {}
        if not same(h.get("X-Sign", ""), mac(key, h.get("X-Session", ""), n, method, path, digest(body))): return None, {"gone": True}
        with self.lock:
            top, seen = self.last.get(i, 0), self.recent.setdefault(i, collections.deque(maxlen=2000))
            if h.get("X-Session") != self.session or n in seen or n <= top - WINDOW or len(seen) == 2000 and n <= seen[0]: return None, {"session": self.session, "count": top}
            seen.append(n); self.last[i] = max(top, n); self.last["t" + i] = time.time()
        return key, {}

def near(ip):
    a = ipaddress.ip_address(ip); return a.is_private or a.is_link_local or a.is_loopback

class Server(ThreadingHTTPServer): daemon_threads = True; allow_reuse_address = os.name != "nt"      # on Windows it would let two programs share the port

def handler(link):
    from server import Handler
    class H(Handler):
        """The same requests as the PC's own page, but only when signed by a phone that was added. Pages aren't served."""
        app, timeout, key = link.app, 20, None
        def allowed(self, api=True): return self.key is not None
        def reply(self, code, body, kind="application/json"):
            body = body if isinstance(body, bytes) else json.dumps(body).encode(); self.send_response(code)
            for k, v in (("Content-Type", kind), ("Content-Length", len(body)), ("X-Sign", mac(self.key, "reply", self.headers.get("X-Count"), code, digest(body)) if self.key else "")): self.send_header(k, str(v))
            self.end_headers(); self.wfile.write(body)
        def go(self, method):
            self.key = None
            if not near(self.client_address[0]): return self.reply(403, {"error": "Only from the home network"})
            try: n = int(self.headers.get("Content-Length") or 0)
            except ValueError: n = -1
            if not 0 <= n <= 400_000: self.close_connection = True; return self.reply(413, {"error": "Too long"})
            body = self.rfile.read(n) if n else b""
            if method == "POST" and self.path == "/pair":
                def pair():
                    b = json.loads(body)
                    if not isinstance(b, dict): raise ValueError("Bad request")
                    return link.pair(b)
                return self.run(pair)
            key, hint = link.check(self.headers, method, self.path, body)
            if not key: return self.reply(401, {"error": "This phone isn't connected", **hint})
            self.key = key
            if not self.path.startswith("/api/") or self.path.startswith(("/api/link", "/api/pc")): return self.reply(404, {"error": "Not found"})      # phones can't add phones
            self.rfile = io.BytesIO(body); self.close_connection = True; (super().do_POST if method == "POST" else super().do_GET)()
        def do_GET(self): self.go("GET")
        def do_POST(self): self.go("POST")
    return H

# ------------------------------------------------------------------ on the phone
def find(wait=1.2, port=PORT, to=("255.255.255.255",)):
    """PCs on this network with the phone link switched on."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1); s.settimeout(.25); out, end, sent = {}, time.time() + wait, 0
    try:
        while time.time() < end:
            if time.time() - sent > .5:
                sent = time.time()
                for a in to:
                    try: s.sendto(ASK, (a, port))
                    except OSError: pass
            try: data, a = s.recvfrom(500)
            except OSError: continue
            try: j = json.loads(data); out[a[0]] = {"host": a[0], "port": int(j["port"]), "name": name_of(j["name"], "PC")}
            except (ValueError, KeyError, TypeError): continue
    finally: s.close()
    return list(out.values())

class Remote:
    """The phone's side. Answers like the local server, but from the PC."""
    def __init__(self, app, find=find): self.app, self.find, self.on, self.session, self.lock, self.n = app, find, False, "", threading.Lock(), 0
    @property
    def pc(self): return self.app.store.get("pc")
    def state(self): return {"on": self.on, "name": self.pc and self.pc["name"]}
    def _ask(self, host, port, method, path, body, head={}, wait=40):
        c = http.client.HTTPConnection(host, port, timeout=2.5)
        try:
            c.connect(); c.sock.settimeout(wait); c.request(method, path, body, {"Content-Type": "application/json", **head}); r = c.getresponse(); return r.status, r.read(), r.headers.get("X-Sign", "")
        finally: c.close()
    def send(self, method, path, body=b"", wait=40):
        """Returns (status, body) from the PC."""
        pc = self.pc; key = bytes.fromhex(pc["key"]); lost = 502, json.dumps({"error": f"{pc['name']} isn't answering. Is KH Control open there, and is the phone on the same network?", "lost": True}).encode()
        for again in (True, False):
            with self.lock: self.n = n = max(self.n + 1, time.time_ns() // 1000); session = self.session
            try: code, out, sign = self._ask(pc["host"], pc["port"], method, path, body or None, {"X-Phone": pc["id"], "X-Session": session, "X-Count": str(n), "X-Sign": mac(key, session, n, method, path, digest(body))}, wait)
            except (OSError, http.client.HTTPException): return lost
            if code != 401: return (code, out) if same(sign, mac(key, "reply", n, code, digest(out))) else lost
            try: h = json.loads(out)
            except ValueError: return lost
            if h.get("gone") or not again: return 401, json.dumps({"error": f"{pc['name']} doesn't know this phone any more. Add it again.", "lost": True}).encode()
            with self.lock: self.session = str(h.get("session", "")); self.n = max(self.n, int(h.get("count", 0)))
    def reach(self):
        """Uses the PC if it was added before and is there. Its address may have changed since."""
        self.on = False; pc = self.pc
        if not pc: return False
        def there(): return self.send("GET", "/api/ping", wait=3)[0] == 200
        self.on = there()
        if not self.on:
            for f in self.find():
                if (f["host"], f["port"]) == (pc["host"], pc["port"]): continue
                old = pc["host"], pc["port"]; pc.update(host=f["host"], port=f["port"])
                if there(): self.on = True; self.app.persist(); break
                pc.update(host=old[0], port=old[1])
        return self.on
    def change(self, b):
        if b.get("find"): return {**self.state(), "found": self.find()}
        if b.get("leave"):
            self.on = False
            if b.get("forget"): self.app.store["pc"] = None; self.app.persist()
            return self.state()
        if b.get("reach"): self.reach(); return self.state()
        if "code" in b: return self.pair(b)
        raise ValueError("Bad request")
    def pair(self, b):
        try: host, port = str(ipaddress.IPv4Address(str(b.get("host", "")).strip())), int(b.get("port") or PORT)
        except ValueError: raise ValueError("That isn't an address like 192.168.1.20") from None
        if not near(host): raise ValueError("Only a PC on the home network can be used")
        code = "".join(x for x in str(b["code"]) if x.isdigit())
        if len(code) != 6: raise ValueError("The code has 6 digits")
        def ask(m):
            try: s, out, _ = self._ask(host, port, "POST", "/pair", json.dumps(m).encode(), wait=10); j = json.loads(out)
            except (OSError, ValueError, http.client.HTTPException): raise ValueError("The PC isn't answering. Check that the phone link is on, and that Windows allows KH Control through its firewall.") from None
            if s != 200: raise ValueError(str(j.get("error", "The PC refused")))
            return j
        x, mine = half(); r = ask({"half": f"{mine:x}"}); k = shared(x, r["half"]); r = ask({"step": r["step"], "proof": mac(k, "phone", code), "name": b.get("name")})
        if not same(r.get("proof"), mac(k, "pc", code)): raise ValueError("That wasn't the right PC")
        self.app.store["pc"] = {"host": host, "port": port, "name": name_of(r["name"], "PC"), "id": str(r["id"]), "key": mac(k, "key", code)}; self.app.persist(); self.session = ""
        self.on = self.send("GET", "/api/ping", wait=5)[0] == 200; return self.state()
