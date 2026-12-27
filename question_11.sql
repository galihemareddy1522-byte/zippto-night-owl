SELECT COUNT(*) AS utc_rows FROM orders_raw WHERE created_at LIKE '%Z';
