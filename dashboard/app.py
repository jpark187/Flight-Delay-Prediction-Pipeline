"""Flight delay risk - findings dashboard (Streamlit).

Tabs: Overview · When & where · Weather · Model · Live FAA · Check a flight
Data: small aggregate tables computed by Spark over 230.9M flights (copied into data/ at deploy),
live FAA status and events from MongoDB Atlas, and the prediction API on Cloud Run.
    streamlit run dashboard/app.py          (MONGO_URI and API_URL in the environment)
"""
import glob, os
import altair as alt
import pandas as pd
import requests
import streamlit as st

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("DASH_DATA", os.path.join(HERE, "data"))
API_URL = os.environ.get("API_URL", "").rstrip("/")
ERA_ORDER = ["1987-1999", "2000-2009", "2010-2019", "2020-2025"]
ERA_COLORS = alt.Scale(domain=ERA_ORDER, range=["#a0aec0", "#63b3ed", "#2b6cb0", "#c53030"])
st.set_page_config(page_title="Flight delay risk", page_icon="✈️", layout="wide")

@st.cache_data
def table(group, name):
    files = glob.glob(os.path.join(DATA, group, name, "*.csv"))
    return pd.read_csv(files[0]) if files else pd.DataFrame()

@st.cache_resource
def mongo():
    uri = os.environ.get("MONGO_URI")
    if os.environ.get("MONGO_TEST") == "mongomock":                  # tests only
        import mongomock, sys
        if not hasattr(sys, "_dash_mock"):
            sys._dash_mock = mongomock.MongoClient()
        return sys._dash_mock[os.environ.get("MONGO_DB", "flights")]
    if not uri:
        return None
    from pymongo import MongoClient
    return MongoClient(uri, serverSelectionTimeoutMS=8000)[os.environ.get("MONGO_DB", "flights")]

@st.cache_data(ttl=60)
def live():
    db = mongo()
    if db is None:
        return pd.DataFrame(), pd.DataFrame(), pd.DataFrame()
    coords = {a["_id"]: (a.get("lat"), a.get("lon"), a.get("name")) for a in
              db.airports.find({}, {"lat": 1, "lon": 1, "name": 1})}
    status = []
    for s in db.airport_status.find():
        for e in s.get("events", []):
            lat, lon, name = coords.get(s["_id"], (None, None, None))
            status.append({"airport": s["_id"], "name": name, "lat": lat, "lon": lon, "type": e.get("type"),
                           "reason": e.get("reason"), "avg_min": e.get("avg_min"), "since": e.get("start"),
                           "as_of": s.get("as_of")})
    events = pd.DataFrame(list(db.faa_events.find({}, {"_id": 0, "airport": 1, "type": 1, "reason": 1, "start": 1,
                                                       "end": 1, "peak_avg_min": 1, "snapshots": 1})))
    snaps = pd.DataFrame(list(db.faa_snapshots.find({}, {"_id": 0, "ts": 1, "active": 1})))
    return pd.DataFrame(status), events, snaps

def pct(df, *cols):
    for c in cols:
        df[c + "_pct"] = df[c] * 100
    return df

# ------------------------------------------------------------------------------------------------
st.title("✈️ Will my flight be late?")
st.caption("Delay risk for US domestic flights, from 38 years of flight records, hourly weather and the live FAA feed. "
           "Every prediction uses only information available before departure.")
tabs = st.tabs(["Overview", "When & where", "Weather", "Model", "Live FAA", "Check a flight"])

