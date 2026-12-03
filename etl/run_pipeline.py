import os
from datetime import datetime, timezone
from pathlib import Path
import boto3
import duckdb
import numpy as np
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = BASE_DIR / "data" / "raw"
BRONZE_DIR = BASE_DIR / "data_lake" / "bronze"
SILVER_DIR = BASE_DIR / "data_lake" / "silver"
GOLD_DIR = BASE_DIR / "data_lake" / "gold"
PBI_DIR = GOLD_DIR / "power_bi_exports"
SQL_FILE = BASE_DIR / "sql" / "gold_warehouse.sql"

TABLES = {
    "orders": "olist_orders_dataset.csv",
    "order_items": "olist_order_items_dataset.csv",
    "order_payments": "olist_order_payments_dataset.csv",
    "order_reviews": "olist_order_reviews_dataset.csv",
    "customers": "olist_customers_dataset.csv",
    "products": "olist_products_dataset.csv",
    "sellers": "olist_sellers_dataset.csv",
    "category_translation": "product_category_name_translation.csv",
}


def sync_directory_to_s3(local_dir: Path, bucket: str, prefix: str) -> None:
    s3 = boto3.client("s3")
    for file_path in local_dir.rglob("*.parquet"):
        rel_key = f"{prefix}/{file_path.relative_to(local_dir).as_posix()}"
        s3.upload_file(str(file_path), bucket, rel_key)


def run_bronze_ingestion() -> None:
    print("[1/3] Running Bronze Layer Ingestion...")
    ingested_at = datetime.now(timezone.utc).isoformat()
    for table_name, filename in TABLES.items():
        src = RAW_DIR / filename
        if not src.exists():
            raise FileNotFoundError(f"Missing raw source file: {src}")
        df = pd.read_csv(src)
        df["_ingested_at_utc"] = ingested_at
        df["_source_file"] = filename
        out_dir = BRONZE_DIR / table_name
        out_dir.mkdir(parents=True, exist_ok=True)
        df.to_parquet(out_dir / f"{table_name}_raw.parquet", index=False, compression="snappy")


