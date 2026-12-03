"""loadtest.py - fixed load against the prediction API; records every request.

    python3 scripts/loadtest.py --label min0            # 300 requests, 30 at a time
Same request mix every run: 12 busy routes x 4 airlines, departures ~2 hours ahead (so the live
weather path is exercised). Cold starts are detected from the API's X-Instance-Request header
(request #1 on a new container). Writes results/scaling/<label>_requests.csv and prints a summary.
"""
import argparse, csv, datetime as dt, os, statistics, threading, time, zoneinfo
from concurrent.futures import ThreadPoolExecutor
import requests

ROUTES = [("ORD", "LGA"), ("ATL", "MCO"), ("DFW", "LAX"), ("DEN", "PHX"), ("SEA", "SFO"), ("BOS", "DCA"),
          ("LAS", "LAX"), ("MSP", "ORD"), ("CLT", "ATL"), ("JFK", "MIA"), ("SFO", "DEN"), ("IAH", "DFW")]
CARRIERS = ["UA", "AA", "DL", "WN"]
TZ = {"ORD": "America/Chicago", "ATL": "America/New_York", "DFW": "America/Chicago", "DEN": "America/Denver",
      "SEA": "America/Los_Angeles", "BOS": "America/New_York", "LAS": "America/Los_Angeles", "MSP": "America/Chicago",
      "CLT": "America/New_York", "JFK": "America/New_York", "SFO": "America/Los_Angeles", "IAH": "America/Chicago"}

def pct(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(q / 100 * (len(xs) - 1))))] if xs else None

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", required=True)
    ap.add_argument("--requests", type=int, default=300)
    ap.add_argument("--concurrency", type=int, default=30)
    ap.add_argument("--url", default=open("results/.api_url").read().strip() if os.path.exists("results/.api_url") else "")
    a = ap.parse_args()
    local = threading.local()
    soon = dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=2)
    jobs = []
    for i in range(a.requests):
        o, d = ROUTES[i % len(ROUTES)]
        t = soon.astimezone(zoneinfo.ZoneInfo(TZ[o]))
        jobs.append({"carrier": CARRIERS[i % len(CARRIERS)], "origin": o, "dest": d,
                     "date": t.strftime("%Y-%m-%d"), "dep": t.strftime("%H:%M")})
    t0 = time.time()

    def call(params):
        s = getattr(local, "s", None) or requests.Session(); local.s = s
        start = time.time()
        try:
            r = s.get(f"{a.url}/predict", params=params, timeout=60)
            status, h = r.status_code, r.headers
        except Exception as e:
            status, h = f"error:{type(e).__name__}", {}
        return {"t_start_s": round(start - t0, 3), "latency_ms": round((time.time() - start) * 1000, 1),
                "status": status, "instance": h.get("X-Instance-Id", ""),
                "instance_request": int(h.get("X-Instance-Request", 0) or 0),
                "instance_age_s": float(h.get("X-Instance-Age-S", 0) or 0), **params}

    with ThreadPoolExecutor(max_workers=a.concurrency) as pool:
        rows = list(pool.map(call, jobs))
    wall = time.time() - t0
    os.makedirs("results/scaling", exist_ok=True)
    out = f"results/scaling/{a.label}_requests.csv"
    with open(out, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    ok = [r for r in rows if r["status"] == 200]
    lat = [r["latency_ms"] for r in ok]
    cold = [r for r in ok if r["instance_request"] == 1]
    first = min(rows, key=lambda r: r["t_start_s"])
    print(f"== {a.label}: {len(rows)} requests, {a.concurrency} concurrent, {wall:.1f} s wall")
    print(f"   ok {len(ok)}, errors {len(rows) - len(ok)}, throughput {len(ok) / wall:.1f} req/s")
    print(f"   latency ms: p50 {pct(lat, 50):.0f}  p95 {pct(lat, 95):.0f}  p99 {pct(lat, 99):.0f}  max {max(lat):.0f}")
    print(f"   instances used {len({r['instance'] for r in ok})}, cold starts seen {len(cold)}, "
          f"first request {first['latency_ms']:.0f} ms")
    print(f"   wrote {out}")

if __name__ == "__main__":
    main()
