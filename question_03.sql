SELECT ROUND(100.0*AVG(night),2) AS night_share_pct, SUM(night) AS night_orders, COUNT(*) AS orders
FROM orders WHERE post=1;
