"""drivers_chart.py - what moves a flight's risk: one change at a time to an average flight.

Reads the trained model (serving/model_release.json, the same file the API scores with) and asks it
"what if": start from an average flight (every input at its training mean), change one thing a
traveler would recognise - departure hour, the route's recent record, a thunderstorm at the origin,
a tight turnaround - and score both versions. No new data and no retraining.

    python3 scripts/drivers_chart.py            # -> docs/drivers.png, results/drivers.csv
The dashboard's Model tab shows the same table (copied in by scripts/deploy_dashboard.sh).
"""
import csv, json, math, os, sys

PATH = next(p for p in ("serving/model_release.json", "serving/model.json") if os.path.exists(p))
M = json.load(open(PATH))
IDX = {f: i for i, f in enumerate(M["features"])}
MEAN = M["mean"]

def prob(raw):
    z = sum(b * ((raw[i] - m) / s) for i, (b, m, s) in enumerate(zip(M["coefficients"], MEAN, M["std"])))
    return 1 / (1 + math.exp(-(M["intercept"] + z)))

def flight(**changes):
    """an average flight (all inputs at their training means), with some inputs set."""
    raw = list(MEAN)
    for name, value in changes.items():
        if name in IDX:
            raw[IDX[name]] = float(value)
    return raw

def one_hot(prefix, key, extra=()):
    """set a one-hot group (e.g. hours) to a single category."""
    names = [f for f in M["features"] if f.startswith(prefix)] + list(extra)
    return {**{n: 0.0 for n in names}, key: 1.0}

def active_2025_carriers():
    """carriers that still report in 2025 (from MongoDB's carriers documents), so the airline row
    doesn't compare against airlines that no longer fly (e.g. VX, merged into Alaska in 2018)."""
    try:
        from pymongo import MongoClient
        db = MongoClient(os.environ["MONGO_URI"], serverSelectionTimeoutMS=8000)[os.environ.get("MONGO_DB", "flights")]
        return {d["_id"] for d in db.carriers.find({"yearly.year": 2025}, {"_id": 1})}
    except Exception:
        return None

ACTIVE = active_2025_carriers()

def best_worst(prefix, label, extra=()):
    cats = [f for f in M["features"] if f.startswith(prefix)] + list(extra)
    if prefix == "c_" and ACTIVE:
        cats = [c for c in cats if c[2:] in ACTIVE]
    scored = sorted((prob(flight(**one_hot(prefix, c, extra))), c) for c in cats)
    return scored[0], scored[-1]

HOUR = lambda c: "midnight–4 AM" if c == "h_early" else (lambda h: f"{h % 12 or 12} {'AM' if h < 12 else 'PM'}")(int(c[2:]))
MONTH = lambda c: ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][int(c[2:]) - 1]
DOW = lambda c: ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"][int(c[4:]) - 1]

clear_o = dict(o_wx_missing=0, o_vis=16, o_ceil_low=0, o_ceil_km=5, o_wind=3, o_gust=0, o_precip=0, o_precip_missing=0,
               o_temp=15, o_hot=0, o_freezing_temp=0, o_wx_thunder=0, o_wx_snow=0, o_wx_freezing=0, o_wx_rain=0,
               o_wx_showers=0, o_wx_fog=0, o_wx_mist_haze=0, o_wx_heavy=0, o_wx_light=0)
clear_d = {"d" + k[1:]: v for k, v in clear_o.items()}
rows = []
def add(driver, low_label, low, high_label, high):
    rows.append({"driver": driver, "low": low_label, "p_low": prob(low), "high": high_label, "p_high": prob(high)})

(pl, cl), (ph, ch) = best_worst("h_", "hour", extra=("h_early",))
add("Departure time", HOUR(cl), flight(**one_hot("h_", cl, ("h_early",))), HOUR(ch), flight(**one_hot("h_", ch, ("h_early",))))
(pl, cl), (ph, ch) = best_worst("m_", "month")
add("Month (same weather)", MONTH(cl), flight(**one_hot("m_", cl)), MONTH(ch), flight(**one_hot("m_", ch)))
(pl, cl), (ph, ch) = best_worst("dow_", "day")
add("Day of week", DOW(cl), flight(**one_hot("dow_", cl)), DOW(ch), flight(**one_hot("dow_", ch)))
(pl, cl), (ph, ch) = best_worst("c_", "carrier")
add("Airline (flying in 2025)" if ACTIVE else "Airline", cl[2:], flight(**one_hot("c_", cl)), ch[2:], flight(**one_hot("c_", ch)))
add("Route's late rate, last 30 days", "13%", flight(route30_rate=0.13, route365_rate=0.13),
    "24%", flight(route30_rate=0.24, route365_rate=0.24))
add("Origin airport at that hour, last 30 days", "15% late", flight(orighr30_rate=0.15), "35% late", flight(orighr30_rate=0.35))
add("Destination arrivals, last 30 days", "15% late", flight(dest30_rate=0.15), "30% late", flight(dest30_rate=0.30))
# rotation: compared among flights whose turnaround is known (a "first flight of the day" has no turnaround and
# is encoded differently, so comparing it with a known turnaround would mix in that encoding)
add("Turnaround before this flight", "90 minutes", flight(legs_c=2, turn_known=1, turn_c=90, turn_short=0, tail_ok=1),
    "35 minutes", flight(legs_c=2, turn_known=1, turn_c=35, turn_short=1, tail_ok=1))
