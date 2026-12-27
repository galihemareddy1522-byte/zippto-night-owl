"""Zippto Night Owl dashboard. Run: streamlit run app.py"""

import json
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).parent

GREEN = "#059669"
NAVY = "#0F2747"

COLORS = {
    "Night": NAVY,
    "Day": GREEN,
    "free_delivery": GREEN,
    "control": NAVY
}

BANDS = [
    "00-04 Night",
    "04-12 Morning",
    "12-17 Afternoon",
    "17-22 Evening",
    "22-24 Late"
]

st.set_page_config(
    page_title="Zippto Night Owl",
    layout="wide"
)

st.markdown(
    """
    <style>
    [data-testid='stMetric'] {
        border: 1px solid #E2E8F0;
        border-top: 3px solid #059669;
        border-radius: 10px;
        padding: 12px;
    }
    h1,h2,h3 {
        color: #0F2747;
    }
    </style>
    """,
    unsafe_allow_html=True
)


# LOAD DATA
@st.cache_data
def load():

    o = pd.read_parquet(ROOT / "orders_clean.parquet")

    o["period"] = o.night.map({
        True: "Night",
        False: "Day"
    })

    o["hour_band"] = pd.cut(
        o.hour,
        [-1, 3, 11, 16, 21, 23],
        labels=BANDS
    ).astype(str)

    sn = pd.read_csv(ROOT / "store_nights.csv")

    cust = pd.read_csv(ROOT / "customers_clean.csv")

    ans = json.loads(
        (ROOT / "answers.json").read_text()
    )

    return o, sn, cust, ans


o, sn, cust, ans = load()


# HEADER
st.title("Zippto Night Owl")

st.caption(
    "Are late-night orders making or losing money? "
    "All times IST. Night = 00:00-04:00. "
    "Night delivery launched 28 Sep 2026 (week 9)."
)


# SIDEBAR FILTERS
s = st.sidebar

s.header("Filters")

cities = s.multiselect(
    "City",
    sorted(o.city.unique()),
    sorted(o.city.unique())
)

bands = s.multiselect(
    "Hour band",
    BANDS,
    BANDS
)

w0, w1 = s.slider(
    "Week",
    1,
    16,
    (9, 16)
)

periods = s.multiselect(
    "Night / day",
    ["Night", "Day"],
    ["Night", "Day"]
)

groups = s.multiselect(
    "Experiment group",
    ["free_delivery", "control"],
    ["free_delivery", "control"]
)

s.caption(
    "Default is since launch (weeks 9-16). "
    "Set 1-16 for all delivered orders."
)


# FILTER DATA
f = o[
    o.city.isin(cities)
    & o.hour_band.isin(bands)
    & o.week.between(w0, w1)
    & o.period.isin(periods)
    & o.experiment_group.isin(groups)
]

if f.empty:
    st.warning("No orders match these filters.")
    st.stop()


# ZERO ORDER STORE COST
empty_cost = 0.0

if (
    "Night" in periods
    and "00-04 Night" in bands
    and len(groups) == 2
):
    empty_cost = sn[
        (sn.orders == 0)
        & sn.city.isin(cities)
        & sn.week.between(w0, w1)
    ].cost.sum()


# SUMMARY FUNCTION
def summary(d, extra=0.0):

    n = len(d)

    c = d[d.night & d.post].groupby(
        "customer_id"
    ).size()

    cm = d.cm.sum() - extra

    return {
        "Orders": n,
        "GMV": d.gmv.sum(),
        "Discounts": d.discount.sum(),
        "Net revenue": d.net_revenue.sum(),
        "Rider cost": d.rider_cost.sum(),
        "Packaging": d.packaging_cost.sum(),
        "Night store cost": d.night_cost.sum() + extra,
        "CM": cm,
        "CM/order": cm / n if n else 0,
        "AOV": d.gmv.mean() if n else 0,
        "On-time %": 100 * d.on_time.mean() if n else 0,
        "Refund %": (
            100 * d.refund.sum() / d.gmv.sum()
            if n else 0
        ),
        "Night repeat %": (
            100 * (c >= 2).mean()
            if len(c) else float("nan")
        )
    }


def table(by):

    rows = {
        k: summary(d)
        for k, d in f.groupby(by)
    }

    return (
        pd.DataFrame(rows)
        .T.rename_axis(by)
        .reset_index()
    )


