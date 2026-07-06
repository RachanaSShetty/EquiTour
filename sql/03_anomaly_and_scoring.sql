
WITH daily AS (
  SELECT
    zone_id,
    DATE(ts) AS d,
    SUM(visitor_count) AS visitors
  FROM `equitour_analytics.fact_footfall`
  WHERE business_id IS NULL
  GROUP BY zone_id, d
),
stats AS (
  SELECT
    zone_id,
    d,
    visitors,
    AVG(visitors) OVER (
      PARTITION BY zone_id ORDER BY UNIX_DATE(d)
      ROWS BETWEEN 60 PRECEDING AND 1 PRECEDING
    ) AS trailing_mean,
    STDDEV(visitors) OVER (
      PARTITION BY zone_id ORDER BY UNIX_DATE(d)
      ROWS BETWEEN 60 PRECEDING AND 1 PRECEDING
    ) AS trailing_stddev
  FROM daily
)
SELECT
  zone_id,
  d,
  visitors,
  trailing_mean,
  SAFE_DIVIDE(visitors - trailing_mean, trailing_stddev) AS z_score,
  CASE
    WHEN SAFE_DIVIDE(visitors - trailing_mean, trailing_stddev) >= 2  THEN 'spike'
    WHEN SAFE_DIVIDE(visitors - trailing_mean, trailing_stddev) <= -2 THEN 'decline'
    ELSE 'normal'
  END AS anomaly_type
FROM stats
WHERE trailing_stddev IS NOT NULL
  AND ABS(SAFE_DIVIDE(visitors - trailing_mean, trailing_stddev)) >= 2
ORDER BY d DESC;


WITH tagged AS (
  SELECT
    business_id,
    tag,
    DATE(posted_at) AS d,
    sentiment_score
  FROM `equitour_analytics.fact_reviews`,
  UNNEST(topic_tags) AS tag
)
SELECT
  business_id,
  tag,
  d,
  COUNT(*) AS mentions_7d,
  AVG(sentiment_score) AS avg_sentiment_7d
FROM tagged
WHERE d >= DATE_SUB(CURRENT_DATE(), INTERVAL 7 DAY)
GROUP BY business_id, tag, d
HAVING COUNT(*) >= 3 AND AVG(sentiment_score) < -0.2
ORDER BY avg_sentiment_7d ASC;


WITH zone_volume AS (
  SELECT zone_id, AVG(visitors) AS avg_daily_visitors
  FROM (
    SELECT zone_id, DATE(ts) AS d, SUM(visitor_count) AS visitors
    FROM `equitour_analytics.fact_footfall`
    WHERE business_id IS NULL
    GROUP BY zone_id, d
  )
  GROUP BY zone_id
),
zone_quality AS (
  SELECT b.zone_id, AVG(r.rating) AS avg_rating
  FROM `equitour_analytics.fact_reviews` r
  JOIN `equitour_analytics.dim_business` b USING (business_id)
  GROUP BY b.zone_id
),
zone_local_share AS (
  SELECT zone_id, AVG(local_business_share_pct) AS avg_local_share
  FROM `equitour_analytics.dim_economic_indicators`
  GROUP BY zone_id
),
bounds AS (
  SELECT MAX(avg_daily_visitors) AS max_visitors FROM zone_volume
)
SELECT
  v.zone_id,
  v.avg_daily_visitors,
  q.avg_rating,
  s.avg_local_share,
  ROUND(
    100 * (
      0.40 * SAFE_DIVIDE(v.avg_daily_visitors, b.max_visitors) +
      0.30 * SAFE_DIVIDE(q.avg_rating, 5.0) +
      0.30 * SAFE_DIVIDE(s.avg_local_share, 100.0)
    ), 1
  ) AS economic_impact_score
FROM zone_volume v
JOIN zone_quality q USING (zone_id)
JOIN zone_local_share s USING (zone_id)
CROSS JOIN bounds b
ORDER BY economic_impact_score DESC;
