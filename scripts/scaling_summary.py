"""scaling_summary.py - compare load-test runs (results/scaling/*_requests.csv) and price the knob.

    python3 scripts/scaling_summary.py
Writes results/scaling/summary.csv and results/scaling/summary.md. Cost uses Cloud Run Tier 1
request-based list prices (us-central1): active $0.000024/vCPU-s and $0.0000025/GiB-s, idle minimum
instance $0.0000025/vCPU-s and /GiB-s, $0.40 per million requests; service size 1 vCPU, 0.5 GiB.
"""
import csv, glob, os, re
VCPU, GIB = 1.0, 0.5
ACTIVE_S = 0.000024 * VCPU + 0.0000025 * GIB          # per instance-second while serving
IDLE_S = 0.0000025 * VCPU + 0.0000025 * GIB           # per instance-second while a minimum instance waits
MONTH_S = 730 * 3600

def pct(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(q / 100 * (len(xs) - 1))))] if xs else float("nan")

rows = []
for f in sorted(glob.glob("results/scaling/*_requests.csv")):
    label = os.path.basename(f).replace("_requests.csv", "")
    r = list(csv.DictReader(open(f)))
    ok = [x for x in r if x["status"] == "200"]
    lat = [float(x["latency_ms"]) for x in ok]
    cold = [float(x["latency_ms"]) for x in ok if x["instance_request"] == "1"]
    warm = [float(x["latency_ms"]) for x in ok if x["instance_request"] != "1"]
    m = re.search(r"min(\d+)", label); min_inst = int(m.group(1)) if m else 0
    rows.append({"run": label, "min_instances": min_inst, "requests": len(r), "errors": len(r) - len(ok),
                 "p50_ms": round(pct(lat, 50)), "p95_ms": round(pct(lat, 95)), "p99_ms": round(pct(lat, 99)),
                 "max_ms": round(max(lat)) if lat else None, "first_request_ms": round(float(min(r, key=lambda x: float(x["t_start_s"]))["latency_ms"])),
                 "instances_used": len({x["instance"] for x in ok}), "cold_starts": len(cold),
                 "cold_mean_ms": round(sum(cold) / len(cold)) if cold else None,
                 "warm_p95_ms": round(pct(warm, 95)) if warm else None,
                 "idle_cost_per_month_usd": round(min_inst * IDLE_S * MONTH_S, 2)})
if not rows:
    raise SystemExit("no results/scaling/*_requests.csv yet")
with open("results/scaling/summary.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
cols = ["run", "min_instances", "p50_ms", "p95_ms", "p99_ms", "first_request_ms", "cold_starts", "instances_used",
        "errors", "idle_cost_per_month_usd"]
md = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
md += ["| " + " | ".join(str(r[c]) for c in cols) + " |" for r in rows]
md.append(f"\nIdle cost: each minimum instance (1 vCPU, 0.5 GiB) waiting all month costs "
          f"${IDLE_S * MONTH_S:.2f} at the request-based idle rate; serving time is billed at the active rate either way.")
open("results/scaling/summary.md", "w").write("\n".join(md) + "\n")
print("\n".join(md))
