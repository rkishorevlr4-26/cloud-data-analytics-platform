# ☁️ Cloud-Based E-Commerce Data Analytics Platform

**🚀 Live Interactive BI Dashboard:** [Launch Cloud Analytics Dashboard](https://your-app-name.streamlit.app/)

An end-to-end **Data Engineering & Business Intelligence** platform built on a **Medallion Architecture (`Bronze → Silver → Gold`)**, combining **AWS S3-ready Parquet data lakes**, automated **Data Quality Gates**, **SQL Star Schema dimensional modeling (`DuckDB` / AWS Athena compatible)**, **Docker** containerization, and **Power BI / Streamlit** executive analytics.

---

## 🏗️ Medallion Cloud Architecture

1. **Bronze Layer (`data_lake/bronze/`):**
   * Ingests 8 relational Olist e-commerce tables (`100K+` orders, items, payments, reviews, customers, products, sellers, category translations) into immutable Snappy-compressed **Apache Parquet** files stamped with UTC ingestion audit metadata and optional `boto3` AWS S3 sync.
2. **Silver Layer (`data_lake/silver/`):**
   * Enforces strict schemas and timestamps, deduplicates primary keys, translates product categories, calculates delivery SLA metrics (`actual_delivery_days`, `is_late_delivery`), and validates **automated Data Quality (DQ) assertions**.
3. **Gold Layer (`data_lake/gold/`):**
   * Executes modular ANSI SQL (`sql/gold_warehouse.sql`) to materialize a **Star Schema** (`fact_sales`, `dim_customers`, `dim_products`, `dim_sellers`, `dim_date`) alongside pre-aggregated **BI Marts** (`mart_monthly_kpis`, `mart_category_performance`, `mart_state_logistics`) exported in both Parquet and Power BI-ready CSV formats.
4. **Visualization & Containerization (`Power BI` + `Streamlit` + `Docker`):**
   * Includes direct CSV/Parquet star-schema exports for **Power BI Desktop** plus a live interactive **Streamlit Cloud BI Dashboard** featuring an embedded ad-hoc SQL warehouse console.

---

## 🚀 Quickstart

### Run Full Medallion ETL Pipeline
```bash
# Optional: set AWS_S3_BUCKET=your-bucket-name to sync Bronze/Silver/Gold to AWS S3
python etl/run_pipeline.py
