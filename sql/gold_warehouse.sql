CREATE OR REPLACE TABLE fact_sales AS
WITH payment_agg AS (
    SELECT
        order_id,
        SUM(payment_value) AS total_order_payment,
        MAX(payment_installments) AS max_installments,
        FIRST(payment_type ORDER BY payment_value DESC) AS primary_payment_type
    FROM silver_order_payments
    GROUP BY order_id
)
SELECT
    i.order_id,
    i.order_item_id,
    CAST(STRFTIME(o.order_purchase_timestamp, '%Y%m%d') AS INTEGER) AS date_key,
    o.order_purchase_timestamp AS purchase_timestamp,
    o.order_status,
    o.customer_id,
    i.product_id,
    i.seller_id,
    ROUND(i.price, 2) AS item_price,
    ROUND(i.freight_value, 2) AS freight_value,
    ROUND(i.total_item_value, 2) AS gross_revenue,
    ROUND(COALESCE(p.total_order_payment, i.total_item_value), 2) AS order_payment_total,
    COALESCE(p.primary_payment_type, 'unknown') AS payment_type,
    COALESCE(p.max_installments, 1) AS payment_installments,
    ROUND(o.actual_delivery_days, 2) AS actual_delivery_days,
    ROUND(o.estimated_delivery_days, 2) AS estimated_delivery_days,
    o.is_late_delivery,
    r.review_score
FROM silver_order_items i
INNER JOIN silver_orders o ON i.order_id = o.order_id
LEFT JOIN payment_agg p ON i.order_id = p.order_id
LEFT JOIN silver_order_reviews r ON i.order_id = r.order_id;

CREATE OR REPLACE TABLE dim_customers AS
SELECT DISTINCT
    customer_id,
    customer_unique_id,
    customer_zip_code_prefix AS zip_prefix,
    customer_city AS city,
    customer_state AS state
FROM silver_customers;

CREATE OR REPLACE TABLE dim_products AS
SELECT DISTINCT
    product_id,
    category_english AS category_name,
    product_weight_g AS weight_g,
    product_length_cm AS length_cm,
    product_height_cm AS height_cm,
    product_width_cm AS width_cm
FROM silver_products;

CREATE OR REPLACE TABLE dim_sellers AS
SELECT DISTINCT
    seller_id,
    seller_zip_code_prefix AS zip_prefix,
    seller_city AS city,
    seller_state AS state
FROM silver_sellers;

CREATE OR REPLACE TABLE dim_date AS
SELECT DISTINCT
    CAST(STRFTIME(order_purchase_timestamp, '%Y%m%d') AS INTEGER) AS date_key,
    CAST(order_purchase_timestamp AS DATE) AS full_date,
    EXTRACT(YEAR FROM order_purchase_timestamp) AS year,
    EXTRACT(QUARTER FROM order_purchase_timestamp) AS quarter,
    EXTRACT(MONTH FROM order_purchase_timestamp) AS month,
    STRFTIME(order_purchase_timestamp, '%Y-%m') AS year_month,
    STRFTIME(order_purchase_timestamp, '%B') AS month_name,
    EXTRACT(DAYOFWEEK FROM order_purchase_timestamp) AS day_of_week,
    STRFTIME(order_purchase_timestamp, '%A') AS day_name
FROM silver_orders
WHERE order_purchase_timestamp IS NOT NULL;

CREATE OR REPLACE TABLE mart_monthly_kpis AS
SELECT
    d.year_month,
    d.year,
    d.month,
    COUNT(DISTINCT f.order_id) AS total_orders,
    COUNT(*) AS total_items_sold,
    ROUND(SUM(f.gross_revenue), 2) AS total_revenue_brl,
    ROUND(SUM(f.gross_revenue) / COUNT(DISTINCT f.order_id), 2) AS avg_order_value_brl,
    ROUND(AVG(f.actual_delivery_days), 2) AS avg_delivery_days,
    ROUND(AVG(f.is_late_delivery) * 100, 2) AS late_delivery_pct,
    ROUND(AVG(f.review_score), 2) AS avg_review_score
FROM fact_sales f
JOIN dim_date d ON f.date_key = d.date_key
WHERE f.order_status = 'delivered'
GROUP BY d.year_month, d.year, d.month
ORDER BY d.year_month;

CREATE OR REPLACE TABLE mart_category_performance AS
SELECT
    p.category_name,
    COUNT(DISTINCT f.order_id) AS total_orders,
    COUNT(*) AS units_sold,
    ROUND(SUM(f.gross_revenue), 2) AS total_revenue_brl,
    ROUND(AVG(f.item_price), 2) AS avg_item_price_brl,
    ROUND(AVG(f.review_score), 2) AS avg_review_score
FROM fact_sales f
JOIN dim_products p ON f.product_id = p.product_id
WHERE f.order_status = 'delivered'
GROUP BY p.category_name
ORDER BY total_revenue_brl DESC;

CREATE OR REPLACE TABLE mart_state_logistics AS
SELECT
    c.state AS customer_state,
    COUNT(DISTINCT f.order_id) AS delivered_orders,
    ROUND(SUM(f.gross_revenue), 2) AS total_revenue_brl,
    ROUND(AVG(f.freight_value), 2) AS avg_freight_brl,
    ROUND(AVG(f.actual_delivery_days), 2) AS avg_delivery_days,
    ROUND(AVG(f.is_late_delivery) * 100, 2) AS late_delivery_pct,
    ROUND(AVG(f.review_score), 2) AS avg_review_score
FROM fact_sales f
JOIN dim_customers c ON f.customer_id = c.customer_id
WHERE f.order_status = 'delivered'
GROUP BY c.state
ORDER BY total_revenue_brl DESC;
