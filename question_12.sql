WITH a AS (SELECT experiment_group g, COUNT(*) users FROM experiment GROUP BY 1),
     n AS (SELECT experiment_group g, COUNT(*) night_orders FROM orders WHERE post=1 AND night=1 GROUP BY 1),
     r AS (SELECT g, night_orders, users, 1.0*night_orders/users AS per_user FROM a JOIN n USING(g))
SELECT g AS experiment_group, night_orders, users AS assigned_users, ROUND(per_user,4) AS night_orders_per_user,
       ROUND(100.0*(per_user/(SELECT per_user FROM r WHERE g='control')-1),2) AS lift_pct
FROM r ORDER BY g DESC;
