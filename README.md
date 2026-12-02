# cache-pause-bill

![cache-pause-bill demo](demo.png)

**Find out how much of your coding-agent bill is cache rebuilds after coffee breaks.** One 8-minute pause on a 210,000-token Claude Opus 5.5 session turns a $0.04 cache read into a $1.05 rebuild; this tool prices every pause in your own session log in **0.0576 s** (median of 7 `--demo` runs, measured 2026-12-02). Stdlib only, offline.

## Why now

On 2026-12-01, Requesty published 30 days of production coding-agent traffic (2026-10-24 to 2026-11-22): **23.1% of the Claude bill went to rebuilding prompt caches after pauses**, against 9.3% on GPT models. The cause is the default TTL — 5 minutes on Claude, a 30-minute minimum on GPT — at identical multipliers (read 0.05x input, write 1.25x). Pauses of 5–30 minutes alone cost 15.2% of the Claude bill and 0.8% of the GPT bill. Requesty sells a routing gateway, so treat its percentages as a vendor measurement; the multipliers and TTLs are the providers' published terms, and this tool recomputes the bill from *your* log instead of trusting anyone's aggregate.

## Quick start (30 seconds, zero setup)

```bash
git clone https://github.com/Mahgal/cache-pause-bill.git
cd cache-pause-bill
python3 cache_pause_bill.py --demo                       # bundled session log
python3 cache_pause_bill.py your-session.csv             # ts,prefix_tokens[,session]
python3 cache_pause_bill.py your-session.csv --price 4   # Opus-class input price
```

Input is CSV or JSONL with `ts` (ISO 8601 or epoch), `prefix_tokens` (the cached prefix size on that turn), and an optional `session` column. Pauses are priced per session; turns from different sessions never form a pause.

## What it shows

Real output of `python3 cache_pause_bill.py --demo` (captured verbatim to `demo.txt`):

```text
cache-pause-bill  examples/session.csv  (input $2.00/1M, read 0.05x, write 1.25x)
8 turns, 7 pauses priced
------------------------------------------------------------------------
Actual bill at 5-min TTL      $1.7349
Same pauses at 30-min TTL     $0.7029   (avoidable $1.0320)
Claude 1-hour TTL option      $1.0479   (writes at 2.0x)
Cache rebuilds after pauses   $1.6500  = 95.1% of the bill

Rebuild cost by pause length:
  5-10 min     1 pause(s)  $0.5250
  10-30 min    1 pause(s)  $0.5500
  30-60 min    0 pause(s)  $0.0000
  >60 min      1 pause(s)  $0.5750

Most expensive pauses:
  morning: 83.0 min away, 230,000 prefix tokens -> $0.5750 rebuild
  morning: 22.0 min away, 220,000 prefix tokens -> $0.5500 rebuild
  morning: 8.0 min away, 210,000 prefix tokens -> $0.5250 rebuild
```

Before: a monthly bill with no line item for "went to read a diff". After: the avoidable share (5–30 minute pauses), whether the 1-hour TTL option (writes at 2.0x) would have paid off on your actual pause pattern, and the three pauses that cost the most. The bundled log is a small hand-written sample with an unusually pause-heavy morning — that is why rebuilds are 95.1% of its bill; your log will differ.

Honest boundary: this prices the cached prefix only. It does not model output tokens, uncached suffix tokens, or providers whose read multiplier differs (pass your own `--price`; the 0.05x/1.25x/2.0x multipliers are the current Claude Opus 5.5 / Sonnet 5.5 and GPT-6.1 Sol terms). Claude Code on a subscription plan gets a 1-hour TTL for the main conversation, so plan users should read the 1-hour line as their baseline.

## Tests

```bash
python3 tests/run_tests.py   # 13/13, stdlib only
```

Covers the published anchor case (210k tokens at $4/1M: $0.04 read, $1.05 write), bucket boundaries, session separation, epoch timestamps, the warm-pause read path, exit codes, and JSON output.

## License

MIT
