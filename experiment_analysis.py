"""A/B test of night free delivery (intention-to-treat, per assigned user), plus bonus analyses."""
import json
import numpy as np, pandas as pd
from scipy import stats
import statsmodels.formula.api as smf
from statsmodels.stats.multitest import multipletests
from statsmodels.stats.proportion import proportions_ztest, confint_proportions_2indep
from analysis import load
from data_cleaning import DATA, REP, LAUNCH

T, C = "free_delivery", "control"

def users():
    o, sn = load()
    u = pd.read_csv(DATA / "customers_clean.csv").set_index("customer_id")
    p, pre = o[o.post], o[~o.post]
    nt = p[p.night]
    def add(name, s): u[name] = s.reindex(u.index).fillna(0)
    add("night_orders", nt.groupby("customer_id").size())
    add("orders", p.groupby("customer_id").size())
    add("day_orders", p[~p.night].groupby("customer_id").size())
    add("gmv", p.groupby("customer_id").gmv.sum())
    add("night_gmv", nt.groupby("customer_id").gmv.sum())
    u["var_cm"] = 0.0
    var = p.assign(v=p.net_revenue - p.rider_cost - p.packaging_cost)
    add("var_cm", var.groupby("customer_id").v.sum())
    add("cm_alloc", p.groupby("customer_id").cm.sum())
    add("cm_after_refunds", var.assign(v=var.v - var.refund).groupby("customer_id").v.sum())
    add("pre_orders", pre.groupby("customer_id").size())
    add("pre_gmv", pre.groupby("customer_id").gmv.sum())
    u["tenure_days"] = (LAUNCH - pd.to_datetime(u.signup_date)).dt.days
    u["converted"] = (u.orders > 0).astype(int)
    u["night_converted"] = (u.night_orders > 0).astype(int)
    return o, u

def diff_means(u, col):
    a, b = u.loc[u.experiment_group == T, col], u.loc[u.experiment_group == C, col]
    r = stats.ttest_ind(a, b, equal_var=False); ci = r.confidence_interval()
    sd = np.sqrt((a.var() + b.var()) / 2)
    return dict(treatment=a.mean(), control=b.mean(), diff=a.mean() - b.mean(), ci_low=ci.low, ci_high=ci.high,
                p=r.pvalue, effect_size=(a.mean() - b.mean()) / sd, n_t=len(a), n_c=len(b), test="Welch t-test (effect = Cohen d)")

def diff_prop(u, col):
    g = u.groupby("experiment_group")[col].agg(["sum", "count"])
    (x1, n1), (x0, n0) = g.loc[T], g.loc[C]
    p = proportions_ztest([x1, x0], [n1, n0])[1]
    lo, hi = confint_proportions_2indep(x1, n1, x0, n0, method="wald")
    h = 2 * (np.arcsin(np.sqrt(x1 / n1)) - np.arcsin(np.sqrt(x0 / n0)))
    return dict(treatment=x1 / n1, control=x0 / n0, diff=x1 / n1 - x0 / n0, ci_low=lo, ci_high=hi, p=p,
                effect_size=h, n_t=int(n1), n_c=int(n0), test="Two-proportion z-test (effect = Cohen h)")

def diff_ratio(u, num, den):
    """Order-level ratio (e.g. AOV) with users as the unit: delta method."""
    out = {}
    for g in (T, C):
        d = u[u.experiment_group == g]; x, y = d[num].to_numpy(), d[den].to_numpy()
        r = x.sum() / y.sum(); se = np.std(x - r * y, ddof=1) / (y.mean() * np.sqrt(len(d)))
        out[g] = (r, se, int((y > 0).sum()))
    d = out[T][0] - out[C][0]; se = np.hypot(out[T][1], out[C][1])
    return dict(treatment=out[T][0], control=out[C][0], diff=d, ci_low=d - 1.96 * se, ci_high=d + 1.96 * se,
                p=2 * stats.norm.sf(abs(d / se)), effect_size=np.nan, n_t=out[T][2], n_c=out[C][2],
                test="Delta-method z-test, clustered by user (n = ordering users)")

