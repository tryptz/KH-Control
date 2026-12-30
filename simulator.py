"""A pretend KH 80, for testing without touching real speakers."""
import json, random, socketserver, threading, time
def start(serial, wait=0):          # wait: seconds per message. A real KH 80 takes about .06
    n = 10
    st = {"audio": {"in": {"gain": 0.0, "phase_invert": False}, "out": {"level": 100.0, "mute": False, "dimm": 0.0, "delay": 0, "phase_correction": True, "limiter_mode": 1,
          "equalizer": {"enabled": [False] * n, "type": ["PARAMETRIC"] * 8 + ["LOSHELF", "HISHELF"], "frequency": [50., 85., 240., 700., 2000., 4000., 10000., 20000., 100., 21000.],
                        "q": [6., 4., 1.1, 1.7, 1.1, 1.3, 1., .7, .707, .707], "gain": [0.] * n, "boost": [0.] * n}}},
          "m": {"audio": -40.0}, "ui": {"logo": {"brightness": 100}},
          "device": {"identity": {"vendor": "Simulated", "product": "KH 80", "serial": serial, "version": "sim"}, "name": "Simulated KH 80",
                     "temperature": 318, "save_settings": False, "standby": {"enabled": True, "auto_standby_time": 90, "level": -76}}}
    log = []
    class H(socketserver.StreamRequestHandler):
        count = 0
        def handle(self):
            for line in self.rfile:
                time.sleep(wait); H.count += 1; msg = json.loads(line)
                def walk(m, node, path):
                    if isinstance(m, dict): return {k: walk(x, node[k], path + [k]) if isinstance(x, dict) else one(x, node, path + [k]) for k, x in m.items()}
                def one(x, node, path):
                    if x is not None: node[path[-1]] = x; log.append(("/".join(path), x))
                    elif path == ["m", "audio"]: return -40.0 + random.random() * 12
                    return node[path[-1]]
                writing = "null" not in line.decode()
                try: v = {"osc": {"error": [413, {"desc": "request too long"}]}} if len(line) > 200 and not writing else walk(msg, st, [])
                except KeyError: v = {"osc": {"error": [404]}}
                self.wfile.write((json.dumps(v) + "\r\n").encode())
    class S(socketserver.ThreadingTCPServer): daemon_threads = True
    srv = S(("127.0.0.1", 0), H); srv.asked = H; threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1], st, log
