from pathlib import Path
import duckdb
import pandas as pd
import plotly.express as px
import streamlit as st

st.set_page_config(
    page_title="Cloud E-Commerce Analytics Platform",
    page_icon="☁️",
    layout="wide",
)

BASE_DIR = Path(__file__).resolve().parent
GOLD_DIR = BASE_DIR / "data_lake" / "gold"


@st.cache_data
def load_gold_marts():
    monthly = pd.read_parquet(GOLD_DIR / "mart_monthly_kpis.parquet")
    categories = pd.read_parquet(GOLD_DIR / "mart_category_performance.parquet")
    states = pd.read_parquet(GOLD_DIR / "mart_state_logistics.parquet")
    fact_sample = pd.read_parquet(
        GOLD_DIR / "fact_sales.parquet",
        columns=[
            "order_id",
            "date_key",
            "order_status",
            "gross_revenue",
            "payment_type",
            "payment_installments",
            "actual_delivery_days",
            "is_late_delivery",
            "review_score",
        ],
    )
    dim_date = pd.read_parquet(GOLD_DIR / "dim_date.parquet")
    return monthly, categories, states, fact_sample, dim_date


monthly_df, cat_df, state_df, fact_df, dim_date = load_gold_marts()

# --- Sidebar Filters ---
st.sidebar.header("☁️ Cloud Warehouse Filters")
years = sorted(monthly_df["year"].unique().tolist())
selected_years = st.sidebar.multiselect("Select Order Year", years, default=years)

selected_states = st.sidebar.multiselect(
    "Filter Customer States (Logistics View)",
    sorted(state_df["customer_state"].unique().tolist()),
    default=[],
)

filtered_monthly = monthly_df[monthly_df["year"].isin(selected_years)]
filtered_states = (
    state_df[state_df["customer_state"].isin(selected_states)]
    if selected_states
    else state_df
)

# --- Header ---
st.title("☁️ Cloud-Based E-Commerce Data Analytics Platform")
st.markdown(
    "**Architecture:** `AWS S3 Medallion Data Lake (Bronze → Silver → Gold)` • `DuckDB SQL Star Schema` • `Power BI & Streamlit BI`"
)

# --- Executive KPI Cards ---
total_rev = filtered_monthly["total_revenue_brl"].sum()
total_orders = int(filtered_monthly["total_orders"].sum())
avg_aov = total_rev / max(total_orders, 1)
avg_delivery = filtered_monthly["avg_delivery_days"].mean()
avg_rating = filtered_monthly["avg_review_score"].mean()

k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("Gross Revenue (BRL)", f"R$ {total_rev:,.0f}")
k2.metric("Delivered Orders", f"{total_orders:,}")
k3.metric("Avg Order Value", f"R$ {avg_aov:,.2f}")
k4.metric("Avg Delivery SLA", f"{avg_delivery:.1f} days")
k5.metric("Customer CSAT", f"{avg_rating:.2f} / 5.0 ⭐")

st.divider()

# --- Row 1: Revenue Trend & Top Categories ---
c1, c2 = st.columns([1.3, 1])

with c1:
    st.subheader("📈 Monthly Gross Revenue & Order Volume")
    fig_rev = px.area(
        filtered_monthly,
        x="year_month",
        y="total_revenue_brl",
        markers=True,
        labels={"year_month": "Month", "total_revenue_brl": "Gross Revenue (BRL)"},
        color_discrete_sequence=["#2b5c8f"],
    )
    fig_rev.update_layout(height=380, margin=dict(l=10, r=10, t=20, b=20))
    st.plotly_chart(fig_rev, use_container_width=True)

with c2:
    st.subheader("🏆 Top 10 Product Categories by Revenue")
    top10_cat = cat_df.head(10).sort_values("total_revenue_brl", ascending=True)
    fig_cat = px.bar(
        top10_cat,
        x="total_revenue_brl",
        y="category_name",
        orientation="h",
        color="avg_review_score",
        color_continuous_scale="Tealgrn",
        labels={
            "total_revenue_brl": "Revenue (BRL)",
            "category_name": "Category",
            "avg_review_score": "Avg Rating",
        },
    )
    fig_cat.update_layout(height=380, margin=dict(l=10, r=10, t=20, b=20))
    st.plotly_chart(fig_cat, use_container_width=True)

# --- Row 2: State Logistics Performance & Live SQL Ad-Hoc Explorer ---
c3, c4 = st.columns([1.2, 1])

with c3:
    st.subheader("🚚 Regional Delivery SLA vs. Customer Satisfaction")
    fig_sla = px.scatter(
        filtered_states,
        x="avg_delivery_days",
        y="avg_review_score",
        size="delivered_orders",
        color="late_delivery_pct",
        hover_name="customer_state",
        color_continuous_scale="RdYlGn_r",
        labels={
            "avg_delivery_days": "Avg Delivery Time (Days)",
            "avg_review_score": "Avg Review Score (1-5)",
            "late_delivery_pct": "Late Delivery %",
        },
    )
    fig_sla.update_layout(height=380, margin=dict(l=10, r=10, t=20, b=20))
    st.plotly_chart(fig_sla, use_container_width=True)

with c4:
    st.subheader("🗄️ Interactive Gold Warehouse SQL Query")
    default_sql = """SELECT
    payment_type,
    COUNT(DISTINCT order_id) AS orders,
    ROUND(SUM(gross_revenue), 2) AS revenue_brl,
    ROUND(AVG(payment_installments), 1) AS avg_installments
FROM fact_sales
WHERE order_status = 'delivered'
GROUP BY payment_type
ORDER BY revenue_brl DESC;"""
    user_sql = st.text_area("Run live ANSI SQL against Gold Parquet:", value=default_sql, height=175)
    if st.button("Execute SQL Query"):
        try:
            con = duckdb.connect()
            con.register("fact_sales", fact_df)
            con.register("dim_date", dim_date)
            res = con.execute(user_sql).df()
            st.dataframe(res, use_container_width=True, hide_index=True)
        except Exception as exc:
            st.error(f"SQL Error: {exc}")
