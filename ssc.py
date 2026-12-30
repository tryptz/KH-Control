"""Speaker link: finds Neumann KH speakers and talks SSC (JSON over TCP port 45, IPv6)."""
import json, math, re, socket, struct, subprocess, threading, time
from concurrent.futures import ThreadPoolExecutor

PORT = 45
EQ_FIELDS = ("type", "q", "frequency", "gain", "boost", "enabled")
EQ_PATHS = tuple("audio/out/equalizer/" + k for k in EQ_FIELDS)
EQ_TYPES = ("PARAMETRIC", "LOSHELF", "HISHELF", "LOWPASS", "HIGHPASS", "BANDPASS", "NOTCH", "ALLPASS", "HI6DB", "LO6DB")
# Everything the dashboard may write. Limits are the speaker's own. Firmware and access controls are left out on purpose.
WRITABLE = {
    "audio/out/dimm": (float, -120, 0), "audio/out/level": (float, 0, 120), "audio/out/mute": bool,
    "audio/out/delay": (int, 0, 3360), "audio/out/phase_correction": bool,
    "audio/in/gain": (float, -15, 0), "audio/in/phase_invert": bool,
    "ui/logo/brightness": (int, 0, 100),
    "device/standby/enabled": bool, "device/standby/auto_standby_time": (int, 0, 240), "device/standby/level": (int, -93, -63),
}
MAX_BOOST, MAX_GAIN = 15.0, 3.0      # dB per band. The speaker itself takes up to +24 for both.
MAX_ASK = 160          # bytes. A KH 80 takes 40 to 140 ms per message and refuses ones much longer than this.
METER = ("m/audio", "device/temperature")

class SSCError(Exception): pass

def nest(path, v):
    for k in reversed(path.split("/")): v = {k: v}
    return v

def leaf(r, path):
    for k in path.split("/"): r = r[k]
    return r

def grouped(paths):
    """Packs many questions into as few messages as fit, because each message costs the same however much it asks."""
    out, now = [], None
    for p in paths:
        t = json.loads(json.dumps(now[1])) if now else {}; d = t; *a, z = p.split("/")
        for k in a: d = d.setdefault(k, {})
        d[z] = None
        if now and len(json.dumps(t, separators=(",", ":"))) > MAX_ASK: out.append(now); t, now = nest(p, None), None
        now = ((now[0] if now else []) + [p], t)
    return out + [now]

def number(v, lo, hi, what):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or not lo <= v <= hi:
        raise ValueError(f"{what} must be a number from {lo} to {hi}")
    return v

def check(path, v, max_level):
    rule = WRITABLE.get(path)
    if rule is None: raise ValueError(f"{path} can't be changed from here")
    if rule is bool:
        if not isinstance(v, bool): raise ValueError(f"{path} must be on or off")
        return v
    kind, lo, hi = rule
    if path == "audio/out/level": hi = min(hi, max_level)
    return kind(number(v, lo, hi, path))

def check_eq(eq, n, trusted=False):
    if not isinstance(eq, dict) or set(eq) != set(EQ_FIELDS): raise ValueError("EQ data is incomplete")
    if any(not isinstance(eq[k], list) or len(eq[k]) != n for k in EQ_FIELDS): raise ValueError(f"EQ needs {n} bands")
    top, high = (24, 24) if trusted else (MAX_BOOST, MAX_GAIN)
    for i in range(n):
        if eq["type"][i] not in EQ_TYPES: raise ValueError("Unknown filter type")
        if not isinstance(eq["enabled"][i], bool): raise ValueError("Band on/off must be true or false")
        number(eq["q"][i], .1, 16, "Q"); number(eq["frequency"][i], 10, 24000, "Frequency")
        number(eq["gain"][i], -99, high, "Band gain"); number(eq["boost"][i], -99, top, "Boost")
    return {k: list(eq[k]) for k in EQ_FIELDS}

