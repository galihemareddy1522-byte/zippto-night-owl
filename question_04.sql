SELECT CASE night WHEN 1 THEN 'night' ELSE 'day' END AS period, ROUND(AVG(gmv),2) AS aov
FROM orders WHERE post=1 GROUP BY night ORDER BY night DESC;
