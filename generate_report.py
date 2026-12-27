"""Build the final report and CFO memo from analysis outputs. Run: python generate_report.py"""
import json
from xml.sax.saxutils import escape
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, Image, Preformatted
from analysis import load
from data_cleaning import ROOT, REP

NAVY, GREEN = colors.HexColor("#0F2747"), colors.HexColor("#059669")
ss = getSampleStyleSheet()
for n in ("Title", "Heading1", "Heading2"): ss[n].textColor = NAVY
B = ParagraphStyle("b", parent=ss["BodyText"], fontSize=9.5, leading=13)
S = ParagraphStyle("s", parent=B, fontSize=7.5, leading=9.5)
CODE = ParagraphStyle("c", fontName="Courier", fontSize=7.2, leading=8.8)
P = lambda t, st=B: Paragraph(t, st)
H = lambda t, lv=1: Paragraph(t, ss[f"Heading{lv}"])
bl = lambda items, st=B: [Paragraph(i, st, bulletText="•") for i in items]

def tbl(rows, widths=None, st=S):
    data = [[P(f"<b>{escape(str(c))}</b>" if i == 0 else escape(str(c)), st) for c in r] for i, r in enumerate(rows)]
    t = Table(data, colWidths=[w * mm for w in widths] if widths else None, repeatRows=1)
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), .4, colors.HexColor("#CBD5E1")), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#D1FAE5")), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    return t

def fig(name, draw):
    f, ax = plt.subplots(figsize=(7, 2.6)); draw(ax); ax.spines[["top", "right"]].set_visible(False)
    f.tight_layout(); path = REP / f"{name}.png"; f.savefig(path, dpi=160); plt.close(f)
    return Image(str(path), width=175 * mm, height=65 * mm)

def scenarios(o, sn):
    """Illustrative 8-week night CM by city: control-group behaviour for everyone (no free delivery)."""
    p = o[o.post & o.night].assign(v=lambda d: d.net_revenue - d.rider_cost - d.packaging_cost)
    u = pd.read_csv(ROOT / "data/customers_clean.csv"); c = p[p.experiment_group == "control"]; out = {}
    for city in sorted(p.city.unique()):
        cc = c[c.city == city]; cu = u[u.city == city]
        n = len(cc) / (cu.experiment_group == "control").sum() * len(cu); V = cc.v.mean(); cost = sn[sn.city == city].cost.sum()
        out[city] = dict(now=p[p.city == city].v.sum() - cost, nopromo=n * V - cost, half=n * V - cost / 2,
                         half80=.8 * n * V - cost / 2, breakeven=(cost / 2) / (n * V))
    return out