class Speaker:
    def __init__(self, host, port=PORT):
        self.host, self.port, self.sock, self.lock = host, port, None, threading.RLock()
        self.serial = self.info = None
        self.online = False
    def close(self):
        if self.sock:
            try: self.sock.close()
            except OSError: pass
        self.sock = None
    def _send(self, msg):
        with self.lock:
            try:
                if not self.sock: self.sock = socket.create_connection((self.host, self.port), 1.5); self.sock.settimeout(3); self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                self.sock.sendall((json.dumps(msg, separators=(",", ":")) + "\r\n").encode())
                buf = b""
                while not buf.endswith((b"\r\n", b"\n\n")):
                    part = self.sock.recv(65536)
                    if not part: raise ConnectionError("speaker closed the connection")
                    buf += part
                self.online = True
                return json.loads(buf.decode("utf-8", "replace"))
            except (OSError, ValueError) as e:
                self.close(); self.online = False
                raise SSCError(f"Speaker not responding ({e})") from e
    def _call(self, path, v):
        r = self._send(nest(path, v))
        try: return leaf(r, path)
        except (KeyError, TypeError): raise SSCError(f"The speaker refused {path}. If this keeps happening, set the switch on its back to NETWORK CONTROL. ({json.dumps(r)[:120]})")
    def get(self, path):
        with self.lock:
            try: return self._call(path, None)
            except SSCError:
                if self.online: raise
                return self._call(path, None)      # an idle connection may have been dropped; reading twice is harmless
    def read(self, paths):
        out = {}
        with self.lock:
            for names, tree in grouped(paths):
                try: r = self._send(tree)
                except SSCError: r = self._send(tree)      # an idle connection may have been dropped
                for p in names:
                    try: out[p] = leaf(r, p)
                    except (KeyError, TypeError): out[p] = self.get(p)      # ask alone, for a proper error if it is refused
        return out
    def set(self, path, v):
        """The speaker answers a write with the value it now holds, so the page shows the real one."""
        with self.lock:
            if not self.sock: self.get("device/name")
            return self._call(path, v)
    def _eq(self, r): return {k: r.pop(f"audio/out/equalizer/{k}") for k in EQ_FIELDS}
    def eq(self): return self._eq(self.read(EQ_PATHS))
    def set_eq(self, eq, checked=None):
        with self.lock:
            now = self.eq()
            if checked: eq = checked(now)
            for k in EQ_FIELDS:
                if now[k] != eq[k]: now[k] = self._call(f"audio/out/equalizer/{k}", eq[k])
            return now
    def identify(self):
        i = "device/identity/"; r = self.read((i + "serial", i + "product", i + "version", "device/name")); self.serial = r[i + "serial"]
        self.info = {"serial": self.serial, "product": r[i + "product"], "version": r[i + "version"], "name": r["device/name"]}
        try: self.info["limiter"] = self.get("audio/out/limiter_mode")
        except SSCError: self.info["limiter"] = None
        return self.info
    def settings(self):
        r = self.read((*WRITABLE, *EQ_PATHS)); return {"eq": self._eq(r), **r}
    def _meter(self, r): return {"input": r.pop("m/audio"), "tempC": round(r.pop("device/temperature") - 273)}
    def meter(self): return self._meter(self.read(METER))
    def everything(self):
        r = self.read((*WRITABLE, *EQ_PATHS, *METER)); m = self._meter(r); return {"settings": {"eq": self._eq(r), **r}, **m}

def _interfaces():
    out = subprocess.run(["netsh", "interface", "ipv6", "show", "interface"], capture_output=True, text=True,
                         stdin=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    for line in out.splitlines():
        m = re.match(r"\s*(\d+)\s+\d+\s+\d+\s+connected\s+(.+)", line)
        if m and "Loopback" not in m[2]: yield int(m[1])

def _announced(idx, wait=2.5):
    q = struct.pack(">6H", 0, 0, 1, 0, 0, 0) + b"\x04_ssc\x04_tcp\x05local\0" + struct.pack(">2H", 12, 0x8001)
    found, s = set(), socket.socket(socket.AF_INET6, socket.SOCK_DGRAM)
    try:
        s.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_MULTICAST_IF, idx); s.settimeout(.3)
        end = time.time() + wait; again = time.time() + 1
        s.sendto(q, ("ff02::fb", 5353, 0, idx))
        while time.time() < end:
            if again and time.time() > again: s.sendto(q, ("ff02::fb", 5353, 0, idx)); again = 0
            try: data, a = s.recvfrom(9000)
            except socket.timeout: continue
            if b"_ssc" in data: found.add(f"{a[0].split('%')[0]}%{idx}")
    except OSError: pass
    finally: s.close()
    return found

def discover():
    ids = list(_interfaces()) or [i for i, _ in socket.if_nameindex()]      # non-English Windows words the list differently
    if not ids: return []
    with ThreadPoolExecutor(len(ids)) as ex: return sorted(set().union(*ex.map(_announced, ids)))
