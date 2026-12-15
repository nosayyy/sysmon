import os
import glob
import json
import time

try:
    from .db import get_connection, init_db
except ImportError:
    from db import get_connection, init_db

def collect_memory(ts: int) -> list:
    metrics = []
    meminfo = {}
    try:
        with open("/proc/meminfo", "r") as f:
            for line in f:
                parts = line.split(":")
                if len(parts) == 2:
                    key = parts[0].strip()
                    val = float(parts[1].strip().split()[0]) # в кБ
                    meminfo[key] = val
        
        if "MemTotal" in meminfo and "MemAvailable" in meminfo:
            metrics.append((ts, "proc_meminfo", "MemTotal", "{}", meminfo["MemTotal"]))
            metrics.append((ts, "proc_meminfo", "MemAvailable", "{}", meminfo["MemAvailable"]))
    except OSError:
        pass
    return metrics

def collect_cpu_freq(ts: int) -> list:
    metrics = []
    paths = sorted(glob.glob("/sys/devices/system/cpu/cpu[0-9]*/cpufreq/scaling_cur_freq"))
    for path in paths:
        try:
            core = path.split("/")[5]
            with open(path, "r") as f:
                freq_khz = float(f.read().strip())
            tags = json.dumps({"core": core}, sort_keys=True)
            metrics.append((ts, "sys_cpufreq", "scaling_cur_freq", tags, freq_khz))
        except OSError:
            continue
    return metrics

def collect_temps(ts: int) -> list:
    metrics = []
    for hwmon in glob.glob("/sys/class/hwmon/hwmon*"):
        name_file = os.path.join(hwmon, "name")
        chip = "unknown"
        if os.path.exists(name_file):
            with open(name_file, "r") as f:
                chip = f.read().strip()

        for temp_input in glob.glob(os.path.join(hwmon, "temp*_input")):
            try:
                base = temp_input.replace("_input", "")
                label_file = base + "_label"
                label = os.path.basename(base)
                if os.path.exists(label_file):
                    with open(label_file, "r") as f:
                        label = f.read().strip()

                with open(temp_input, "r") as f:
                    millidegrees = float(f.read().strip())

                tags = json.dumps({"chip": chip, "sensor": label}, sort_keys=True)
                metrics.append((ts, "sys_hwmon", "temp_input", tags, millidegrees))
            except OSError:
                continue
    return metrics

def run_collector(interval: int = 2):
    init_db()
    try:
        while True:
            ts = int(time.time())
            batch = []
            batch.extend(collect_memory(ts))
            batch.extend(collect_cpu_freq(ts))
            batch.extend(collect_temps(ts))

            if batch:
                with get_connection() as conn:
                    conn.executemany(
                        "INSERT INTO raw_metrics (ts, source, raw_key, raw_tags, raw_val) VALUES (?, ?, ?, ?, ?)",
                        batch
                    )
                print(f"[Collector] write {len(batch)} raw metrics (ts={ts})")
            time.sleep(interval)
    except KeyboardInterrupt:
        print("\n[Collector] exit.")

if __name__ == "__main__":
    run_collector()
