#!/usr/bin/env python3
"""לוח בקרה מתקדם ל-Termux — Flask + psutil (עם fallbacks לאנדרואיד 15)."""
import os, subprocess, json, time
from flask import Flask, render_template_string, request, jsonify
import psutil
import helpers_android as _ha

app = Flask(__name__)
PASSWORD = os.environ.get("PANEL_PASS", "")
if not PASSWORD:
    raise SystemExit("PANEL_PASS לא מוגדר - הדשבורד מסרב לעלות בלי סיסמה")
PORT = int(os.environ.get("PORT", 5000))
HOME = os.path.expanduser("~")

# --- Android 15 / SELinux fallbacks (חוסך /proc/stat) ---
def safe_cpu_percent():
    try:
        return psutil.cpu_percent(interval=0.1)
    except (PermissionError, FileNotFoundError, OSError):
        pass
    try:
        with open("/proc/loadavg") as f:
            load1 = float(f.read().split()[0])
        ncpu = os.cpu_count() or 1
        return min(100.0, load1 / ncpu * 100.0)
    except Exception:
        return 0.0

def safe_uptime_seconds():
    try:
        return time.time() - psutil.boot_time()
    except Exception:
        try:
            with open("/proc/uptime") as f:
                return float(f.read().split()[0])
        except Exception:
            return 0.0

def safe_mem():
    try:
        return psutil.virtual_memory()
    except Exception:
        return None

