import urllib.request, json, os, time
BASE = os.environ.get("DASH_URL", "http://127.0.0.1:5000")
PW = os.environ.get("DASH_PASS") or open(os.path.expanduser("~/.dash_pass")).read().strip()
SP = "▁▂▃▄▅▆▇█"
def get(p):
    r = urllib.request.Request(BASE + p, headers={"X-Pass": PW})
    return json.loads(urllib.request.urlopen(r, timeout=5).read())
def bar(p, w=30):
    n = int(max(0, min(100, p)) / 100 * w)
    return "[" + "#" * n + "-" * (w - n) + "]"
def spark(v, w=40):
    return "".join(SP[min(7, int(x / 100 * 8))] for x in v[-w:])
try:
    while True:
        try:
            s = get("/api/stats"); h = get("/api/history?range=1h")
            print("\033[H\033[J SLH DASH   (Ctrl+C to exit)\n")
            print(f" CPU  {bar(s['cpu'])} {s['cpu']:.0f}%")
            print(f" RAM  {bar(s['ram_percent'])} {s['ram_used']}/{s['ram_total']}MB")
            print(f" DISK {bar(s['disk_percent'])} {s['disk_used']}/{s['disk_total']}GB")
            print(f" BAT {s['battery']}   TEMP {s['temp']}   UP {s['uptime']}\n")
            print(" CPU 1h", spark(h["cpu"]))
            print(" RAM 1h", spark(h["ram"]))
        except Exception as e:
            print("\033[H\033[J error:", e)
        time.sleep(2)
except KeyboardInterrupt:
    pass
