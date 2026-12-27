-- Independent of the pandas cleaning: works from the raw table
SELECT COUNT(DISTINCT order_id) AS delivered_orders
FROM orders_raw WHERE status='DELIVERED' AND is_test=0;
