import json, subprocess, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
from cache_pause_bill import analyze, cost, load_rows

HERE = Path(__file__).parent.parent
fails = []
def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond: fails.append(name)

# anchor: Requesty's published example — 210k tokens, Opus $4/1M input
check("210k read = $0.04", round(cost(210000, 4.0, 0.05), 2) == 0.04)
check("210k write = $1.05", round(cost(210000, 4.0, 1.25), 2) == 1.05)

rows = load_rows(str(HERE / "examples" / "session.csv"))
r = analyze(rows, 2.0)
check("8 turns 7 pauses", r["turns"] == 8 and r["pauses"] == 7)
check("5-10 bucket has the 8-min pause", r["buckets"]["5-10 min"]["count"] == 1)
check("10-30 bucket has the 22-min pause", r["buckets"]["10-30 min"]["count"] == 1)
check("30min counterfactual cheaper", r["counterfactual_30min_usd"] < r["actual_5min_usd"])
check("avoidable positive", r["avoidable_5_30_usd"] > 0)
check("rebuild share sane", 0 < r["rebuild_share_pct"] < 100)
check("worst pause is 83 min", r["worst"] and r["worst"][0]["gap_min"] == 83.0)

# sessions are priced separately (no cross-session pause)
rows2 = [{"ts": 0, "tokens": 100000, "session": "a"}, {"ts": 3600, "tokens": 100000, "session": "b"}]
r2 = analyze(rows2, 2.0)
check("no cross-session pause", r2["pauses"] == 0 and r2["actual_5min_usd"] == 0.0)

# epoch timestamps + warm-only log
rows3 = [{"ts": 0, "tokens": 100000, "session": "s"}, {"ts": 120, "tokens": 100000, "session": "s"}]
r3 = analyze(rows3, 2.0)
check("warm pause is a read", r3["rebuild_usd"] == 0.0 and r3["actual_5min_usd"] == round(cost(100000, 2.0, 0.05), 4))

p = subprocess.run([sys.executable, str(HERE / "cache_pause_bill.py"), "--demo"], capture_output=True, text=True)
check("demo exit 0", p.returncode == 0)
p = subprocess.run([sys.executable, str(HERE / "cache_pause_bill.py"), "--demo", "--json"], capture_output=True, text=True)
check("json parses", p.returncode == 0 and json.loads(p.stdout)["pauses"] == 7)
p = subprocess.run([sys.executable, str(HERE / "cache_pause_bill.py"), "/nonexistent.csv"], capture_output=True, text=True)
check("missing file exit 2", p.returncode == 2)

print(f"\n{13 - len(fails)}/13 passed")
sys.exit(1 if fails else 0)
