"""Clean the raw Zippto files. Run: python data_cleaning.py"""
import json, sqlite3
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).parent
RAW, DATA, REP = ROOT / "data/raw", ROOT / "data", ROOT / "reports"
LAUNCH = pd.Timestamp("2026-09-28")          # IST
START = pd.Timestamp("2026-08-03")           # week 1 Monday
CITY = {"mumbai": "Mumbai", "bombay": "Mumbai", "bengaluru": "Bengaluru", "bangalore": "Bengaluru",
        "blr": "Bengaluru", "gurugram": "Gurugram", "gurgaon": "Gurugram", "hyderabad": "Hyderabad", "hyd": "Hyderabad"}

def clean():
    raw = pd.read_csv(RAW / "orders.csv")
    stores = pd.read_csv(RAW / "stores.csv")
    customers = pd.read_csv(RAW / "customers.csv")
    exp = pd.read_csv(RAW / "experiment_assignment.csv")
    costs = json.loads((RAW / "cost_sheet.json").read_text())
    rider = pd.read_csv(RAW / "cost_rider_by_hour.csv")
    log = []
    def note(issue, rows, method, remaining): log.append((issue, int(rows), method, int(remaining)))

    o = raw.copy()
    n = len(o)
    note("Raw orders.csv", n, "Loaded as delivered", n)
    # 1. timestamps: 'Z' suffix = UTC (all legacy_pos); naive = IST (all app)
    utc = o.created_at.str.endswith("Z")
    ts = pd.to_datetime(o.created_at.str.rstrip("Z"), format="ISO8601")
    o["ts"] = ts + pd.to_timedelta(np.where(utc, 330, 0), unit="m")
    note("UTC timestamps (legacy_pos)", utc.sum(), "Added 5h30m to convert to IST", n)
    # 2. city spellings
    fixed = o.city.str.strip().str.lower().map(CITY)
    assert fixed.notna().all(), "unmapped city"
    note("Inconsistent city spellings", (fixed != o.city).sum(), "Trimmed, lower-cased, mapped to 4 cities", n)
    o["city"] = fixed
    assert (o.city == o.store_id.map(stores.set_index("store_id").city)).all()
    # 3. duplicates: same order_id (refund rows carry an '-R' suffix). Verify copies agree first
    cols = ["customer_id","store_id","rider_id","status","gmv","discount","delivery_fee","promised_minutes","delivered_minutes","is_test","ts","promo_code","city"]
    assert (o.groupby("order_id")[cols].nunique(dropna=False) <= 1).all().all(), "conflicting duplicates"
    dup = o.order_id.duplicated()
    n -= dup.sum()
    note("Duplicate rows (app + legacy_pos copies)", dup.sum(), f"Kept one row per order_id ({(dup & (o.status=='REFUNDED')).sum()} of these are repeated refund rows)", n)
    o = o[~dup]
    # 4. test orders
    test = o.is_test
    assert (o.loc[test, "customer_id"] == "C_TEST_QA").all() and (o.loc[test, "gmv"] == 1).all()
    n -= test.sum()
    note("Test orders (is_test, customer C_TEST_QA, GMV Rs 1)", test.sum(), "Removed: not real demand", n)
    o = o[~test]
    # 5. refunds
    ref = o[o.status == "REFUNDED"]
    n -= len(ref)
    note("Refunds stored as negative rows", len(ref), "Moved to refunds table and summed onto the original order", n)
    o = o[o.status != "REFUNDED"]
    amt = (-ref.gmv).groupby(ref.order_id.str.removesuffix("-R")).sum()
    assert amt.index.isin(o.order_id[o.status == "DELIVERED"]).all(), "orphan refund"
    # 6. cancelled
    canc = o.status != "DELIVERED"
    n -= canc.sum()
    note("Cancelled orders (no delivery time)", canc.sum(), "Excluded from delivered-order analysis", n)
    o = o[~canc].copy()
    # 7. validity checks (flag, do not drop)
    bad = (o.gmv <= 0) | (o.delivered_minutes <= 0) | o.delivered_minutes.isna() | (o.discount > o.gmv) | (o.discount < 0)
    assert not bad.any(), "invalid rows found: review before analysis"
    note("Invalid records among delivered orders", bad.sum(), "Checked GMV, discount, delivery time: none found", n)
    note("Missing promo_code (delivered)", o.promo_code.isna().sum(), "Kept: blank means no promo used", n)

    o["refund"] = o.order_id.map(amt).fillna(0.0)
    o["hour"] = o.ts.dt.hour
    o["night"] = o.hour < 4
    o["post"] = o.ts >= LAUNCH
    o["week"] = ((o.ts - START).dt.days // 7) + 1
    assert o.week.between(1, 16).all()
    o["on_time"] = o.delivered_minutes <= o.promised_minutes
    o = o.merge(exp[["customer_id", "experiment_group"]], on="customer_id", how="left")
    assert o.experiment_group.notna().all()
    o["net_revenue"] = costs["gross_margin_on_goods"] * (o.gmv - o.discount) + o.delivery_fee
    o["rider_cost"] = o.hour.map(rider.set_index("hour").rider_cost_per_order)
    o["packaging_cost"] = costs["packaging_cost_per_order"]
    # night store cost: night-enabled stores x every night since launch
    nights = pd.date_range(LAUNCH, o.ts.max().normalize())
    sn = pd.MultiIndex.from_product([stores.store_id[stores.night_enabled], nights], names=["store_id", "night_date"]).to_frame(index=False)
    o["night_date"] = o.ts.dt.normalize()
    k = ["store_id", "night_date"]
    cnt = o[o.night & o.post].groupby(k).size().rename("orders").reset_index()
    sn = sn.merge(cnt, on=k, how="left").fillna({"orders": 0})
    sn["cost"] = costs["night_store_cost_per_store_per_night_inr"]
    sn = sn.merge(stores[["store_id", "city"]], on="store_id")
    sn["week"] = ((sn.night_date - START).dt.days // 7) + 1
    per = sn[sn.orders > 0].assign(night_cost=lambda d: d.cost / d.orders)[k + ["night_cost"]]
    o = o.merge(per, on=k, how="left")
    o.loc[~(o.night & o.post), "night_cost"] = 0.0
    assert o.night_cost.notna().all()
    assert np.isclose(o.night_cost.sum() + sn.loc[sn.orders == 0, "cost"].sum(), sn.cost.sum())
    o["cm"] = o.net_revenue - o.rider_cost - o.packaging_cost - o.night_cost
    o = o.drop(columns=["source_system", "status", "is_test", "created_at", "rider_id"])
    quality = pd.DataFrame(log, columns=["Issue", "Rows affected", "Cleaning method", "Rows remaining"])

    o.to_parquet(DATA / "orders_clean.parquet", index=False)
    sn.to_csv(DATA / "store_nights.csv", index=False)
    customers.merge(exp, on="customer_id").to_csv(DATA / "customers_clean.csv", index=False)
    quality.to_csv(REP / "data_quality.csv", index=False)
    db = sqlite3.connect(DATA / "zippto.db")
    raw.to_sql("orders_raw", db, index=False, if_exists="replace")
    s = o.copy(); s["ts"] = s.ts.astype(str); s["night_date"] = s.night_date.dt.strftime("%Y-%m-%d")
    s.to_sql("orders", db, index=False, if_exists="replace")
    sn.assign(night_date=sn.night_date.dt.strftime("%Y-%m-%d")).to_sql("store_nights", db, index=False, if_exists="replace")
    exp.to_sql("experiment", db, index=False, if_exists="replace")
    db.execute("create index i_o on orders(post, night)"); db.commit(); db.close()
    return quality

if __name__ == "__main__":
    print(clean().to_string(index=False))
