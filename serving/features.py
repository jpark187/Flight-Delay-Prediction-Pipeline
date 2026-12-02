"""features.py - rebuild, for one flight at request time, exactly the inputs the model was trained on
(spark/build_features.py + spark/train_model.py), and score them with model.json.

Every value here is known before departure: the schedule, rolling history up to the latest data in
MongoDB, and the latest weather observation. Pure functions, so tests can check them offline.
"""
import math, re

K = 20.0                 # route shrinkage strength (build_features.py)
GLOBAL = 0.20            # fallback late rate when there is no history

def rate(late, n, fallback=GLOBAL):
    return late / n if n else fallback

def history_features(route, origin_ap, dest_ap, carrier_doc, dep_hour):
    """30/365-day rates from the MongoDB documents, same formulas as build_features.py."""
    route = route or {}; origin_ap = origin_ap or {}; dest_ap = dest_ap or {}; carrier_doc = carrier_doc or {}
    orig30 = rate(origin_ap.get("dep_late30", 0), origin_ap.get("dep_n30", 0))
    hr = next((h for h in origin_ap.get("dep_by_hour30", []) if h["dep_hour"] == dep_hour), None)
    f = {
        "orig30_rate": orig30,
        "orighr30_rate": rate(hr["late"], hr["n"]) if hr else GLOBAL,
        "dest30_rate": rate(dest_ap.get("arr_late30", 0), dest_ap.get("arr_n30", 0)),
        "carr30_rate": rate(carrier_doc.get("late30", 0), carrier_doc.get("n30", 0)),
    }
    for w in ("30", "365"):
        n, late = route.get(f"n{w}", 0) or 0, route.get(f"late{w}", 0) or 0
        f[f"route{w}_rate"] = (late + K * orig30) / (n + K)
        f[f"route{w}_logn"] = math.log1p(n)
    return f

def wx_flags(raw):
    """present weather text, e.g. '-RA BR', '+TSRA', 'SN' -> the model's weather flags."""
    s = (raw or "").upper()
    words = [re.sub(r"^[+-]", "", t) for t in s.split()]
    word = " ".join(words)
    has = lambda *codes: int(any(c in word for c in codes))
    sign = s[:1] if s[:1] in "+-" else ""
    return {"wx_thunder": has("TS"), "wx_snow": has("SN", "SG", "PL", "IC"), "wx_freezing": has("FZ"),
            "wx_rain": has("RA", "DZ"), "wx_showers": has("SH"), "wx_fog": has("FG"),
            "wx_mist_haze": has("BR", "HZ", "FU"), "wx_heavy": int(sign == "+"), "wx_light": int(sign == "-")}

def weather_features(obs, prefix):
    """obs: dict with temp_c, visibility_km, ceiling_m, wind_ms, gust_ms, precip_mm, raw (or None)."""
    obs = obs or {}
    t = obs.get("temp_c")
    vis, ceil = obs.get("visibility_km"), obs.get("ceiling_m")
    temp = 15.0 if t is None else t
    f = {"wx_missing": int(t is None),
         "vis": 16.0 if vis is None else min(vis, 16.0),
         "ceil_low": int((30000.0 if ceil is None else ceil) < 300),
         "ceil_km": min((30000.0 if ceil is None else ceil) / 1000, 5.0),
         "wind": obs.get("wind_ms") or 0.0, "gust": obs.get("gust_ms") or 0.0,
         "precip": obs.get("precip_mm") or 0.0, "precip_missing": int(obs.get("precip_mm") is None),
         "temp": temp, "hot": int(temp >= 30), "freezing_temp": int(temp <= 0), **wx_flags(obs.get("raw"))}
    return {prefix + k: float(v) for k, v in f.items()}

def model_inputs(model, *, carrier, dep_hour, month, dow, distance_mi, crs_elapsed_min, legs_before,
                 turn_min, history, origin_wx, dest_wx):
    """the full input vector, in the model's order (train_model.py prepare())."""
    x = {"h_early": float(dep_hour < 5)}
    for h in model["hours"]:
        x[f"h_{h}"] = float(dep_hour == h)
    for m in range(1, 13):
        x[f"m_{m}"] = float(month == m)
    for w in range(1, 8):
        x[f"dow_{w}"] = float(dow == w)
    for c in model["carriers"]:
        x[f"c_{c}"] = float(carrier == c)
    x.update({"log_distance": math.log1p(distance_mi), "crs_elapsed_min": float(crs_elapsed_min),
              "legs_c": float(min(legs_before or 0, 8)),
              "turn_c": float(min(300.0 if turn_min is None else turn_min, 300.0)),
              "turn_known": float(turn_min is not None),
              "turn_short": float(turn_min is not None and turn_min < 45), "tail_ok": 1.0})
    x.update(history); x.update(origin_wx); x.update(dest_wx)
    return [float(x.get(name, 0.0)) for name in model["features"]]

GROUPS = [("departure time", ("h_", "m_", "dow_")), ("airline", ("c_", "carr30")),
          ("route and airport history", ("route", "orig", "dest30")),
          ("aircraft rotation", ("legs", "turn", "tail")), ("distance", ("log_distance", "crs_elapsed")),
          ("weather at origin", ("o_",)), ("weather at destination", ("d_",))]

def score(model, vec):
    """probability plus each input group's push on the log-odds (relative to an average flight)."""
    z = [(v - m) / s for v, m, s in zip(vec, model["mean"], model["std"])]
    contrib = [b * zi for b, zi in zip(model["coefficients"], z)]
    p = 1 / (1 + math.exp(-(model["intercept"] + sum(contrib))))
    groups = {}
    for name, c in zip(model["features"], contrib):
        g = next((label for label, pre in GROUPS if name.startswith(pre)), "other")
        groups[g] = groups.get(g, 0.0) + c
    return p, dict(sorted(groups.items(), key=lambda kv: -abs(kv[1])))
