"""Answer the 12 questions (SQL), cross-check in pandas, build unit economics. Run: python analysis.py"""
import json, sqlite3
import numpy as np, pandas as pd
from data_cleaning import ROOT, DATA, REP, RAW

def load():
    return pd.read_parquet(DATA / "orders_clean.parquet"), pd.read_csv(DATA / "store_nights.csv")

def economics(o, sn, by):
    """Unit economics by column(s). Zero-order store-night cost is added to its city/week."""
    g = o.groupby(by).agg(orders=("order_id", "size"), gmv=("gmv", "sum"), discount=("discount", "sum"),
        delivery_fee=("delivery_fee", "sum"), net_revenue=("net_revenue", "sum"), rider_cost=("rider_cost", "sum"),
        packaging_cost=("packaging_cost", "sum"), night_store_cost=("night_cost", "sum"), refunds=("refund", "sum"), cm=("cm", "sum"))
    g["cm_per_order"] = g.cm / g.orders
    g["cm_after_refunds_per_order"] = (g.cm - g.refunds) / g.orders
    return g.reset_index()

def pandas_answers(o, sn):
    raw = pd.read_csv(RAW / "orders.csv")
    p = o[o.post]; nd = [True, False]
    per = lambda f: [round(float(f(p[p.night == k])), 2) for k in nd]
    store = sn.groupby("city").cost.sum()
    night = p[p.night]
    city7 = ((night.groupby("city").apply(lambda d: (d.net_revenue - d.rider_cost - d.packaging_cost).sum()) - store) / night.groupby("city").size()).sort_values()
    c = night.groupby("customer_id").size()
    ex = pd.read_csv(RAW / "experiment_assignment.csv").experiment_group.value_counts()
    rate = night.experiment_group.value_counts() / ex
    return {1: len(o), 2: (p.gmv - p.refund).groupby(p.city).sum().sort_values(ascending=False).round(2).to_dict(),
        3: round(float(100 * p.night.mean()), 2), 4: per(lambda d: d.gmv.mean()), 5: per(lambda d: 100 * d.on_time.mean()),
        6: per(lambda d: (d.net_revenue.sum() - d.rider_cost.sum() - d.packaging_cost.sum() - (sn.cost.sum() if d.night.all() else 0)) / len(d)),
        7: city7.index[0], 8: round(float(100 * (c >= 2).mean()), 2),
        9: [round(float(100 * p[p.night == k].refund.sum() / p[p.night == k].gmv.sum()), 3) for k in nd],
        10: int(raw.order_id.duplicated().sum()), 11: int(raw.created_at.str.endswith("Z").sum()),
        12: round(float(100 * (rate["free_delivery"] / rate["control"] - 1)), 2)}

def run():
    o, sn = load()
    db = sqlite3.connect(DATA / "zippto.db")
    sql = {i: (ROOT / f"sql/question_{i:02d}.sql").read_text() for i in range(1, 13)}
    res = {i: pd.read_sql(q, db) for i, q in sql.items()}
    py = pandas_answers(o, sn)
    from_sql = {1: int(res[1].iat[0, 0]), 2: dict(zip(res[2].city, res[2].net_gmv)), 3: res[3].night_share_pct[0],
        4: res[4].aov.tolist(), 5: res[5].on_time_pct.tolist(), 6: res[6].cm_per_order.tolist(), 7: res[7].city[0],
        8: res[8].night_repeat_pct[0], 9: res[9].refund_rate_pct.tolist(), 10: int(res[10].iat[0, 0]),
        11: int(res[11].iat[0, 0]), 12: res[12].lift_pct.iat[0]}
    checks = {}
    for i in range(1, 13):
        a, b = from_sql[i], py[i]
        if isinstance(a, dict): ok = list(a) == list(b) and np.allclose(list(a.values()), list(b.values()), atol=0.02)
        elif isinstance(a, str): ok = a == b
        else: ok = np.allclose(a, b, atol=0.011)
        checks[i] = bool(ok)
    assert all(checks.values()), f"SQL/pandas mismatch: {checks}"
    out = {str(i): r.to_dict("records") for i, r in res.items()}
    (REP / "answers.json").write_text(json.dumps(out, indent=1, default=float))
    p = o[o.post].copy()
    p["period"] = np.where(p.night, "Night", "Day")
    p["hour_band"] = pd.cut(p.hour, [-1, 3, 11, 16, 21, 23], labels=["00-04 Night", "04-12 Morning", "12-17 Afternoon", "17-22 Evening", "22-24 Late"]).astype(str)
    for name, by in {"period": "period", "city": ["city", "period"], "week": ["week", "period"], "hour_band": "hour_band", "hour": "hour"}.items():
        t = economics(p, sn, by)
        empty = sn[sn.orders == 0]
        assert np.isclose(t.night_store_cost.sum() + empty.cost.sum(), sn.cost.sum())
        t.round(2).to_csv(REP / f"economics_{name}.csv", index=False)
    print("All 12 answers match between SQL and pandas.")
    for i, r in res.items(): print(f"\nQ{i}\n{r.to_string(index=False)}")
    print("\nStore-nights:", len(sn), "with zero orders:", int((sn.orders == 0).sum()), "cost:", sn.cost.sum())
    for f in ["period", "city", "hour_band", "week"]:
        print(pd.read_csv(REP / f"economics_{f}.csv").to_string(index=False))
    db.close()

if __name__ == "__main__":
    run()