HTML = r"""
<!DOCTYPE html>
<html lang="he" dir="rtl">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Termux Control Panel</title>
<style>
:root{--bg:#0d1117;--panel:#161b22;--border:#30363d;--text:#c9d1d9;--accent:#58a6ff;--green:#3fb950;--red:#f85149;--yellow:#d29922}
*{box-sizing:border-box}
body{margin:0;font-family:-apple-system,'Segoe UI',Roboto,sans-serif;background:var(--bg);color:var(--text);padding:16px}
h1{color:var(--accent);font-size:20px;margin:0 0 14px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:12px}
.card{background:var(--panel);border:1px solid var(--border);border-radius:8px;padding:14px}
.card h2{margin:0 0 10px;font-size:15px;color:var(--accent)}
.metric{display:flex;justify-content:space-between;margin:6px 0;font-size:13px}
.bar{height:8px;background:#21262d;border-radius:4px;overflow:hidden;margin-top:4px}
.bar>div{height:100%;background:var(--green);transition:width .3s}
.bar.warn>div{background:var(--yellow)}.bar.crit>div{background:var(--red)}
pre{background:#000;padding:10px;border-radius:6px;overflow:auto;font-size:12px;max-height:280px;margin:0;white-space:pre-wrap;word-break:break-all}
input,button{background:#21262d;border:1px solid var(--border);color:var(--text);border-radius:6px;padding:8px;font-size:13px;font-family:inherit}
button{cursor:pointer;background:var(--accent);color:#000;font-weight:bold}
button:hover{opacity:.9}
input{flex:1;min-width:0}
.row{display:flex;gap:8px}
table{width:100%;border-collapse:collapse;font-size:12px}
th,td{text-align:right;padding:6px;border-bottom:1px solid var(--border)}
th{color:var(--accent)}
.kill{background:var(--red);color:#fff;padding:2px 8px;font-size:11px;border:none;border-radius:4px}
ul{list-style:none;padding:0;margin:0;max-height:280px;overflow:auto}
li.file{padding:6px;border-bottom:1px solid var(--border);cursor:pointer;font-size:13px}
li.file:hover{background:#21262d}
</style>
</head>
<body>
<h1>🖥️ לוח בקרה Termux</h1>
<div class="grid">
  <div class="card">
    <h2>📊 משאבי מערכת</h2>
    <div class="metric"><span>CPU</span><span id="cpu">-</span></div>
    <div class="bar" id="cpu-bar"><div style="width:0%"></div></div>
    <div class="metric"><span>RAM</span><span id="ram">-</span></div>
    <div class="bar" id="ram-bar"><div style="width:0%"></div></div>
    <div class="metric"><span>דיסק</span><span id="disk">-</span></div>
    <div class="bar" id="disk-bar"><div style="width:0%"></div></div>
    <div class="metric"><span>סוללה</span><span id="battery">-</span></div>
    <div class="metric"><span>טמפרטורה</span><span id="temp">-</span></div>
    <div class="metric"><span>זמן פעילות</span><span id="uptime">-</span></div>
  </div>
  <div class="card">
    <h2>🌐 רשת</h2>
    <div id="network"></div>
  </div>
  <div class="card">
    <h2>⚡ הרצת פקודה</h2>
    <div class="row">
      <input id="cmd-input" placeholder="ls -la" onkeydown="if(event.key==='Enter')runCmd()">
      <button onclick="runCmd()">הרץ</button>
    </div>
    <pre id="cmd-output" style="margin-top:10px">// פלט יופיע כאן</pre>
  </div>
  <div class="card">
    <h2>📈 היסטוריה</h2>
    <div class="row" style="margin-bottom:8px">
      <button class="rng" data-r="1h" onclick="setRange('1h')">שעה</button>
      <button class="rng" data-r="6h" onclick="setRange('6h')">6 שעות</button>
      <button class="rng" data-r="24h" onclick="setRange('24h')">24 שעות</button>
    </div>
    <div style="position:relative;height:220px"><canvas id="hist-chart"></canvas></div>
  </div>
  <div class="card">
    <h2>🔄 תהליכים (Top 30)</h2>
    <div style="max-height:300px;overflow:auto">
      <table>
        <thead><tr><th>PID</th><th>שם</th><th>CPU</th><th>RAM</th><th></th></tr></thead>
        <tbody id="procs"></tbody>
      </table>
    </div>
  </div>
  <div class="card">
    <h2>📁 קבצים</h2>
    <div class="row" style="margin-bottom:8px">
      <input id="path" value="__HOME__" onkeydown="if(event.key==='Enter')loadFiles()">
      <button onclick="loadFiles()">עבור</button>
    </div>
    <ul id="files"></ul>
  </div>
  <div class="card">
    <h2>🎛️ שירותים</h2>
    <div class="row" style="flex-wrap:wrap;margin-bottom:8px">
      <button onclick="svc('sshd')">SSH</button>
      <button onclick="svc('nginx')">Nginx</button>
      <button onclick="svc('crond')">Cron</button>
      <button onclick="svc('postgresql')">PostgreSQL</button>
      <button onclick="svc('mariadb')">MariaDB</button>
    </div>
    <pre id="svc-output"></pre>
  </div>
</div>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js"></script>
<script>
async function update(){
  try{
    const d=await(await fetch('/api/stats')).json();
    setBar('cpu',d.cpu,d.cpu.toFixed(0)+'%');
    setBar('ram',d.ram_percent,`${d.ram_used}MB / ${d.ram_total}MB`);
    setBar('disk',d.disk_percent,`${d.disk_used}GB / ${d.disk_total}GB`);
    document.getElementById('battery').textContent=d.battery;
    document.getElementById('temp').textContent=d.temp;
    document.getElementById('uptime').textContent=d.uptime;
    document.getElementById('network').innerHTML=d.network.map(n=>`<div class="metric"><span>${n.iface}</span><span>${n.ip}</span></div>`).join('')||'<div class="metric">אין חיבור</div>';
  }catch(e){console.error(e)}
}
function setBar(id,pct,label){
  document.getElementById(id).textContent=label;
  const bar=document.getElementById(id+'-bar');
  bar.querySelector('div').style.width=Math.min(pct,100)+'%';
  bar.className='bar'+(pct>90?' crit':pct>70?' warn':'');
}
async function runCmd(){
  const cmd=document.getElementById('cmd-input').value.trim();
  if(!cmd)return;
  const out=document.getElementById('cmd-output');
  out.textContent='⏳ מריץ...';
  try{
    const d=await(await fetch('/api/cmd',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({cmd})})).json();
    out.textContent=d.output||'(אין פלט)';
  }catch(e){out.textContent='שגיאה: '+e}
}
async function loadProcs(){
  const d=await(await fetch('/api/processes')).json();
  document.getElementById('procs').innerHTML=d.procs.map(p=>
    `<tr><td>${p.pid}</td><td>${p.name}</td><td>${p.cpu.toFixed(1)}%</td><td>${(p.mem/1048576).toFixed(0)}MB</td><td><button class="kill" onclick="killProc(${p.pid})">✕</button></td></tr>`
  ).join('');
}
async function killProc(pid){
  if(!confirm('להרוג תהליך '+pid+'?'))return;
  await fetch('/api/kill',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({pid})});
  loadProcs();
}
async function loadFiles(){
  const p=document.getElementById('path').value;
  const d=await(await fetch('/api/files?path='+encodeURIComponent(p))).json();
  const items=(d.files||[]).map(f=>
    `<li class="file" onclick="${f.is_dir?`document.getElementById('path').value='${f.path.replace(/'/g,"\\'")}';loadFiles()`:`alert('${f.path.replace(/'/g,"\\'")}')`}">${f.is_dir?'📁':'📄'} ${f.name}</li>`
  ).join('');
  document.getElementById('files').innerHTML=items||'<li>(ריק)</li>';
}
async function svc(name){
  const d=await(await fetch('/api/service',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name,action:'status'})})).json();
  document.getElementById('svc-output').textContent=name+':\n'+d.output;
}
let hChart=null,hRange='1h';
function setRange(r){
  hRange=r;
  document.querySelectorAll('.rng').forEach(b=>b.style.opacity=b.dataset.r===r?'1':'0.5');
  loadHistory();
}
async function loadHistory(){
  if(typeof Chart==='undefined')return;
  try{
    const d=await(await fetch('/api/history?range='+hRange)).json();
    const labels=d.t.map(t=>new Date(t*1000).toLocaleTimeString([],{hour:'2-digit',minute:'2-digit'}));
    if(!hChart){
      hChart=new Chart(document.getElementById('hist-chart'),{
        type:'line',
        data:{labels:labels,datasets:[
          {label:'CPU %',data:d.cpu,borderColor:'#4fc3f7',borderWidth:2,pointRadius:0,tension:0.3},
          {label:'RAM %',data:d.ram,borderColor:'#ffb74d',borderWidth:2,pointRadius:0,tension:0.3}
        ]},
        options:{responsive:true,maintainAspectRatio:false,animation:false,
          scales:{y:{min:0,max:100},x:{ticks:{maxTicksLimit:6}}},
          plugins:{legend:{labels:{color:'#ccc'}}}}
      });
    }else{
      hChart.data.labels=labels;
      hChart.data.datasets[0].data=d.cpu;
      hChart.data.datasets[1].data=d.ram;
      hChart.update();
    }
  }catch(e){console.error(e)}
}
fetch('/api/me').then(r=>r.json()).then(m=>{
  if(m.role==='view'){
    ['cmd-input','procs','files','svc-output'].forEach(id=>{
      const e=document.getElementById(id);
      const k=e&&e.closest('.card');
      if(k)k.style.display='none';
    });
  }
}).catch(()=>{});
update(); loadProcs(); loadFiles();
setRange('1h');
setInterval(loadHistory,30000);
setInterval(update,2000);
setInterval(loadProcs,5000);
</script>
</body>
</html>
""".replace("__HOME__", HOME)