y = table("eda", "yearly")
with tabs[0]:
    c = st.columns(4)
    c[0].metric("Flights analysed", f"{y.flights.sum()/1e6:,.1f} M" if len(y) else "–", "Oct 1987 – Dec 2025")
    c[1].metric("Late (15+ min)", "19.7%", "of operated flights")
    m = table("checks", "model_metrics")
    auc = m[(m.model == "full") & (m.split == "test")].auc_roc.iloc[0] if len(m) else None
    c[2].metric("Model AUC, 2025 (unseen)", f"{auc:.3f}" if auc else "–", "baseline 0.602")
    c[3].metric("Checks", "3 engines agree", "BTS within 0.2 pts")
    if len(y):
        d = pct(y.copy(), "late_rate", "cancel_rate")
        base = alt.Chart(d).encode(x=alt.X("year:O", title=None))
        bars = base.mark_bar(color="#cbd5e0").encode(y=alt.Y("flights:Q", title="flights"))
        line = base.mark_line(point=True, color="#c53030").encode(y=alt.Y("late_rate_pct:Q", title="late rate (%)"))
        canc = base.mark_line(point=True, color="#2b6cb0").encode(y="cancel_rate_pct:Q")
        st.subheader("Flights and late rate by year")
        st.altair_chart(alt.layer(bars, alt.layer(line, canc)).resolve_scale(y="independent"), use_container_width=True)
        st.caption("Red: late rate. Blue: cancellation rate. 2001: 9/11. 2020: COVID (late rate 9.8%, cancellations 6.0%).")
        st.markdown("**Schedules got padded while bad days got worse:** the median arrival moved from 4 min late (1987) "
                    "to 6 min early (2016+), while the 99th-percentile delay doubled to over 220 minutes.")

with tabs[1]:
    eh = table("eda", "era_hour")
    if len(eh):
        eh = pct(eh[eh.hour.between(5, 23)].copy(), "late")
        st.subheader("Late rate by scheduled departure hour")
        st.altair_chart(alt.Chart(eh).mark_line(point=True).encode(
            x=alt.X("hour:O", title="local departure hour"), y=alt.Y("late_pct:Q", title="late rate (%)"),
            color=alt.Color("era:N", scale=ERA_COLORS)), use_container_width=True)
        st.caption("Delays accumulate through the day in every era: 7–9% at 5 AM, 26–29% by 7–8 PM.")
    ym = table("eda", "year_month")
    if len(ym):
        st.subheader("Late rate by month and year")
        st.altair_chart(alt.Chart(pct(ym.copy(), "late")).mark_rect().encode(
            x=alt.X("year:O", title=None), y=alt.Y("month:O", title="month"),
            color=alt.Color("late_pct:Q", title="late %", scale=alt.Scale(scheme="reds")),
            tooltip=["year", "month", alt.Tooltip("late_pct:Q", format=".1f")]), use_container_width=True)
    cy = table("eda", "carrier_year")
    if len(cy):
        rec = cy[cy.year >= 2015].assign(late_n=lambda d: d.late * d.n).groupby("carrier")[["n", "late_n"]].sum()
        rec = rec[rec.n > 200_000].assign(late_pct=lambda d: d.late_n / d.n * 100).reset_index()
        st.subheader("Carriers, 2015–2025")
        st.altair_chart(alt.Chart(rec).mark_bar(color="#2b6cb0").encode(
            x=alt.X("late_pct:Q", title="late rate (%)"), y=alt.Y("carrier:N", sort="-x", title=None)),
            use_container_width=True)

