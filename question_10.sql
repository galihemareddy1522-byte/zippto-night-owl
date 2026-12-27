SELECT COUNT(*)-COUNT(DISTINCT order_id) AS duplicate_rows_removed,
       SUM(status<>'REFUNDED')-COUNT(DISTINCT CASE WHEN status<>'REFUNDED' THEN order_id END) AS of_which_order_rows,
       SUM(status='REFUNDED')-COUNT(DISTINCT CASE WHEN status='REFUNDED' THEN order_id END) AS of_which_refund_rows
FROM orders_raw;
