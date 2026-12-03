"""פולבקים שעובדים באנדרואיד 15 כש-/proc חסום."""
import subprocess as sp, re as r, os, json

def android_cpu_percent():
    """CPU % via cpufreq (min-max normalized per core)."""
    ncpu = os.cpu_count() or 8
    total = 0.0
    count = 0
    for i in range(ncpu):
        base = f"/sys/devices/system/cpu/cpu{i}/cpufreq"
        try:
            cur = int(open(f"{base}/scaling_cur_freq").read().strip())
            mx  = int(open(f"{base}/scaling_max_freq").read().strip())
            mn  = int(open(f"{base}/scaling_min_freq").read().strip())
            if mx > mn:
                ratio = (cur - mn) / (mx - mn)
                total += max(0.0, min(1.0, ratio))
                count += 1
        except Exception:
            pass
    if count > 0:
        return round(total / count * 100, 1)
    # fallback: absolute ratio (cur/max) — פחות מדויק אבל עובד
    total2, count2 = 0.0, 0
    for i in range(ncpu):
        base = f"/sys/devices/system/cpu/cpu{i}/cpufreq"
        try:
            cur = int(open(f"{base}/scaling_cur_freq").read().strip())
            mx  = int(open(f"{base}/scaling_max_freq").read().strip())
            if mx > 0:
                total2 += cur / mx
                count2 += 1
        except Exception:
            pass
    if count2 > 0:
        return round(total2 / count2 * 100, 1)
    return None

def android_uptime():
    try:
        out = sp.check_output(["uptime"], text=True, timeout=3)
        m = r.search(r'up\s+(?:(\d+)\s+days?,\s+)?(\d+):(\d+)', out)
        if m:
            d = int(m.group(1) or 0)
            return d*86400 + int(m.group(2))*3600 + int(m.group(3))*60
    except Exception:
        pass
    return None

def android_temp():
    """טמפ' — termux-battery-status קודם, אחר כך sysfs."""
    try:
        out = sp.check_output(["termux-battery-status"], text=True, timeout=3,
                              stderr=sp.DEVNULL)
        t = json.loads(out).get("temperature")
        if t is not None:
            return f"{float(t):.1f}C"
    except Exception:
        pass
    for p in ["/sys/class/power_supply/battery/temp",
              "/sys/class/power_supply/battery/batt_temp",
              "/sys/class/power_supply/bms/temp",
              "/sys/devices/virtual/thermal/thermal_zone0/temp"]:
        try:
            v = int(open(p).read().strip())
            if v > 1000:
                return f"{v/1000:.1f}C"
            if v > 100:
                return f"{v/10:.1f}C"
            return f"{v:.1f}C"
        except Exception:
            continue
    return "N/A"

def android_network():
    res, cur = [], None
    try:
        for line in sp.check_output(["ifconfig"], text=True, timeout=3, stderr=sp.DEVNULL).splitlines():
            if line and not line[0].isspace() and ":" in line:
                cur = line.split(":")[0].strip()
            elif "inet " in line and "127.0.0.1" not in line:
                m = r.search(r"inet (\S+)", line)
                if m and cur and cur != "lo":
                    res.append({"iface": cur, "ip": m.group(1)})
    except Exception:
        pass
    return res