with tabs[2]:
    wb = table("eda", "weather_bins_era")
    labels = {"visibility_km": ["<1", "1-3", "3-5", "5-10", "10+"], "wind_speed_ms": ["0-3", "3-6", "6-9", "9-12", "12+"],
              "temp_c": ["<-10", "-10-0", "0-10", "10-20", "20-30", "30+"], "precip_mm": ["none", "<1", "1+"],
              "ceiling_m": ["<150", "150-300", "300-1k", "1k-3k", "3k+"]}
    names = {"visibility_km": "Visibility (km)", "wind_speed_ms": "Wind (m/s)", "temp_c": "Temperature (°C)",
             "precip_mm": "Precipitation, past hour (mm)", "ceiling_m": "Cloud ceiling (m)"}
    if len(wb):
        st.subheader("Late rate by weather at the origin, hour before departure")
        st.caption("Fog and low cloud matter far less than in the 1990s; wind and rain hold steady; heat matters more.")
        cols = st.columns(3)
        for i, (var, labs) in enumerate(labels.items()):
            g = wb[(wb.variable == var) & wb.bin.notna()].copy()
            g["label"] = [labs[int(b)] for b in g.bin]
            g = pct(g, "late")
            cols[i % 3].altair_chart(alt.Chart(g, title=names[var]).mark_line(point=True).encode(
                x=alt.X("label:N", sort=labs, title=None), y=alt.Y("late_pct:Q", title="late %"),
                color=alt.Color("era:N", scale=ERA_COLORS, legend=None if i else alt.Legend(orient="bottom"))),
                use_container_width=True)
    seg = table("checks", "segments")
    if len(seg):
        st.subheader("Storm days: only the weather model gets the risk right (2025)")
        s = seg[(seg.split == "test") & seg.segment.isin(["origin_thunder", "origin_snow"])]
        piv = s.pivot_table(index="segment", columns="model", values="mean_pred").join(
            s.groupby("segment").late_rate.first())
        piv = (piv[["late_rate", "baseline", "no_weather", "full"]] * 100).round(1)
        piv.columns = ["actually late %", "baseline predicts %", "no-weather predicts %", "full model predicts %"]
        piv.index = ["snow at origin", "thunderstorm at origin"] if list(piv.index) == ["origin_snow", "origin_thunder"] else piv.index
        st.dataframe(piv, use_container_width=True)

with tabs[3]:
    m = table("checks", "model_metrics")
    if len(m):
        st.subheader("Logistic regression on 2018–2023 (no 2020), validated on 2024, tested on 2025")
        show = m[["model", "split", "auc_roc", "auc_pr", "brier", "late_rate", "mean_pred"]].round(3)
        st.dataframe(show.sort_values(["split", "model"]), use_container_width=True, hide_index=True)
    cal = table("checks", "calibration")
    if len(cal):
        c = pct(cal[(cal.model == "full") & (cal.split == "test")].copy(), "mean_pred", "actual")
        pts = alt.Chart(c).mark_circle(size=90, color="#c53030").encode(
            x=alt.X("mean_pred_pct:Q", title="predicted late %"), y=alt.Y("actual_pct:Q", title="actually late %"),
            tooltip=["decile", "n", alt.Tooltip("mean_pred_pct:Q", format=".1f"), alt.Tooltip("actual_pct:Q", format=".1f")])
        diag = alt.Chart(pd.DataFrame({"x": [0, 100], "y": [0, 100]})).mark_line(color="#a0aec0", strokeDash=[4, 4]).encode(x="x", y="y")
        st.subheader("Calibration, 2025: predicted vs actual by risk band")
        st.altair_chart(diag + pts, use_container_width=True)
        st.caption("Points on the dashed line mean '30% risk' really means about 30% of those flights arrive late.")
    dpath = os.path.join(DATA, "drivers.csv")
    if os.path.exists(dpath):
        d = pd.read_csv(dpath)
        d["lo"] = d[["p_low", "p_high"]].min(axis=1) * 100
        d["hi"] = d[["p_low", "p_high"]].max(axis=1) * 100
        d["lo_label"] = [r.low if r.p_low <= r.p_high else r.high for r in d.itertuples()]
        d["hi_label"] = [r.high if r.p_low <= r.p_high else r.low for r in d.itertuples()]
        order = list(d.driver)
        st.subheader("What moves a flight's risk")
        st.caption("Start from an average flight and change one thing a traveler would recognise; both versions are "
                   "scored with the trained model. Blue: lower-risk version, red: higher-risk version.")
        base = alt.Chart(d).encode(y=alt.Y("driver:N", sort=order, title=None))
        bars = base.mark_rule(strokeWidth=6, color="#cbd5e0").encode(x=alt.X("lo:Q", title="chance of arriving 15+ min late (%)"), x2="hi:Q")
        lo = base.mark_circle(size=110, color="#5B8DB8", opacity=1).encode(x="lo:Q", tooltip=["driver", "lo_label", alt.Tooltip("lo:Q", format=".1f")])
        hi = base.mark_circle(size=110, color="#B8463A", opacity=1).encode(x="hi:Q", tooltip=["driver", "hi_label", alt.Tooltip("hi:Q", format=".1f")])
        lt = base.mark_text(align="right", dx=-9, fontSize=11, color="#4a5568").encode(x="lo:Q", text="lo_label:N")
        ht = base.mark_text(align="left", dx=9, fontSize=11, color="#4a5568").encode(x="hi:Q", text="hi_label:N")
        st.altair_chart((bars + lo + hi + lt + ht).properties(height=34 * len(d)), use_container_width=True)

