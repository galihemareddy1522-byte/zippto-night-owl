SELECT RANK() OVER (ORDER BY SUM(gmv-refund) DESC) AS rank, city,
       ROUND(SUM(gmv),2) AS gmv, ROUND(SUM(refund),2) AS refunds, ROUND(SUM(gmv-refund),2) AS net_gmv
FROM orders WHERE post=1 GROUP BY city ORDER BY net_gmv DESC;