def run_silver_transformation() -> None:
    print("[2/3] Running Silver Layer Cleaning & Quality Gates...")
    SILVER_DIR.mkdir(parents=True, exist_ok=True)

    orders = pd.read_parquet(BRONZE_DIR / "orders" / "orders_raw.parquet").drop_duplicates(subset=["order_id"])
    for col in [
        "order_purchase_timestamp",
        "order_approved_at",
        "order_delivered_carrier_date",
        "order_delivered_customer_date",
        "order_estimated_delivery_date",
    ]:
        orders[col] = pd.to_datetime(orders[col], errors="coerce")

    orders["actual_delivery_days"] = (
        orders["order_delivered_customer_date"] - orders["order_purchase_timestamp"]
    ).dt.total_seconds() / 86400.0
    orders["estimated_delivery_days"] = (
        orders["order_estimated_delivery_date"] - orders["order_purchase_timestamp"]
    ).dt.total_seconds() / 86400.0
    orders["is_late_delivery"] = np.where(
        orders["order_delivered_customer_date"].notna(),
        (orders["order_delivered_customer_date"] > orders["order_estimated_delivery_date"]).astype(int),
        np.nan,
    )

    items = pd.read_parquet(BRONZE_DIR / "order_items" / "order_items_raw.parquet").drop_duplicates(
        subset=["order_id", "order_item_id"]
    )
    items["shipping_limit_date"] = pd.to_datetime(items["shipping_limit_date"], errors="coerce")
    items["total_item_value"] = items["price"] + items["freight_value"]

    payments = pd.read_parquet(BRONZE_DIR / "order_payments" / "order_payments_raw.parquet").drop_duplicates(
        subset=["order_id", "payment_sequential"]
    )
    payments["payment_type"] = payments["payment_type"].replace("not_defined", "unknown").fillna("unknown")

    reviews = pd.read_parquet(BRONZE_DIR / "order_reviews" / "order_reviews_raw.parquet")
    reviews["review_creation_date"] = pd.to_datetime(reviews["review_creation_date"], errors="coerce")
    reviews = reviews.sort_values("review_creation_date").drop_duplicates(subset=["order_id"], keep="last")

    cat_trans = pd.read_parquet(BRONZE_DIR / "category_translation" / "category_translation_raw.parquet")
    products = pd.read_parquet(BRONZE_DIR / "products" / "products_raw.parquet").drop_duplicates(subset=["product_id"])
    products = products.merge(
        cat_trans[["product_category_name", "product_category_name_english"]],
        on="product_category_name",
        how="left",
    )
    products["category_english"] = (
        products["product_category_name_english"]
        .fillna(products["product_category_name"])
        .fillna("uncategorized")
        .str.replace("_", " ")
        .str.title()
    )

    customers = pd.read_parquet(BRONZE_DIR / "customers" / "customers_raw.parquet").drop_duplicates(subset=["customer_id"])
    customers["customer_city"] = customers["customer_city"].str.title().str.strip()
    customers["customer_state"] = customers["customer_state"].str.upper().str.strip()

    sellers = pd.read_parquet(BRONZE_DIR / "sellers" / "sellers_raw.parquet").drop_duplicates(subset=["seller_id"])
    sellers["seller_city"] = sellers["seller_city"].str.title().str.strip()
    sellers["seller_state"] = sellers["seller_state"].str.upper().str.strip()

    # Automated Data Quality Gates
    assert orders["order_id"].isna().sum() == 0
    assert (items["price"] >= 0).all()
    assert (items["freight_value"] >= 0).all()
    assert reviews["review_score"].between(1, 5).all()

    outputs = {
        "silver_orders": orders,
        "silver_order_items": items,
        "silver_order_payments": payments,
        "silver_order_reviews": reviews,
        "silver_customers": customers,
        "silver_products": products,
        "silver_sellers": sellers,
    }
    for name, df in outputs.items():
        df.to_parquet(SILVER_DIR / f"{name}.parquet", index=False, compression="snappy")


def run_gold_warehouse() -> None:
    print("[3/3] Building Gold Star Schema & BI Marts...")
    GOLD_DIR.mkdir(parents=True, exist_ok=True)
    PBI_DIR.mkdir(parents=True, exist_ok=True)

    con = duckdb.connect()
    for name in [
        "silver_orders",
        "silver_order_items",
        "silver_order_payments",
        "silver_order_reviews",
        "silver_customers",
        "silver_products",
        "silver_sellers",
    ]:
        pq = (SILVER_DIR / f"{name}.parquet").as_posix()
        con.execute(f"CREATE OR REPLACE VIEW {name} AS SELECT * FROM read_parquet('{pq}')")

    con.execute(SQL_FILE.read_text())

    gold_tables = [
        "fact_sales",
        "dim_customers",
        "dim_products",
        "dim_sellers",
        "dim_date",
        "mart_monthly_kpis",
        "mart_category_performance",
        "mart_state_logistics",
    ]
    for tbl in gold_tables:
        df = con.execute(f"SELECT * FROM {tbl}").df()
        df.to_parquet(GOLD_DIR / f"{tbl}.parquet", index=False, compression="snappy")
        df.to_csv(PBI_DIR / f"{tbl}.csv", index=False)


if __name__ == "__main__":
    run_bronze_ingestion()
    run_silver_transformation()
    run_gold_warehouse()

    s3_bucket = os.getenv("AWS_S3_BUCKET", "")
    if s3_bucket:
        print(f"Syncing Medallion Data Lake to s3://{s3_bucket} ...")
        sync_directory_to_s3(BRONZE_DIR, s3_bucket, "bronze")
        sync_directory_to_s3(SILVER_DIR, s3_bucket, "silver")
        sync_directory_to_s3(GOLD_DIR, s3_bucket, "gold")

    print("Medallion ETL Pipeline Completed Successfully!")