def run_cmd(cmd, timeout=15):
    try:
        out = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout)
        return (out.stdout or "") + (out.stderr or "")
    except subprocess.TimeoutExpired:
        return "⏱️ פקודה חרגה מזמן ההמתנה"
    except Exception as e:
        return f"Error: {e}"

def get_battery():
    try:
        out = subprocess.check_output(["termux-battery-status"], timeout=3).decode()
        d = json.loads(out)
        return f"{d.get('percentage','?')}% ({d.get('status','?')})"
    except Exception:
        return "N/A"

def get_temp():
    for p in ("/sys/class/thermal/thermal_zone0/temp",
              "/sys/class/thermal/thermal_zone1/temp",
              "/sys/class/thermal/thermal_zone2/temp"):
        try:
            with open(p) as f:
                return f"{int(f.read().strip())/1000:.1f}°C"
        except Exception:
            continue
    return "N/A"

def get_network():
    result = []
    try:
        out = subprocess.check_output(["ip", "-4", "addr", "show"], text=True, timeout=3)
        current = None
        for line in out.splitlines():
            parts = line.split()
            if parts and parts[0].isdigit() and ":" in parts[1]:
                current = parts[1].rstrip(":")
            elif "inet" in line and current and current != "lo":
                result.append({"iface": current, "ip": parts[1]})
    except Exception:
        pass
    return result

import hmac
VIEW_PASS = os.environ.get("VIEW_PASS", "")
VIEW_PATHS = ("/", "/api/stats", "/api/history", "/api/me")

def _eq(a, b):
    return bool(a) and bool(b) and hmac.compare_digest(a.encode(), b.encode())

def get_role():
    g = request.headers.get("X-Pass") or request.args.get("pass") or request.cookies.get("dp") or ""
    if _eq(g, PASSWORD):
        return "admin"
    if _eq(g, VIEW_PASS):
        return "view"
    return None

def check_auth():
    return get_role() is not None

@app.before_request
def auth():
    r = get_role()
    if r is None:
        return jsonify({"error": "unauthorized"}), 401
    if r == "view" and request.path not in VIEW_PATHS:
        return jsonify({"error": "forbidden"}), 403

@app.after_request
def _set_cookie(resp):
    p = request.args.get("pass")
    if p and get_role():
        resp.set_cookie("dp", p, httponly=True, samesite="Lax", max_age=30 * 86400)
    return resp

@app.route("/api/me")
def api_me():
    return jsonify({"role": get_role()})

@app.route("/")
def index():
    return render_template_string(HTML)

import threading, time as _time
from collections import deque as _deque

HIST_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".history.json")
HIST = _deque(maxlen=8640)
RANGES = {"1h": 3600, "6h": 21600, "24h": 86400}

def _hist_load():
    try:
        with open(HIST_FILE) as f:
            cutoff = _time.time() - 86400
            for row in json.load(f):
                if row[0] >= cutoff:
                    HIST.append(row)
    except Exception:
        pass

