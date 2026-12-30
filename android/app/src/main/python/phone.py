"""KH 80 Control on Android: the same server as on Windows, with the phone's own network and audio."""
import json, pathlib, threading, time
import numpy as np
import link, server, ssc
from measure import Audio

class PhoneAudio(Audio):
    """Android plays and records (Sound.kt); everything else about measuring is shared."""
    def __init__(self, phone): super().__init__(); self.phone = phone
    def _go(self, fn):
        try: return fn()
        except Exception as e: raise ValueError(str(getattr(e, "getMessage", lambda: None)() or e)) from e
    def devices(self): return self._go(lambda: json.loads(self.phone.devices()))
    def run(self, cfg, fs, play, stop, progress):
        """Plays (frames x channels) and records one channel, lined up by Android's own clock."""
        p = self.phone; out = np.zeros((len(play), 2), "<f4"); out[:, :play.shape[1]] = play[:, :2]; end = threading.Event()
        def watch():
            while not end.wait(.1):
                progress(min(p.played(), len(play)))
                if stop.is_set(): p.stop()
        threading.Thread(target=watch, daemon=True).start()
        try: rec = self._go(lambda: bytes(p.run(cfg["in_id"], fs, out.tobytes(), cfg["in_ch"] - 1)))
        finally: end.set()
        return np.frombuffer(rec, "<f4").copy()
    def live_start(self, cfg, fs, noise):
        self.live_stop(); x = np.zeros((0, 2), "<f4")
        if noise is not None: x = np.zeros((len(noise), 2), "<f4"); x[:, cfg["noise_ch"] - 1] = noise
        self._go(lambda: self.phone.liveStart(cfg["in_id"], fs, x.tobytes(), cfg["in_ch"] - 1)); self.live = {"fs": fs, "t": time.time()}
    def live_stop(self):
        l, self.live = self.live, None
        if l: self.phone.liveStop()
    def live_data(self):
        l = self.live
        if not l: return None
        l["t"] = time.time(); n = self.phone.liveCount(); return np.frombuffer(bytes(self.phone.liveData()), "<f4").copy(), l["fs"], n

now = {}
def start(data, web, practice, phone):
    """Starts the server and returns its port. phone is Phone.kt."""
    stop(); data = pathlib.Path(data); server.HERE = pathlib.Path(web); sim = ()
    def find():
        ids = list(json.loads(phone.networks()))
        if not ids: return []
        ssc._interfaces = lambda: ids; return ssc.discover()
    server.discover = find
    if practice:
        from simulator import start as pretend
        now["sim"] = now.get("sim") or [("127.0.0.1", pretend(f"SIM{i}", .06)[1]) for i in (1, 2)]; sim = now["sim"]; data = data / "practice"
    app = server.App(data, sim)
    if practice: app.practice()
    if not practice:
        app.measure.audio = PhoneAudio(phone); ids = json.loads(phone.networks())
        if ids: app.store["hosts"] = [f"{h.split('%')[0]}%{ids[0]}" for h in app.store["hosts"]]      # the network's number can change between visits
    def theme(name): phone.theme("#DFE3EA" if name == "white" else server.THEMES[name][1], name == "white")
    app.on_theme = theme; theme(app.store["theme"])
    remote = None if practice else link.Remote(app)
    if remote: remote.reach()       # a PC that was added before comes first: it holds the speakers' only connection while its app is open
    server.Handler.remote = remote; srv = server.serve(app, 0); threading.Thread(target=srv.serve_forever, daemon=True).start(); now.update(app=app, srv=srv)
    return srv.server_port

def rest():
    """The app went to the background: silence, and free the speakers for the PC. They reconnect by themselves."""
    app = now.get("app")
    if app:
        app.measure.close()
        for s in list(app.speakers.values()): s.close()

def stop():
    rest(); srv = now.pop("srv", None); now.pop("app", None)
    if srv: srv.shutdown(); srv.server_close()
