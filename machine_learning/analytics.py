import numpy as np, pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.linear_model import LinearRegression

def _design(idx, t0):
    t = (idx-t0).days.values; X = pd.DataFrame({"t": t}, index=idx)
    for k in range(7): X[f"d{k}"] = (idx.dayofweek == k).astype(int)
    X["s"], X["c"] = np.sin(2*np.pi*idx.dayofyear/365), np.cos(2*np.pi*idx.dayofyear/365); return X

def forecast(df, horizon=60, hold=60):
    s = df.assign(d=pd.to_datetime(df.flight_date)).groupby("d").passengers.sum().asfreq("D").fillna(0)
    tr, te = s[:-hold], s[-hold:]; t0 = s.index[0]
    m = LinearRegression().fit(_design(tr.index, t0), tr); p = m.predict(_design(te.index, t0))
    naive = s.shift(7)[-hold:]                                    # seasonal-naive baseline
    mape = lambda a, f: float(np.mean(np.abs((a-f)/a.replace(0, np.nan)).dropna())*100)
    met = lambda f: {"MAE": float(np.mean(np.abs(te-f))), "RMSE": float(np.sqrt(np.mean((te-f)**2))), "MAPE": mape(te, pd.Series(f, index=te.index))}
    m2 = LinearRegression().fit(_design(s.index, t0), s); fi = pd.date_range(s.index[-1]+pd.Timedelta(days=1), periods=horizon)
    fc = m2.predict(_design(fi, t0)); sd = float(np.std(te-p))
    peaks = pd.Series(fc, index=fi).nlargest(5)
    return {"history": {"date": s.index.strftime("%Y-%m-%d").tolist(), "y": s.tolist()},
            "forecast": {"date": fi.strftime("%Y-%m-%d").tolist(), "y": fc.round(0).tolist(), "lo": (fc-1.96*sd).round(0).tolist(), "hi": (fc+1.96*sd).round(0).tolist()},
            "metrics": {"model": met(p), "seasonal_naive": met(naive.values)},
            "peaks": {k.strftime("%Y-%m-%d"): float(v) for k, v in peaks.items()},
            "note": "Daily passenger sums of the loaded dataset; trend + weekly + annual seasonality regression, held-out last %d days." % hold}

def anomalies(df, top=15):
    d = df.assign(date=pd.to_datetime(df.flight_date).dt.date)
    g = d.groupby(["origin", "date"]).agg(flights=("airline", "size"), cancel_rate=("cancelled", "mean"),
                                         avg_delay=("arr_delay", "mean"), pax=("passengers", "sum")).fillna(0).reset_index()
    F = g[["flights", "cancel_rate", "avg_delay", "pax"]]
    g["score"] = -IsolationForest(n_estimators=200, contamination=0.01, random_state=42).fit(F).score_samples(F)
    for c in F:   # robust z-score (median/MAD) per airport
        grp = g.groupby("origin")[c]; med, mad = grp.transform("median"), grp.transform(lambda x: (x-x.median()).abs().median())+1e-9
        g[f"z_{c}"] = (g[c]-med)/(1.4826*mad)
    g["reason"] = g[[f"z_{c}" for c in F]].abs().idxmax(axis=1).str[2:]
    out = g.nlargest(top, "score"); out["date"] = out.date.astype(str)
    return out[["origin", "date", "flights", "cancel_rate", "avg_delay", "pax", "score", "reason"]].round(3).to_dict("records")