def build():
    o, sn = load()
    A = json.loads((REP / "answers.json").read_text()); J = json.loads((REP / "experiment.json").read_text())
    dq = pd.read_csv(REP / "data_quality.csv"); eff = pd.read_csv(REP / "experiment_effects.csv").set_index("metric")
    wk = pd.read_csv(REP / "experiment_weekly.csv"); bal = pd.read_csv(REP / "experiment_balance.csv")
    eco = {k: pd.read_csv(REP / f"economics_{k}.csv") for k in ["period", "city", "week", "hour_band", "hour"]}
    E, N, sc = J["economics"], J["novelty"], scenarios(o, sn)
    night = A["6"][0]; day = A["6"][1]
    city2 = ", ".join(f"{r['city']} Rs {r['net_gmv']/1e6:.2f}M" for r in A["2"])
    e1, e9, vc = A["12"][0], A["9"], eff.loc["Variable CM less refunds per user (Rs)"]
    v = eff.loc["Variable CM per user (Rs, before store cost)"]

    Q = ["Delivered orders after cleaning (16 weeks)", "Net GMV by city since launch", "Night share of orders", "AOV: night / day",
         "On-time %: night / day", "CM per order: night / day", "Most negative night-CM city", "Night repeat rate", "Refund rate: night / day",
         "Duplicate rows removed", "Raw rows stamped in UTC", "Night orders per assigned user (free / control), lift"]
    ans = [f"{A['1'][0]['delivered_orders']:,}", city2, f"{A['3'][0]['night_share_pct']}%", f"Rs {A['4'][0]['aov']} / Rs {A['4'][1]['aov']}",
           f"{A['5'][0]['on_time_pct']}% / {A['5'][1]['on_time_pct']}%", f"Rs {night['cm_per_order']} / Rs {day['cm_per_order']}",
           f"{A['7'][0]['city']} (Rs {A['7'][0]['night_cm_per_order']})", f"{A['8'][0]['night_repeat_pct']}%",
           f"{e9[0]['refund_rate_pct']}% / {e9[1]['refund_rate_pct']}%", f"{A['10'][0]['duplicate_rows_removed']:,}", f"{A['11'][0]['utc_rows']:,}",
           f"{e1['night_orders_per_user']} / {A['12'][1]['night_orders_per_user']}, +{e1['lift_pct']}%"]
    why = [f"Unique delivered, non-test order_ids. Refunded orders remain delivered orders.",
           "Delivered GMV less linked refunds, post-launch, ranked high to low. Discounts are not deducted (question says GMV minus refunds).",
           f"{A['3'][0]['night_orders']:,} night orders of {A['3'][0]['orders']:,}.", "Mean gross GMV per delivered order, post-launch.",
           "On time means delivered_minutes at or below promised_minutes.", "22% of (GMV - discount) + delivery fee - rider - packaging - night store cost. Refunds are not deducted here (see Unit economics).",
           "City variable margin less that city's full night store cost, divided by its night orders.",
           f"{A['8'][0]['repeaters']:,} of {A['8'][0]['night_customers']:,} night customers placed 2+ night orders.",
           "Refunded GMV (attributed to the original order's time and city) / GMV.",
           f"Extra rows per order_id: {A['10'][0]['of_which_order_rows']:,} order rows and {A['10'][0]['of_which_refund_rows']} refund rows.",
           "created_at ending in Z, counted before any removal (all legacy_pos).",
           f"{e1['night_orders']:,}/{e1['assigned_users']:,} vs {A['12'][1]['night_orders']:,}/{A['12'][1]['assigned_users']:,}. All assigned users are in the denominator."]
    check = ["SQL on raw table = pandas pipeline"] + ["SQL = independent pandas calculation (asserted)"] * 8 + ["SQL = pandas; copies verified identical after IST conversion", "SQL = pandas; every Z row is legacy_pos", "SQL = pandas; sample-ratio chi-square p = %.2f" % J["srm_p"]]

    reco = "MODIFY midnight delivery: end night free delivery, keep Bengaluru and Mumbai, and put Gurugram and Hyderabad on a time-boxed restructuring test."
    evidence = [
        f"<b>Night loses money.</b> CM was Rs {E['total_night_cm']/1e3:,.0f}k over 8 weeks (Rs {night['cm_per_order']} per order, vs Rs {day['cm_per_order']} by day); after refunds, Rs {E['total_night_cm_after_refunds']/1e3:,.0f}k. A store-night needs {E['breakeven_orders_per_store_night']:.1f} orders to break even; it averages {E['actual_orders_per_store_night']:.1f}.",
        f"<b>Free delivery was temporary.</b> Night-order lift was {wk.lift_pct.iloc[0]:.1f}% in week 9 and {abs(wk.lift_pct.iloc[-1]) if abs(wk.lift_pct.iloc[-1]) < 0.05 else wk.lift_pct.iloc[-1]:.1f}% in week 16. The average +{e1['lift_pct']}% hides this decay.",
        f"<b>It costs margin.</b> Variable night margin per order was Rs {E['var_cm_by_group']['free_delivery']:.1f} with the offer vs Rs {E['var_cm_by_group']['control']:.1f} without. Variable CM less refunds per assigned user was Rs {abs(vc['diff']):.2f} lower (95% CI {vc.ci_low:.2f} to {vc.ci_high:.2f}; Holm p = {vc.p_holm:.3f})."]
    cityrows = [["City", "Now", "No free delivery", "+ half the night stores, all demand kept", "Same, 80% kept", "Demand needed to break even"]] + [
        [c, f"{d['now']/1e3:,.0f}k", f"{d['nopromo']/1e3:,.0f}k", f"{d['half']/1e3:,.0f}k", f"{d['half80']/1e3:,.0f}k", f"{100*d['breakeven']:.0f}%"] for c, d in sc.items()]
    cw = [28, 22, 26, 40, 26, 32]
    memo = [H("CFO Memo: Zippto midnight delivery"), P("To: CFO, Zippto &nbsp;|&nbsp; Data: 28 Sep to 22 Nov 2026 &nbsp;|&nbsp; All money in Rs"),
        H("Recommendation", 2), P(f"<b>{reco}</b>"), H("Evidence", 2), *bl(evidence),
        H("Are night orders profitable?", 2), P("No. They are positive before store costs (Rs %.1f per order) but not after the Rs 2,300 nightly store cost. All four cities are negative." % E["var_cm_per_night_order"]),
        H("City priority (illustrative 8-week night CM)", 2), tbl(cityrows, cw),
        P("Protect Bengaluru first, then Mumbai (about break-even without free delivery). Halving stores also helps them on paper, but test in the weak cities first. In Gurugram and Hyderabad, test 2 night stores instead of 4; stop night service there if retained demand stays below the break-even share. Scenarios assume control-group behaviour and are not tested results.", S),
        H("Free delivery", 2), P("Stop it for night orders. Keep a holdout so the effect of withdrawal can be measured."),
        H("Main risks", 2), *bl(["Night customers may order less by day if night service is withdrawn; this data cannot measure that.",
            "Fewer stores mean longer trips: on-time delivery, rider cost and capacity may worsen.", "Removing an offer may behave differently from never receiving it. Only 8 weeks of data exist."]),
        H("Next steps", 2), *bl(["Week 0: end night free delivery; keep a 10% holdout.", "Weeks 1-4: consolidation test in one city first; track demand kept, on-time %, refunds and day orders.",
            f"Week 4: scale, or exit night in Gurugram and Hyderabad. Investigate the night refund rate ({e9[0]['refund_rate_pct']}% vs {e9[1]['refund_rate_pct']}%)."])]

    def doc(name, story, m=16):
        d = SimpleDocTemplate(str(REP / name), pagesize=A4, leftMargin=m * mm, rightMargin=m * mm, topMargin=12 * mm, bottomMargin=12 * mm, title=name)
        d.build(story); return d.page
    assert doc("CFO_Memo.pdf", list(memo)) == 1, "memo must be one page"

    def bars(df, x, y, title, color="#059669"):
        def d(ax): ax.bar(df[x].astype(str), df[y], color=color); ax.set_title(title); ax.axhline(0, color="black", lw=.6)
        return d
    def weekly(ax):
        ax.plot(wk.week, wk.lift_pct, marker="o", color="#059669"); ax.axhline(0, color="black", lw=.6); ax.set_title("Free-delivery lift in night orders per assigned user (%)")

    s = [Spacer(1, 60 * mm), P("Zippto Night Owl", ss["Title"]), P("Are late-night orders making or losing money?", ss["Heading2"]),
         P("AccioJob Data Analyst (Gen AI), Round 2 Build Challenge<br/>Dataset v1.1, 3 August to 22 November 2026"), PageBreak(),
         H("1. Executive summary"), P(f"<b>{reco}</b>"), *bl(evidence), P("Margin figures follow cost_sheet.json: net revenue = 22% x (GMV - discount) + delivery fee."),
         H("2. Business problem"), P("Zippto launched 00:00-04:00 delivery on 28 September 2026. The question is whether these orders add margin after rider, packaging and night store costs, and whether free delivery creates lasting demand."),
         H("3. Dataset description"), tbl([["File", "Content"], ["orders.csv", "340,249 raw rows: orders, refunds, duplicates and test orders"], ["customers.csv", "42,000 customers: city, signup date"],
            ["stores.csv", "28 stores, 16 night-enabled"], ["riders.csv", "240 riders (not needed: costs are by hour)"], ["experiment_assignment.csv", "42,000 assignments dated 28 Sep"],
            ["cost_sheet.json, cost_rider_by_hour.csv", "22% goods margin, Rs 7 packaging, Rs 2,300 per store-night, rider cost by hour"]], [65, 110]),
         H("4. Data cleaning methodology"), *bl(["Timestamps ending in Z are UTC and get +5h30m; others are already IST. The night flag is set after conversion.",
            "Duplicates share an order_id; all business fields were verified identical before keeping one.", "Refund rows (order_id ending -R) are summed onto their original order; none are orphaned.",
            "Week 1 starts Monday 3 August; week 9 starts at launch."]),
         H("5-6. Data cleaning results and data quality report"), tbl([list(dq.columns)] + dq.values.tolist(), [52, 20, 78, 25]),
         P("The first three rows change values, not row counts. Rows with no promo code are normal and are kept.", S), PageBreak(),
         H("7. The 12 business questions"), tbl([["#", "Question", "Answer"]] + [[i + 1, Q[i], ans[i]] for i in range(12)], [8, 65, 102]), Spacer(1, 6)]
    for i in range(12):
        s += [H(f"Q{i+1}. {Q[i]}", 2), P(f"<b>Answer:</b> {escape(ans[i])}<br/><b>Explanation:</b> {escape(why[i])}<br/><b>Validation:</b> {check[i]}")]
    s += [PageBreak(), H("8. SQL queries"), P("Run against data/zippto.db (SQLite), built by data_cleaning.py.")]
    for i in range(1, 13):
        s += [H(f"question_{i:02d}.sql", 2), Preformatted((ROOT / f"sql/question_{i:02d}.sql").read_text(), CODE, maxLineLength=110)]

    cols = ["gmv", "discount", "net_revenue", "rider_cost", "packaging_cost", "night_store_cost", "cm", "cm_per_order"]
    heads = ["GMV", "Discount", "Net rev.", "Rider", "Packaging", "Night store", "CM", "CM/order"]
    def etable(df, keys):
        return tbl([keys + heads] + [[r[k] for k in keys] + [f"{r[c]:,.2f}" if c == "cm_per_order" else f"{r[c]/1e3:,.0f}k" for c in cols] for _, r in df.iterrows()])
    s += [PageBreak(), H("9. Unit economics"), P("Weeks 9-16. Each night-enabled store-night costs Rs 2,300 (16 stores x 56 nights = 896, Rs %s). The cost is split equally over that store-night's delivered night orders (the denominator). A store-night with no orders would be added to the totals; this data has %d such nights." % (f"{sn.cost.sum():,.0f}", (sn.orders == 0).sum())),
          P("Net revenue includes delivery fees, so GMV - discount is not net revenue. Subtracting goods cost matters: using GMV - discount as revenue would overstate margin several times over."),
          H("Night vs day", 2), etable(eco["period"], ["period"]), H("City", 2), etable(eco["city"], ["city", "period"]),
          H("Hour band", 2), etable(eco["hour_band"], ["hour_band"]), H("Week", 2), etable(eco["week"], ["week", "period"]),
          fig("chart_hour", bars(eco["hour"], "hour", "cm", "Contribution margin by hour (Rs)", "#0F2747")),
          P(f"Sensitivity: deducting refunded GMV as well gives night Rs {eco['period'].set_index('period').loc['Night','cm_after_refunds_per_order']} per order and day Rs {eco['period'].set_index('period').loc['Day','cm_after_refunds_per_order']}."),
          P("Implication: the night problem is store utilisation plus higher rider cost (Rs 58 vs Rs 34 in most day hours), not basket size alone.")]
    s += [PageBreak(), H("10. Experiment analysis"), P(f"Intention-to-treat on all assigned users, weeks 9-16. Sample-ratio test p = {J['srm_p']:.2f}; city mix p = {J['city_p']:.2f}."),
          tbl([["Attribute", "Free delivery", "Control", "Std. difference", "p"]] + [[r.attribute, f"{r.free_delivery:.3f}", f"{r.control:.3f}", f"{r.smd:.3f}", f"{r.p:.3f}"] for r in bal.itertuples()], [50, 32, 32, 32, 25]),
          P("Tenure differs with p below 0.01, but the standardised difference (about 0.03) is negligible. Balance on unobserved traits rests on randomisation, which is taken from the challenge description.", S),
          H("11. Statistical findings"),
          tbl([["Metric", "Free", "Control", "Difference (95% CI)", "p / Holm p", "Effect", "n free / control"]] + [
              [m, f"{r.treatment:.4g}", f"{r.control:.4g}", f"{r['diff']:.4g} ({r.ci_low:.4g}, {r.ci_high:.4g})", f"{r.p:.3g} / {r.p_holm:.3g}", "-" if pd.isna(r.effect_size) else f"{r.effect_size:.3f}", f"{r.n_t:,.0f} / {r.n_c:,.0f}"] for m, r in eff.iterrows()], [50, 16, 16, 36, 24, 13, 23]),
          P("Tests: Welch t-test for per-user means (effect = Cohen d), two-proportion z-test for conversion (Cohen h), delta-method z-test clustered by user for AOV. Conversion = at least 1 order per assigned user; no session or visit data exists. CM after allocated store cost is descriptive, because the offer itself changes how cost is allocated."),
          fig("chart_lift", weekly),
          P(f"Novelty: weeks 9-10 lift {N['early_lift_pct']:.1f}%, weeks 15-16 lift {N['late_lift_pct']:.1f}% (p = {N['late_p']:.2f}). The drop in the per-user weekly difference is {abs(N['change_in_diff']):.4f} (p = {N['change_p']:.1e}). Demand was temporary within the observed window; the data cannot show what happens after week 16."),
          P(f"Causal: differences between randomised groups. Extra night orders came without a significant rise in night conversion, so mainly from more orders among people already ordering at night. Scaling the variable CM difference of Rs {v['diff']:.2f} per user suggests a modest 8-week cost, but its Holm-adjusted p is {v.p_holm:.2f}."),
          H("Bonus: do night customers order more by day?", 2)]
    nd, fc = J["night_day"], J["forecast"]
    s += [P(f"Night adopters went from {nd['adopters_pre']:.3f} weekly orders before launch to {nd['adopters_post_day']:.3f} day orders after; others {nd['others_pre']:.3f} to {nd['others_post_day']:.3f}. Difference-in-differences {nd['did']:.4f} (p = {nd['p']:.2f}). No clear evidence either way; adoption is self-selected, so this is correlational."),
          H("Bonus: 4-week night demand forecast", 2), P(f"Weeks 17-20: about {fc['weekly'][0]['orders']:,.0f} night orders per week (rough range {fc['weekly'][0]['low']:,.0f}-{fc['weekly'][0]['high']:,.0f}, +/-2 standard deviations of the last 4 weeks, not a formal interval). Method: flat 4-week mean, holdout error {fc['holdout_mape_flat4']:.1f}% on weeks 15-16 (log-linear trend {fc['holdout_mape_loglinear']:.1f}%, 2-week mean {fc['holdout_mape_last2']:.1f}%). Assumes current offers and stores; 8 weeks cannot show seasonality."),
          PageBreak(), H("12. Dashboard insights"), Image(str(ROOT / "screenshots/dashboard_preview.png"), width=175 * mm, height=175 * 1050 / 1440 * mm),
          *bl([f"Night orders are {A['3'][0]['night_share_pct']}% of orders and weekly night margin is negative in all 8 weeks.", "Night delivery is on time more often than day delivery, so service speed is not the night problem.",
               f"Night AOV is Rs {A['4'][0]['aov']} against Rs {A['4'][1]['aov']} by day."]),
          fig("chart_city", bars(eco["city"][eco["city"].period == "Night"], "city", "cm_per_order", "Night CM per order by city (Rs)", "#0F2747")),
          PageBreak(), H("13. CFO memo"), *memo[1:], PageBreak(),
          H("14. AI judgment"), *bl(["AI wrote the cleaning, SQL, statistics, dashboard and report code and drafted the interpretation.",
              "Verification: each of the 12 answers is computed in SQL and again in pandas, with assertions; duplicates, test orders and refunds are checked by assertions; fixed store cost is reconciled to the total; dashboard filters were exercised with Streamlit's test runner.",
              "Actual mistake: the first exploratory code assumed every timestamp had one format. It failed because UTC rows use 'T' and 'Z' while IST rows use a space. The error message exposed it; the fix strips Z, parses as ISO8601 and then adds 5h30m only to UTC rows.",
              "A judgment call to disclose: the project brief defined net revenue as GMV - discounts, while cost_sheet.json defines it as a 22% goods margin plus delivery fee. The official cost file was followed."]),
          H("15. Final conclusion"), P(f"{reco} Night demand is real and repeated ({A['8'][0]['night_repeat_pct']}% night repeat rate), but the current store footprint does not earn back its nightly cost. The free-delivery effect faded to zero, so it should not be treated as a growth engine.")]
    pages = doc("Zippto_Final_Report.pdf", s)
    print("report pages:", pages, "memo pages: 1"); print(pd.DataFrame(sc).T)

if __name__ == "__main__":
    build()
