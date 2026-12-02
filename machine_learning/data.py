"""Data loading, validation, cleaning. The built-in dataset is SYNTHETIC (clearly flagged)."""
import json, os
import numpy as np, pandas as pd
AIRPORTS = {"DEL": (28.56, 77.10), "BOM": (19.09, 72.87), "BLR": (13.20, 77.71),
            "MAA": (12.99, 80.17), "HYD": (17.24, 78.43), "CCU": (22.65, 88.45)}
AIRLINES = ["IndiGo", "AirIndia", "Vistara", "SpiceJet", "Akasa"]
REQUIRED = ["flight_date", "airline", "origin", "dest", "sched_hour", "distance",
            "weather_severity", "arr_delay", "cancelled", "passengers"]
DATA, META = "data/flights.csv", "data/meta.json"

def haversine(a, b):
    la1, lo1, la2, lo2 = map(np.radians, [*AIRPORTS[a], *AIRPORTS[b]])
    h = np.sin((la2-la1)/2)**2 + np.cos(la1)*np.cos(la2)*np.sin((lo2-lo1)/2)**2
    return float(6371*2*np.arcsin(np.sqrt(h)))

def synthetic(n=20000, seed=42):
    r = np.random.default_rng(seed)
    days = pd.date_range("2023-01-01", periods=730)
    w = (1+0.25*(days.dayofweek >= 4).astype(float)) * (1+0.2*np.sin(2*np.pi*days.dayofyear.values/365)) * (1+np.arange(len(days))/1500)
    w = np.asarray(w, dtype=float)
    d = pd.DataFrame({"flight_date": r.choice(days, n, p=w/w.sum()),
                      "airline": r.choice(AIRLINES, n), "origin": r.choice(list(AIRPORTS), n)})
    d["dest"] = [r.choice([a for a in AIRPORTS if a != o]) for o in d.origin]
    d["distance"] = [round(haversine(o, t)) for o, t in zip(d.origin, d.dest)]
    d["sched_hour"] = r.integers(5, 23, n)
    d["weather_severity"] = np.round(r.gamma(1.5, 1.0, n), 2)
    fd = pd.to_datetime(d.flight_date)
    z = (-2.0 + 0.07*(d.sched_hour-12).clip(0) + 0.45*d.weather_severity + 0.25*(fd.dt.dayofweek >= 4)
         + d.airline.map({"IndiGo": 0, "AirIndia": .3, "Vistara": -.2, "SpiceJet": .5, "Akasa": -.1})
         + d.origin.map({"DEL": .4, "BOM": .5, "BLR": .1, "MAA": 0, "HYD": -.1, "CCU": .2}))
    delayed = r.random(n) < 1/(1+np.exp(-z))
    d["arr_delay"] = np.where(delayed, 15+r.exponential(35, n), r.normal(-3, 8, n).clip(-20, 14)).round(1)
    zc = -5.2 + 0.55*d.weather_severity + 0.3*(d.sched_hour < 7)
    d["cancelled"] = (r.random(n) < 1/(1+np.exp(-zc))).astype(int)
    d.loc[d.cancelled == 1, "arr_delay"] = np.nan
    d["passengers"] = r.integers(90, 185, n)
    d["is_synthetic"] = True
    return d

def validate_clean(df):
    miss = [c for c in REQUIRED if c not in df.columns]
    if miss: raise ValueError(f"Missing required columns: {miss}")
    rep = {"rows_in": len(df), "missing_per_column": df[REQUIRED].isna().sum().to_dict()}
    df = df.copy(); df["flight_date"] = pd.to_datetime(df.flight_date, errors="coerce")
    before = len(df); df = df.drop_duplicates(); rep["duplicates_removed"] = before - len(df)
    df = df.dropna(subset=["flight_date", "airline", "origin", "dest", "cancelled"])
    for c in ["sched_hour", "distance", "weather_severity", "passengers"]:
        df[c] = pd.to_numeric(df[c], errors="coerce"); df[c] = df[c].fillna(df[c].median())
    df["cancelled"] = df.cancelled.astype(int)
    if "is_synthetic" not in df: df["is_synthetic"] = False
    rep["rows_out"] = len(df); return df.reset_index(drop=True), rep

def load():
    os.makedirs("data", exist_ok=True)
    if not os.path.exists(DATA):
        synthetic().to_csv(DATA, index=False)
        json.dump({"name": "built-in synthetic", "is_synthetic": True}, open(META, "w"))
    df, _ = validate_clean(pd.read_csv(DATA)); return df