with tabs[4]:
    status, events, snaps = live()
    if not len(events) and not len(status):
        st.info("No live data (MongoDB not configured).")
    else:
        st.subheader("Active FAA events right now")
        if len(status):
            pts = status.dropna(subset=["lat", "lon"])
            if len(pts):
                st.map(pts.rename(columns={"lon": "longitude", "lat": "latitude"}), size=40000, color="#c53030")
            st.dataframe(status.drop(columns=["lat", "lon"]), use_container_width=True, hide_index=True)
            st.caption(f"Feed snapshot: {status.as_of.max()} (UTC)")
        else:
            st.success("No active ground stops, delay programs or closures in the latest snapshot.")
        if len(snaps):
            snaps["ts"] = pd.to_datetime(snaps.ts)
            st.subheader("Active events over time (one FAA snapshot per minute)")
            st.altair_chart(alt.Chart(snaps).mark_area(color="#63b3ed", opacity=.6).encode(
                x=alt.X("ts:T", title=None), y=alt.Y("active:Q", title="active events")), use_container_width=True)
        if len(events):
            top = events.groupby(["airport", "type"]).size().reset_index(name="events")
            st.subheader(f"{len(events):,} events since collection began: busiest airports")
            st.altair_chart(alt.Chart(top).mark_bar().encode(
                x=alt.X("sum(events):Q", title="events"), y=alt.Y("airport:N", sort="-x", title=None),
                color=alt.Color("type:N", title="event type")).properties(height=380), use_container_width=True)

with tabs[5]:
    st.subheader("Check a flight")
    st.caption("Weather is used for departures within the next 6 hours; later flights are scored on schedule and history.")
    import datetime as dt, zoneinfo
    c = st.columns(5)
    carrier = c[0].text_input("Airline code", "UA").upper()
    origin = c[1].text_input("From", "ORD").upper()
    dest = c[2].text_input("To", "SFO").upper()
    date = c[3].date_input("Date (local)", dt.date.today())
    dep = c[4].time_input("Departure (local)", dt.time(18, 0))
    if st.button("Predict", type="primary"):
        if not API_URL:
            st.error("API_URL is not set.")
        else:
            try:
                r = requests.get(f"{API_URL}/predict", timeout=20, params={"carrier": carrier, "origin": origin,
                                 "dest": dest, "date": date.isoformat(), "dep": dep.strftime("%H:%M")})
                r.raise_for_status(); j = r.json()
            except Exception as e:
                st.error(f"API error: {e}"); j = None
            if j:
                p = j["probability_late_15min"]
                a, b, c2 = st.columns(3)
                a.metric("Chance of arriving 15+ min late", f"{p:.0%}", j["risk"])
                rh = j["route_history"]
                b.metric("This route, last year", f"{rh['late_rate_last_365d']:.0%}" if rh["late_rate_last_365d"] else "–",
                         f"{rh['flights_last_365d']:,} flights")
                live_o, live_d = j["live_faa_status"]["origin"], j["live_faa_status"]["dest"]
                c2.metric("Live FAA events", len(live_o) + len(live_d), "origin + destination")
                st.write("**What drives it:** " + "; ".join(f"{d['factor']} ({d['effect']})" for d in j["drivers"]))
                for side, evs in (("origin", live_o), ("destination", live_d)):
                    for e in evs:
                        st.warning(f"FAA at {side}: {e['type'].replace('_', ' ')} – {e.get('reason') or ''}")
                with st.expander("Full API response"):
                    st.json(j)
