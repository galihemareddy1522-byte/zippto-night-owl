-- Order-level costs, then the full fixed cost of every night-enabled store-night (zero-order nights too)
WITH v AS (SELECT night, COUNT(*) n, SUM(net_revenue-rider_cost-packaging_cost) variable_cm
           FROM orders WHERE post=1 GROUP BY night),
     f AS (SELECT SUM(cost) store_cost FROM store_nights)
SELECT CASE night WHEN 1 THEN 'night' ELSE 'day' END AS period,
       ROUND((variable_cm - CASE night WHEN 1 THEN store_cost ELSE 0 END)/n,2) AS cm_per_order, n AS orders
FROM v, f ORDER BY night DESC;