add("Legs the plane flew earlier today", "1 leg", flight(legs_c=1, turn_known=1, turn_c=60, turn_short=0, tail_ok=1),
    "4 legs", flight(legs_c=4, turn_known=1, turn_c=60, turn_short=0, tail_ok=1))
add("Thunderstorm at origin", "clear", flight(**clear_o),
    "thunderstorm with rain", flight(**{**clear_o, "o_wx_thunder": 1, "o_wx_rain": 1, "o_precip": 1.5, "o_vis": 6, "o_ceil_km": 1.0, "o_wind": 7, "o_gust": 13}))
add("Snow at origin", "clear, 15 °C", flight(**clear_o),
    "snow, -2 °C", flight(**{**clear_o, "o_wx_snow": 1, "o_freezing_temp": 1, "o_temp": -2, "o_vis": 2.5, "o_precip": 0.5, "o_ceil_km": 0.6}))
add("Low cloud at destination", "ceiling 3 km+", flight(**clear_d),
    "ceiling 200 m", flight(**{**clear_d, "d_ceil_low": 1, "d_ceil_km": 0.2, "d_vis": 3}))
add("Wind at origin", "3 m/s", flight(**clear_o), "12 m/s, gusting 18", flight(**{**clear_o, "o_wind": 12, "o_gust": 18}))
add("Heat at origin (same hour and month)", "20 °C", flight(**{**clear_o, "o_temp": 20}), "34 °C", flight(**{**clear_o, "o_temp": 34, "o_hot": 1}))

for r in rows:
    r["change_pts"] = (r["p_high"] - r["p_low"]) * 100
rows.sort(key=lambda r: -abs(r["change_pts"]))
os.makedirs("results", exist_ok=True)
with open("results/drivers.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=["driver", "low", "p_low", "high", "p_high", "change_pts"])
    w.writeheader()
    w.writerows({**r, "p_low": round(r["p_low"], 4), "p_high": round(r["p_high"], 4), "change_pts": round(r["change_pts"], 1)} for r in rows)
base = prob(list(MEAN))
print(f"average flight: {base:.1%} chance of arriving 15+ min late (model {PATH})")
for r in rows:
    print(f"  {r['driver']:<42} {r['low']:>26} {r['p_low']:6.1%}  ->  {r['high']:<28} {r['p_high']:6.1%}  ({r['change_pts']:+.1f} pts)")

try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
except ImportError:
    sys.exit("matplotlib not installed: pip install --user matplotlib (results/drivers.csv was written)")
plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})
fig, ax = plt.subplots(figsize=(11, 0.5 * len(rows) + 1.6), dpi=150)
for i, r in enumerate(reversed(rows)):
    pts = sorted([(r["p_low"] * 100, r["low"]), (r["p_high"] * 100, r["high"])])
    (lo, lo_lab), (hi, hi_lab) = pts
    ax.plot([lo, hi], [i, i], color="#cbd5e0", lw=6, solid_capstyle="round", zorder=1)
    ax.scatter([lo], [i], color="#5B8DB8", s=70, zorder=2)          # lower-risk version
    ax.scatter([hi], [i], color="#B8463A", s=70, zorder=2)          # higher-risk version
    ax.text(lo - 0.8, i, f"{lo_lab}  {lo:.0f}%", ha="right", va="center", fontsize=8.5, color="#4a5568")
    ax.text(hi + 0.8, i, f"{hi:.0f}%  {hi_lab}", ha="left", va="center", fontsize=8.5, color="#4a5568")
ax.set_yticks(range(len(rows)))
ax.set_yticklabels([r["driver"] for r in reversed(rows)], fontsize=10, color="#1B2433")
ax.axvline(base * 100, color="#a0aec0", ls="--", lw=1, zorder=0)
ax.text(base * 100, -0.9, f"average flight {base:.0%}", ha="center", va="top", fontsize=8.5, color="#718096")
lo_all = min(min(r["p_low"], r["p_high"]) for r in rows) * 100
hi_all = max(max(r["p_low"], r["p_high"]) for r in rows) * 100
ax.set_xlim(lo_all - 24, hi_all + 26)
ax.set_ylim(-1.4, len(rows) - 0.4)
ax.set_xticks([t for t in range(0, 101, 10) if lo_all - 24 <= t <= hi_all + 26])
ax.spines["left"].set_visible(False); ax.tick_params(axis="y", length=0)
ax.set_xlabel("chance of arriving 15+ minutes late (%)", color="#4a5568")
ax.set_title("What moves a flight's risk: change one thing about an average flight", loc="left", fontsize=13,
             color="#1F3A5F", fontweight="bold")
ax.grid(axis="x", alpha=.3)
fig.text(0.01, 0.012, "Blue = lower-risk version, red = higher-risk version. Scored with serving/model_release.json; every other input "
         "held at its 2018–2023 training average.\nReal flights combine several of these at once (storms often coincide with busy hours).",
         fontsize=8, color="#718096")
fig.tight_layout(rect=(0, 0.05, 1, 1))
os.makedirs("docs", exist_ok=True)
fig.savefig("docs/drivers.png")
print("wrote docs/drivers.png and results/drivers.csv")
