#!/usr/bin/env python3
"""cache-pause-bill: how much of your coding-agent bill is cache
rebuilds after pauses? Reads a session log (CSV/JSONL of timestamps
+ prefix tokens), prices every pause under a 5-minute TTL (Claude
default), a 30-minute TTL (GPT default), and Claude's 1-hour option.
Stdlib only, offline."""
import argparse, csv, json, sys
from datetime import datetime, timezone
from pathlib import Path

READ_X, WRITE_X, WRITE_1H_X = 0.05, 1.25, 2.0  # multipliers on input price

def parse_ts(v):
    v = str(v).strip()
    try:
        return float(v)
    except ValueError:
        return datetime.fromisoformat(v.replace("Z", "+00:00")).timestamp()

def load_rows(path):
    rows = []
    text = Path(path).read_text(encoding="utf-8")
    if path.endswith(".jsonl"):
        for line in text.splitlines():
            if line.strip():
                r = json.loads(line); rows.append(r)
    else:
        rows = list(csv.DictReader(text.splitlines()))
    out = []
    for r in rows:
        ts = r.get("ts") or r.get("timestamp") or r.get("time")
        tok = r.get("prefix_tokens") or r.get("prompt_tokens") or r.get("tokens")
        if ts is None or tok is None:
            raise ValueError(f"row missing ts/prefix_tokens: {r}")
        out.append({"ts": parse_ts(ts), "tokens": int(float(tok)),
                    "session": str(r.get("session") or "default")})
    return out

def cost(tokens, price_per_1m, mult):
    return tokens / 1_000_000 * price_per_1m * mult

def analyze(rows, price):
    sessions = {}
    for r in rows:
        sessions.setdefault(r["session"], []).append(r)
    pauses = []
    for sid, rs in sessions.items():
        rs.sort(key=lambda x: x["ts"])
        for prev, cur in zip(rs, rs[1:]):
            gap_min = (cur["ts"] - prev["ts"]) / 60.0
            if gap_min < 0:
                continue
            pauses.append({"session": sid, "gap_min": gap_min, "tokens": cur["tokens"]})
    def total(ttl_min, write_x):
        t = 0.0
        for p in pauses:
            t += cost(p["tokens"], price, READ_X if p["gap_min"] <= ttl_min else write_x)
        return t
    actual = total(5, WRITE_X)          # 5-minute TTL
    cf30 = total(30, WRITE_X)           # 30-minute TTL counterfactual
    one_hour = total(60, WRITE_1H_X)    # 1-hour TTL option (pricier writes)
    rebuild = sum(cost(p["tokens"], price, WRITE_X) for p in pauses if p["gap_min"] > 5)
    warm = sum(cost(p["tokens"], price, READ_X) for p in pauses if p["gap_min"] <= 5)
    buckets = {}
    for lo, hi, name in [(5, 10, "5-10 min"), (10, 30, "10-30 min"), (30, 60, "30-60 min"), (60, float("inf"), ">60 min")]:
        sel = [p for p in pauses if lo < p["gap_min"] <= hi] if lo == 5 else [p for p in pauses if lo < p["gap_min"] <= hi]
        buckets[name] = {"count": len(sel), "rebuild_usd": round(sum(cost(p["tokens"], price, WRITE_X) for p in sel), 4)}
    worst = sorted(pauses, key=lambda p: cost(p["tokens"], price, WRITE_X) if p["gap_min"] > 5 else 0, reverse=True)[:3]
    return {"turns": len(rows), "pauses": len(pauses), "price_per_1m": price,
            "actual_5min_usd": round(actual, 4), "counterfactual_30min_usd": round(cf30, 4),
            "one_hour_option_usd": round(one_hour, 4), "rebuild_usd": round(rebuild, 4),
            "rebuild_share_pct": round(100 * rebuild / actual, 1) if actual else 0.0,
            "avoidable_5_30_usd": round(actual - cf30, 4), "buckets": buckets,
            "worst": [{"session": w["session"], "gap_min": round(w["gap_min"], 1), "tokens": w["tokens"],
                       "rebuild_usd": round(cost(w["tokens"], price, WRITE_X), 4)} for w in worst if w["gap_min"] > 5]}

def main(argv=None):
    ap = argparse.ArgumentParser(description="Price the cache rebuilds your pauses caused.")
    ap.add_argument("log", nargs="?", help="CSV/JSONL with ts,prefix_tokens[,session]")
    ap.add_argument("--demo", action="store_true", help="run on examples/session.csv")
    ap.add_argument("--price", type=float, default=2.0, help="input price per 1M tokens (default 2.0)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    path = str(Path(__file__).parent / "examples" / "session.csv") if a.demo else a.log
    if not path:
        ap.error("give a log path or --demo")
    try:
        rows = load_rows(path)
    except Exception as e:
        print(f"error: {e}", file=sys.stderr); return 2
    if len(rows) < 2:
        print("error: need at least 2 turns to price a pause", file=sys.stderr); return 2
    r = analyze(rows, a.price)
    if a.json:
        print(json.dumps(r, indent=2)); return 0
    label = "examples/session.csv" if a.demo else path
    print(f"cache-pause-bill  {label}  (input ${a.price:.2f}/1M, read 0.05x, write 1.25x)")
    print(f"{r['turns']} turns, {r['pauses']} pauses priced")
    print("-" * 72)
    print(f"Actual bill at 5-min TTL      ${r['actual_5min_usd']:.4f}")
    print(f"Same pauses at 30-min TTL     ${r['counterfactual_30min_usd']:.4f}   (avoidable ${r['avoidable_5_30_usd']:.4f})")
    print(f"Claude 1-hour TTL option      ${r['one_hour_option_usd']:.4f}   (writes at 2.0x)")
    print(f"Cache rebuilds after pauses   ${r['rebuild_usd']:.4f}  = {r['rebuild_share_pct']}% of the bill")
    print()
    print("Rebuild cost by pause length:")
    for name, b in r["buckets"].items():
        print(f"  {name:<10} {b['count']:>3} pause(s)  ${b['rebuild_usd']:.4f}")
    if r["worst"]:
        print()
        print("Most expensive pauses:")
        for w in r["worst"]:
            print(f"  {w['session']}: {w['gap_min']} min away, {w['tokens']:,} prefix tokens -> ${w['rebuild_usd']:.4f} rebuild")
    return 0

if __name__ == "__main__":
    sys.exit(main())