# CHART FUNCTIONS
def chart(
    df,
    x,
    y,
    title,
    color=None,
    kind=px.bar,
    **kw
):

    fig = kind(
        df,
        x=x,
        y=y,
        color=color,
        title=title,
        color_discrete_map=COLORS,
        color_discrete_sequence=[GREEN, NAVY],
        **kw
    )

    fig.update_layout(
        template="plotly_white",
        height=360,
        margin=dict(
            l=10,
            r=10,
            t=50,
            b=10
        )
    )

    st.plotly_chart(fig)


def pair(df, x, items, color=None, **kw):

    cols = st.columns(2)

    for i, (y, t) in enumerate(items):

        with cols[i % 2]:
            chart(df, x, y, t, color, **kw)


# TABS
names = [
    "CFO Summary",
    "Overview",
    "Night vs Day",
    "City",
    "Hourly",
    "Customers",
    "Experiment",
    "12 Answers",
    "Contribution Margin",
    "Reports",
    "Ask the Data"
]

(
    t_cfo,
    t_over,
    t_nd,
    t_city,
    t_hour,
    t_cust,
    t_exp,
    t_q,
    t_cm,
    t_rep,
    t_ask
) = st.tabs(names)

tabs = [
    t_over,
    t_nd,
    t_city,
    t_hour,
    t_cust,
    t_exp,
    t_ask
]


# OVERVIEW
with tabs[0]:

    k = summary(f, empty_cost)

    cards = [
        ("Total orders", f"{k['Orders']:,}"),
        ("Total GMV", f"₹{k['GMV']/1e6:,.2f} M"),
        ("Average order value", f"₹{k['AOV']:,.0f}"),
        ("Contribution margin", f"₹{k['CM']/1e6:,.3f} M"),
        ("Margin per order", f"₹{k['CM/order']:,.2f}"),
        (
            "Night repeat rate",
            "n/a" if pd.isna(k['Night repeat %'])
            else f"{k['Night repeat %']:.1f}%"
        ),
        ("On-time delivery", f"{k['On-time %']:.1f}%")
    ]

    for row in (cards[:4], cards[4:]):

        for col, (a, b) in zip(st.columns(4), row):
            col.metric(a, b)

    w = f.groupby(
        ["week", "period"],
        as_index=False
    ).cm.sum()

    chart(
        w,
        "week",
        "cm",
        "Weekly contribution margin (₹)",
        "period",
        barmode="group"
    )

    st.dataframe(
        table("week").round(2),
        hide_index=True
    )


# NIGHT VS DAY
with tabs[1]:

    t = table("period")

    pair(
        t,
        "period",
        [
            ("Orders", "Orders"),
            ("GMV", "GMV (₹)"),
            ("AOV", "Average order value (₹)"),
            ("Refund %", "Refund rate (%)"),
            ("On-time %", "On-time delivery (%)"),
            ("CM/order", "Contribution margin per order (₹)")
        ],
        "period"
    )

    st.dataframe(
        t.round(2),
        hide_index=True
    )


# CITY
with tabs[2]:

    t = table("city").sort_values(
        "GMV",
        ascending=False
    )

    t.insert(
        1,
        "GMV rank",
        range(1, len(t) + 1)
    )

    night = (
        f[f.night]
        .groupby("city")
        .size()
        .rename("Night orders")
        .reset_index()
    )

    pair(
        t,
        "city",
        [
            ("GMV", "GMV by city (₹)"),
            ("CM/order", "Margin per order by city (₹)")
        ]
    )

    if len(night):
        chart(
            night,
            "city",
            "Night orders",
            "Night orders by city"
        )

    st.dataframe(
        t.round(2),
        hide_index=True
    )

    st.subheader("Drill-down: store level")

    st.dataframe(
        pd.DataFrame({
            k: summary(d)
            for k, d in f.groupby(
                ["city", "store_id"]
            )
        }).T.round(2)
    )


# HOURLY
with tabs[3]:

    t = table("hour")

    t["Rider cost/order"] = (
        t["Rider cost"] / t.Orders
    )

    pair(
        t,
        "hour",
        [
            ("Orders", "Orders by hour"),
            ("Net revenue", "Net revenue by hour (₹)"),
            ("CM", "Contribution margin by hour (₹)"),
            ("Rider cost", "Rider cost by hour (₹)")
        ]
    )

    st.dataframe(
        t.round(2),
        hide_index=True
    )


