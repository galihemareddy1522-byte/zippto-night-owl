WITH v AS (SELECT city, COUNT(*) n, SUM(net_revenue-rider_cost-packaging_cost) variable_cm
           FROM orders WHERE post=1 AND night=1 GROUP BY city),
     f AS (SELECT city, SUM(cost) store_cost FROM store_nights GROUP BY city)
SELECT city, ROUND((variable_cm-store_cost)/n,2) AS night_cm_per_order, n AS night_orders
FROM v JOIN f USING(city) ORDER BY night_cm_per_order;