def _hist_save():
    try:
        tmp = HIST_FILE + ".tmp"
        with open(tmp, "w") as f:
            json.dump(list(HIST), f)
        os.replace(tmp, HIST_FILE)
    except Exception:
        pass

def _hist_loop():
    n = 0
    while True:
        try:
            c = _ha.android_cpu_percent()
            if c is None:
                c = safe_cpu_percent()
            m = safe_mem()
            HIST.append([int(_time.time()), round(c or 0, 1), round(m.percent if m else 0, 1)])
            n += 1
            if n % 60 == 0:
                _hist_save()
        except Exception:
            pass
        _time.sleep(10)

_hist_load()
threading.Thread(target=_hist_loop, daemon=True).start()

@app.route("/api/history")
def history():
    secs = RANGES.get(request.args.get("range", "1h"), 3600)
    cutoff = _time.time() - secs
    rows = [r for r in list(HIST) if r[0] >= cutoff]
    step = max(1, len(rows) // 240)
    out = {"t": [], "cpu": [], "ram": []}
    for i in range(0, len(rows), step):
        chunk = rows[i:i + step]
        out["t"].append(chunk[-1][0])
        out["cpu"].append(round(sum(x[1] for x in chunk) / len(chunk), 1))
        out["ram"].append(round(sum(x[2] for x in chunk) / len(chunk), 1))
    return jsonify(out)

@app.route("/api/stats")
def stats():
    _c = _ha.android_cpu_percent(); cpu = _c if _c is not None else safe_cpu_percent()
    mem = safe_mem()
    try:
        disk = psutil.disk_usage(HOME)
    except Exception:
        disk = None
    _u = _ha.android_uptime(); up = int(_u if _u is not None else safe_uptime_seconds())
    h, m = divmod(up // 60, 60)
    return jsonify({
        "cpu": cpu,
        "ram_percent": mem.percent if mem else 0,
        "ram_used": (mem.used // 1048576) if mem else 0,
        "ram_total": (mem.total // 1048576) if mem else 0,
        "disk_percent": disk.percent if disk else 0,
        "disk_used": round(disk.used / 1024**3, 1) if disk else 0,
        "disk_total": round(disk.total / 1024**3, 1) if disk else 0,
        "battery": get_battery(),
        "temp": _ha.android_temp(),
        "uptime": f"{h}h {m}m",
        "network": _ha.android_network(),
    })

@app.route("/api/cmd", methods=["POST"])
def cmd_route():
    return jsonify({"output": run_cmd(request.json.get("cmd", ""))})

@app.route("/api/processes")
def processes():
    plist = []
    for p in psutil.process_iter(["pid", "name", "cpu_percent", "memory_info"]):
        try:
            i = p.info
            plist.append({
                "pid": i["pid"],
                "name": i["name"] or "?",
                "cpu": i["cpu_percent"] or 0,
                "mem": i["memory_info"].rss if i["memory_info"] else 0,
            })
        except Exception:
            pass
    plist.sort(key=lambda x: x["cpu"], reverse=True)
    return jsonify({"procs": plist[:30]})

@app.route("/api/kill", methods=["POST"])
def kill():
    try:
        psutil.Process(int(request.json["pid"])).terminate()
        return jsonify({"ok": True})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)})

@app.route("/api/files")
def files():
    p = request.args.get("path") or HOME
    try:
        items = [{
            "name": n,
            "path": os.path.join(p, n),
            "is_dir": os.path.isdir(os.path.join(p, n)),
        } for n in os.listdir(p) if not n.startswith(".")]
        items.sort(key=lambda x: (not x["is_dir"], x["name"].lower()))
        return jsonify({"files": items, "path": p})
    except Exception as e:
        return jsonify({"files": [], "error": str(e)})

ALLOWED_SERVICES = {"sshd", "nginx", "tor", "crond", "cron",
                    "postgresql", "mysql", "mariadb", "redis"}

@app.route("/api/service", methods=["POST"])
def service():
    d = request.json or {}
    name, action = d.get("name", ""), d.get("action", "status")
    if name not in ALLOWED_SERVICES:
        return jsonify({"output": "❌ שירות לא מורשה"})
    if action not in ("status", "start", "stop", "restart"):
        return jsonify({"output": "❌ פעולה לא חוקית"})
    return jsonify({"output": run_cmd(f"sv {action} {name}")})

if __name__ == "__main__":
    print(f"🚀 לוח בקרה פעיל על פורט {PORT}")
    print(f"   מקומי:  http://127.0.0.1:{PORT}")
    try:
        import socket
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        print(f"   ברשת:   http://{ip}:{PORT}")
    except Exception:
        pass
    print()
    app.run(host="0.0.0.0", port=PORT, debug=False)