def run():
    o, u = users()
    bal = []
    for col in ["tenure_days", "pre_orders", "pre_gmv"]:
        r = diff_means(u, col); bal.append(dict(attribute=col, free_delivery=r["treatment"], control=r["control"], smd=r["effect_size"], p=r["p"]))
    for city in sorted(u.city.unique()):
        r = diff_prop(u.assign(x=(u.city == city).astype(int)), "x")
        bal.append(dict(attribute=f"share {city}", free_delivery=r["treatment"], control=r["control"], smd=r["effect_size"], p=r["p"]))
    srm = stats.chisquare(u.experiment_group.value_counts()).pvalue
    city_p = stats.chi2_contingency(pd.crosstab(u.city, u.experiment_group))[1]
    effects = {
        "Night orders per assigned user": diff_means(u, "night_orders"),
        "Night conversion (1+ night order)": diff_prop(u, "night_converted"),
        "Overall conversion (1+ order)": diff_prop(u, "converted"),
        "All orders per assigned user": diff_means(u, "orders"),
        "Day orders per assigned user": diff_means(u, "day_orders"),
        "Night AOV (Rs)": diff_ratio(u, "night_gmv", "night_orders"),
        "Overall AOV (Rs)": diff_ratio(u, "gmv", "orders"),
        "GMV per assigned user (Rs)": diff_means(u, "gmv"),
        "Variable CM per user (Rs, before store cost)": diff_means(u, "var_cm"),
        "CM per user after allocated store cost (Rs)": diff_means(u, "cm_alloc"),
        "Variable CM less refunds per user (Rs)": diff_means(u, "cm_after_refunds")}
    eff = pd.DataFrame(effects).T.rename_axis("metric").reset_index()
    eff["p_holm"] = multipletests(eff.p.astype(float), method="holm")[1]
    eff["lift_pct"] = 100 * eff["diff"].astype(float) / eff.control.astype(float).abs()

    # weekly night orders per assigned user, and novelty test
    size = u.experiment_group.value_counts()
    nt = o[o.post & o.night]
    cnt = nt.groupby(["customer_id", "week"]).size().unstack(fill_value=0).reindex(index=u.index, columns=range(9, 17), fill_value=0)
    weekly = []
    for w in range(9, 17):
        r = diff_means(u.assign(x=cnt[w]), "x")
        weekly.append(dict(week=w, free_delivery=r["treatment"], control=r["control"], diff=r["diff"], ci_low=r["ci_low"],
                           ci_high=r["ci_high"], lift_pct=100 * r["diff"] / r["control"], p=r["p"]))
    weekly = pd.DataFrame(weekly)
    u2 = u.assign(early=cnt[[9, 10]].sum(axis=1) / 2, late=cnt[[15, 16]].sum(axis=1) / 2)
    u2["change"] = u2.late - u2.early
    early, late, change = (diff_means(u2, c) for c in ["early", "late", "change"])
    slope = smf.wls("lift_pct ~ week", weekly, weights=np.ones(len(weekly))).fit()
    novelty = dict(early_lift_pct=100 * early["diff"] / early["control"], late_lift_pct=100 * late["diff"] / late["control"],
                   late_diff=late["diff"], late_p=late["p"], change_in_diff=change["diff"], change_ci=[change["ci_low"], change["ci_high"]],
                   change_p=change["p"], lift_slope_per_week=slope.params["week"], slope_p=slope.pvalues["week"])

    # Bonus 1: do night adopters also order more by day? (correlational)
    u["pre_w"] = u.pre_orders / 8; u["post_day_w"] = u.day_orders / 8
    adopt = u.groupby("night_converted")[["pre_w", "post_day_w"]].mean()
    d = u.post_day_w - u.pre_w
    a, b = d[u.night_converted == 1], d[u.night_converted == 0]
    r = stats.ttest_ind(a, b, equal_var=False)
    night_day = dict(adopters_pre=adopt.loc[1, "pre_w"], adopters_post_day=adopt.loc[1, "post_day_w"],
                     others_pre=adopt.loc[0, "pre_w"], others_post_day=adopt.loc[0, "post_day_w"],
                     did=a.mean() - b.mean(), ci=list(r.confidence_interval()), p=r.pvalue)

    # Bonus 2: 4-week forecast. Log-linear trend on 8 weekly totals, 2-week holdout
    y = nt.groupby("week").size(); x = y.index.to_numpy(float)
    b1, b0 = np.polyfit(x[:6], np.log(y.values[:6]), 1)
    mape_trend = float(np.mean(np.abs(np.exp(b0 + b1 * x[6:]) / y.values[6:] - 1)) * 100)
    mape_flat = float(np.mean(np.abs(y.values[4:6].mean() / y.values[6:] - 1)) * 100)
    base = float(y.values[-4:].mean()); sd = float(y.values[-4:].std(ddof=1))
    mape_base = float(np.mean(np.abs(y.values[2:6].mean() / y.values[6:] - 1)) * 100)
    forecast = dict(method="Mean of last 4 weeks (flat)", weekly=[dict(week=w, orders=base, low=base - 2 * sd, high=base + 2 * sd) for w in range(17, 21)],
                    holdout_mape_flat4=mape_base, holdout_mape_loglinear=mape_trend, holdout_mape_last2=mape_flat)

    # Night economics: per store, break-even, promo scenarios
    _, sn = load()
    p = o[o.post & o.night]
    vc = float((p.net_revenue - p.rider_cost - p.packaging_cost).mean())
    store = p.assign(v=p.net_revenue - p.rider_cost - p.packaging_cost).groupby("store_id").agg(orders=("v", "size"), var_cm=("v", "sum"))
    store = store.join(sn.groupby("store_id").agg(city=("city", "first"), store_cost=("cost", "sum")))
    store["night_cm"] = store.var_cm - store.store_cost; store["cm_per_order"] = store.night_cm / store.orders
    store["orders_per_night"] = store.orders / 56
    store.sort_values("night_cm").round(2).to_csv(REP / "store_night_economics.csv")
    by_g = p.assign(v=p.net_revenue - p.rider_cost - p.packaging_cost).groupby("experiment_group").v.mean().to_dict()
    scen = {}
    for g in (C, T):
        m = u[u.experiment_group == g]
        scen[g] = float((m.var_cm.mean() * len(u) - sn.cost.sum()))
    econ = dict(var_cm_per_night_order=vc, var_cm_by_group=by_g, breakeven_orders_per_store_night=2300 / vc,
                actual_orders_per_store_night=len(p) / len(sn), total_night_cm=float(p.cm.sum()),
                total_night_cm_after_refunds=float(p.cm.sum() - p.refund.sum()), scenario_all_users_8w=scen)

    pd.DataFrame(bal).to_csv(REP / "experiment_balance.csv", index=False)
    eff.to_csv(REP / "experiment_effects.csv", index=False)
    weekly.to_csv(REP / "experiment_weekly.csv", index=False)
    J = dict(srm_p=srm, city_p=city_p, novelty=novelty, night_day=night_day, forecast=forecast, economics=econ)
    (REP / "experiment.json").write_text(json.dumps(J, indent=1, default=float))
    print(pd.DataFrame(bal).to_string(index=False)); print(eff.drop(columns="test").to_string(index=False))
    print(weekly.to_string(index=False)); print(json.dumps(J, indent=1, default=float)); print(store.sort_values("night_cm").round(1).to_string())

if __name__ == "__main__":
    run()
