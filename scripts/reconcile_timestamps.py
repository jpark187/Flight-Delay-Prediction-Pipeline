"""reconcile_timestamps.py - rebuild the create/delete history of every billable resource from
Google Cloud's own operation records, and add anything missing from timestamps.txt.

    source env.sh && python3 scripts/reconcile_timestamps.py
Writes results/resource_lifetimes.csv (resource, created, deleted, hours) and appends missing
lines to timestamps.txt, marked "(from GCP operation log)". Covers Dataproc clusters (including
workflow-managed and cancelled ones), Compute Engine VMs and Cloud Run services.
"""
import csv, datetime as dt, json, os, subprocess

REGION = os.environ.get("REGION", "us-central1")

def gcloud_json(*args):
    out = subprocess.run(["gcloud", *args, "--format=json"], capture_output=True, text=True)
    return json.loads(out.stdout or "[]") if out.returncode == 0 else []

def t(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00")) if s else None

def iso(x):
    return x.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if x else ""

events = []        # (time, CREATE|DELETE, resource)
for op in gcloud_json("dataproc", "operations", "list", f"--region={REGION}", "--limit=1000"):
    m = op.get("metadata", {})
    if "ClusterOperationMetadata" not in m.get("@type", ""):
        continue
    kind, name = m.get("operationType"), m.get("clusterName")
    hist = [h.get("stateStartTime") for h in m.get("statusHistory", [])] + [m.get("status", {}).get("stateStartTime")]
    hist = [h for h in hist if h]
    if kind == "CREATE" and hist:
        events.append((t(hist[0]), "CREATE", f"dataproc/{name}"))
    elif kind == "DELETE" and op.get("done") and hist:
        events.append((t(hist[-1]), "DELETE", f"dataproc/{name}"))

for op in gcloud_json("compute", "operations", "list", "--filter=targetLink~instances AND operationType=(insert delete)"):
    name = op.get("targetLink", "").rsplit("/", 1)[-1]
    when = op.get("insertTime") if op.get("operationType") == "insert" else op.get("endTime") or op.get("insertTime")
    events.append((t(when), "CREATE" if op.get("operationType") == "insert" else "DELETE", f"vm/{name}"))

for svc in gcloud_json("run", "services", "list", f"--region={REGION}"):
    name = svc.get("metadata", {}).get("name")
    created = svc.get("metadata", {}).get("creationTimestamp")
    if name and created:
        events.append((t(created), "CREATE", f"run/{name}"))

events = sorted(e for e in events if e[0])
life = {}
for when, kind, res in events:
    r = life.setdefault(res, {"created": None, "deleted": None})
    if kind == "CREATE" and not r["created"]:
        r["created"] = when
    if kind == "DELETE":
        r["deleted"] = when

now = dt.datetime.now(dt.timezone.utc)
os.makedirs("results", exist_ok=True)
with open("results/resource_lifetimes.csv", "w", newline="") as fh:
    w = csv.writer(fh); w.writerow(["resource", "created_utc", "deleted_utc", "hours", "still_running"])
    for res, r in sorted(life.items(), key=lambda kv: kv[1]["created"] or now):
        end = r["deleted"] or now
        hours = round((end - r["created"]).total_seconds() / 3600, 2) if r["created"] else ""
        w.writerow([res, iso(r["created"]), iso(r["deleted"]), hours, "yes" if not r["deleted"] else ""])

existing = open("timestamps.txt").read() if os.path.exists("timestamps.txt") else ""
added = 0
with open("timestamps.txt", "a") as fh:
    for when, kind, res in events:
        name = res.split("/", 1)[1]
        if not any(name in line and kind in line for line in existing.splitlines()):
            fh.write(f"{iso(when)}  {kind}  {res} (from GCP operation log)\n"); added += 1
running = [k for k, r in life.items() if not r["deleted"]]
print(f"{len(life)} resources found; {added} lines added to timestamps.txt; results/resource_lifetimes.csv written")
print("still running:", ", ".join(running) or "none")