# CUSTOMERS
with tabs[4]:

    c = f.groupby("customer_id").agg(
        orders=("order_id", "size"),
        night_orders=("night", "sum"),
        gmv=("gmv", "sum")
    )

    n = c[c.night_orders > 0]

    a, b, d = st.columns(3)

    a.metric(
        "Ordering customers",
        f"{len(c):,}"
    )

    b.metric(
        "Repeat (2+ orders)",
        f"{(c.orders >= 2).sum():,}"
    )

    d.metric(
        "Night repeat (2+ of night customers)",
        f"{100 * (n.night_orders >= 2).mean():.1f}%"
        if len(n) else "n/a"
    )

    freq = (
        c.orders.clip(upper=20)
        .value_counts()
        .sort_index()
        .rename_axis("orders")
        .reset_index(name="customers")
    )

    chart(
        freq,
        "orders",
        "customers",
        "Customer order frequency (20 = 20 or more)"
    )

    seg = (
        c.assign(
            segment=(c.night_orders > 0).map({
                True: "Orders at night",
                False: "Day only"
            })
        )
        .groupby("segment")
        .agg(
            customers=("orders", "size"),
            avg_orders=("orders", "mean"),
            avg_night_orders=("night_orders", "mean"),
            avg_gmv=("gmv", "mean")
        )
        .reset_index()
    )

    st.dataframe(
        seg.round(2),
        hide_index=True
    )

    st.subheader("Drill-down: top 50 customers by orders")

    st.dataframe(
        c.sort_values(
            "orders",
            ascending=False
        ).head(50).round(2)
    )


# EXPERIMENT
with tabs[5]:

    u = cust[
        cust.city.isin(cities)
        & cust.experiment_group.isin(groups)
    ]

    p = f[f.post]

    if p.empty or u.empty:

        st.info(
            "Select weeks 9-16 to see the experiment."
        )

    else:

        size = u.experiment_group.value_counts()

        g = p.groupby("experiment_group")

        t = pd.DataFrame({
            "Assigned users": size,
            "Orders": g.size(),
            "Night orders": g.night.sum()
        })

        t["Orders/assigned user"] = (
            t.Orders / size
        )

        t["Night orders/assigned user"] = (
            t["Night orders"] / size
        )

        t["Conversion %"] = (
            100 * g.customer_id.nunique() / size
        )

        t["AOV"] = g.gmv.mean()

        t["CM/assigned user"] = (
            g.cm.sum() / size
        )

        t = (
            t.dropna()
            .rename_axis("group")
            .reset_index()
        )

        pair(
            t,
            "group",
            [
                ("Orders/assigned user", "Orders per assigned user"),
                ("Night orders/assigned user", "Night orders per assigned user"),
                ("Conversion %", "Conversion (%)"),
                ("AOV", "AOV (₹)"),
                ("CM/assigned user", "CM per assigned user (₹)")
            ],
            "group"
        )

        w = (
            p[p.night]
            .groupby(
                ["week", "experiment_group"]
            )
            .size()
            .reset_index(name="n")
        )

        if len(w):

            w["per_user"] = (
                w.n / w.experiment_group.map(size)
            )

            chart(
                w,
                "week",
                "per_user",
                "Weekly night orders per assigned user",
                "experiment_group",
                px.line,
                markers=True
            )

        st.dataframe(
            t.round(3),
            hide_index=True
        )

        st.caption(
            "Conversion means 1+ order by an assigned user."
        )

        st.subheader(
            "Full-sample statistical tests"
        )

        st.dataframe(
            pd.read_csv(
                ROOT / "experiment_effects.csv"
            ).round(5),
            hide_index=True
        )


# ASK THE DATA
with tabs[6]:

    st.caption(
        "Keyword lookup over the 12 validated answers. "
        "It is not a language model."
    )

    q = st.chat_input(
        "e.g. What is the refund rate at night?"
    )

    keys = {
        1: "delivered total",
        2: "city gmv rank",
        3: "share percentage",
        4: "aov average value",
        5: "time late",
        6: "margin profit contribution",
        7: "worst negative city margin",
        8: "repeat",
        9: "refund",
        10: "duplicate",
        11: "utc timezone",
        12: "experiment free delivery lift"
    }

    if q:

        words = set(
            q.lower()
            .replace("?", " ")
            .replace("-", " ")
            .split()
        )

        score = {
            i: len(words & set(v.split()))
            for i, v in keys.items()
        }

        best = max(
            score,
            key=score.get
        )

        st.chat_message("user").write(q)

        with st.chat_message("assistant"):

            if score[best]:

                st.write(
                    f"Closest match: question {best}"
                )

                st.dataframe(
                    pd.DataFrame(ans[str(best)]),
                    hide_index=True
                )

            else:

                st.write(
                    "Try words like margin, refund, repeat or city."
                )


# EXECUTIVE SUMMARY DATA
J = json.loads(
    (ROOT / "experiment.json").read_text()
)

wk = pd.read_csv(
    ROOT / "experiment_weekly.csv"
)

