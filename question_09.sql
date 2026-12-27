SELECT CASE night WHEN 1 THEN 'night' ELSE 'day' END AS period,
       ROUND(100.0*SUM(refund)/SUM(gmv),3) AS refund_rate_pct
FROM orders WHERE post=1 GROUP BY night ORDER BY night DESC;
