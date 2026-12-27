SELECT CASE night WHEN 1 THEN 'night' ELSE 'day' END AS period,
       ROUND(100.0*AVG(delivered_minutes<=promised_minutes),2) AS on_time_pct
FROM orders WHERE post=1 GROUP BY night ORDER BY night DESC;
