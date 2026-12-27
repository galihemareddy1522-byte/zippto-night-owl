WITH c AS (SELECT customer_id, COUNT(*) n FROM orders WHERE post=1 AND night=1 GROUP BY customer_id)
SELECT ROUND(100.0*AVG(n>=2),2) AS night_repeat_pct, SUM(n>=2) AS repeaters, COUNT(*) AS night_customers FROM c;
