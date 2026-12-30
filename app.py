"""KH 80 Control as a Windows app: its own window, no browser or console."""
import argparse, ctypes, os, pathlib, sys, threading
import webview
from server import App, serve
from themes import THEMES

TITLE = "KH 80 Control"
u32, k32 = ctypes.windll.user32, ctypes.WinDLL("kernel32", use_last_error=True)
u32.FindWindowW.restype = ctypes.c_void_p

def data_folder():
    beside = pathlib.Path(sys.executable if getattr(sys, "frozen", False) else __file__).parent / "data"
    return beside if beside.is_dir() else pathlib.Path(os.environ["LOCALAPPDATA"]) / "KH80 Control"

def tint(window, theme):
    """Colours the normal Windows title bar to match the app. Windows 10 ignores the colours but keeps light or dark."""
    light = theme == "white"; bar = "#DFE3EA" if light else THEMES[theme][1]
    rgb = lambda h: int(h[5:7] + h[3:5] + h[1:3], 16)
    try: hwnd = ctypes.c_void_p(window.native.Handle.ToInt64())
    except Exception: return
    for attr, value in ((20, 0 if light else 1), (35, rgb(bar)), (36, rgb("#14161C" if light else "#FFFFFF"))):
        x = ctypes.c_int(value); ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(x), 4)

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--practice", action="store_true"); ap.add_argument("--data"); ap.add_argument("--port", type=int, default=0)
    a = ap.parse_args(); title = TITLE + (" (practice)" if a.practice else ""); sim = ()
    lock = k32.CreateMutexW(None, False, title)      # speakers take one connection each, so only one copy may run
    if ctypes.get_last_error() == 183:
        h = u32.FindWindowW(None, title)
        if h: u32.ShowWindow(ctypes.c_void_p(h), 9); u32.SetForegroundWindow(ctypes.c_void_p(h))
        return
    data = pathlib.Path(a.data) if a.data else data_folder()
    if a.practice:
        from simulator import start
        sim = [("127.0.0.1", start(f"SIM{i}", .06)[1]) for i in (1, 2)]; data = data / "practice"
    data.mkdir(parents=True, exist_ok=True)
    app = App(data, sim)
    if a.practice: app.practice()
    app.link.resume(); srv = serve(app, a.port)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    webview.settings["ALLOW_DOWNLOADS"] = True      # for exporting measurements
    w = webview.create_window(title, f"http://127.0.0.1:{srv.server_port}/", width=1320, height=900, min_size=(860, 620), background_color=THEMES[app.store["theme"]][1])
    w.events.shown += lambda: tint(w, app.store["theme"])
    app.on_theme = lambda name: tint(w, name)
    webview.start(private_mode=False, storage_path=str(data / "view"))     # keeps the compiled 3D scene, so later starts are instant
    app.link.close(); app.measure.close()
    for s in app.speakers.values(): s.close()

if __name__ == "__main__":
    try: main()
    except Exception as e:
        u32.MessageBoxW(None, f"KH 80 Control couldn't start.\n\n{type(e).__name__}: {e}\n\nIf this mentions WebView2, install Microsoft Edge WebView2 Runtime.", TITLE, 0x10); raise