E = J["economics"]


# CFO SUMMARY
with t_cfo:

    night, day = ans["6"][0], ans["6"][1]

    st.subheader(
        "Executive summary (28 Sep to 22 Nov 2026)"
    )

    st.success(
        "Recommendation: MODIFY midnight delivery. "
        "End night free delivery, keep Bengaluru and Mumbai, "
        "and test restructuring Gurugram and Hyderabad."
    )

    a, b, c, d = st.columns(4)

    a.metric(
        "Night margin per order",
        f"₹{night['cm_per_order']:.2f}"
    )

    b.metric(
        "Day margin per order",
        f"₹{day['cm_per_order']:.2f}"
    )

    c.metric(
        "Night margin, 8 weeks",
        f"₹{E['total_night_cm']/1e3:,.0f}k"
    )

    d.metric(
        "Orders per store-night vs break-even",
        f"{E['actual_orders_per_store_night']:.1f} / "
        f"{E['breakeven_orders_per_store_night']:.1f}"
    )

    st.markdown(f"""
    - **Night orders lose money** once nightly store costs are included.
    - **Free-delivery effect faded:** night-order lift was {wk.lift_pct.iloc[0]:.1f}% in week 9 and about zero in week 16.
    - **The offer costs margin:** variable night margin per order with free delivery is ₹{E['var_cm_by_group']['free_delivery']:.1f}, compared with ₹{E['var_cm_by_group']['control']:.1f} without.
    - **City priority:** protect Bengaluru, then Mumbai. Test store consolidation in Gurugram and Hyderabad.

    **Main risks:** lost day orders, slower delivery and only 8 weeks of data.

    **Next steps:** end night free delivery with a 10% holdout; run a 4-week consolidation test; then scale or exit.
    """)

    st.caption(
        "Store consolidation is a proposal to test, not a measured result."
    )


# 12 ANSWERS
with t_q:

    st.caption(
        "Validated answers on the full dataset. "
        "Sidebar filters do not change them."
    )

    titles = [
        "Delivered orders after cleaning",
        "Net GMV by city since launch",
        "Night share of orders",
        "Average order value, night and day",
        "On-time %, night and day",
        "Contribution margin per order",
        "City with most negative night margin",
        "Night repeat rate",
        "Refund rate, night and day",
        "Duplicate rows removed",
        "Raw rows stamped in UTC",
        "Experiment: night orders per assigned user"
    ]

    for i, title in enumerate(titles, 1):

        with st.expander(
            f"Q{i}. {title}",
            expanded=True
        ):

            st.dataframe(
                pd.DataFrame(ans[str(i)]),
                hide_index=True
            )

            sql_file = ROOT / f"question_{i:02d}.sql"

            if sql_file.exists():

                st.code(
                    sql_file.read_text(),
                    language="sql"
                )


# CONTRIBUTION MARGIN
with t_cm:

    k = summary(f, empty_cost)

    steps = [
        ("GMV", k["GMV"]),
        ("Discounts", -k["Discounts"]),
        (
            "Cost of goods",
            -(k["GMV"] - k["Discounts"]) * 0.78
        ),
        ("Delivery fees", f.delivery_fee.sum()),
        ("Rider", -k["Rider cost"]),
        ("Packaging", -k["Packaging"]),
        ("Night stores", -k["Night store cost"])
    ]

    fig = go.Figure(
        go.Waterfall(
            x=[x for x, _ in steps] + ["Contribution margin"],
            y=[v for _, v in steps] + [0],
            measure=["relative"] * len(steps) + ["total"],
            increasing_marker_color=GREEN,
            decreasing_marker_color=NAVY,
            totals_marker_color=GREEN
        )
    )

    fig.update_layout(
        template="plotly_white",
        title="From GMV to contribution margin (₹)"
    )

    st.plotly_chart(fig)

    for by in [
        "period",
        "city",
        "hour_band",
        "week"
    ]:

        st.markdown(
            f"**By {by.replace('_', ' ')}**"
        )

        st.dataframe(
            table(by).round(2),
            hide_index=True
        )


# REPORTS
with t_rep:

    st.subheader("Download reports")

    for label, name in [
        ("Full analysis report (PDF)", "Zippto_Final_Report.pdf"),
        ("One-page CFO memo (PDF)", "CFO_Memo.pdf")
    ]:

        report_file = ROOT / name

        if report_file.exists():

            st.download_button(
                label,
                report_file.read_bytes(),
                file_name=name,
                mime="application/pdf"
            )

        else:

            st.warning(
                f"{name} not found in repository."
            )
