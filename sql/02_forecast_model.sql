
CREATE OR REPLACE MODEL `equitour_analytics.zone_demand_forecast_model`
OPTIONS (
  MODEL_TYPE = 'ARIMA_PLUS',
  TIME_SERIES_TIMESTAMP_COL = 'ts',
  TIME_SERIES_DATA_COL = 'visitor_count',
  TIME_SERIES_ID_COL = 'zone_id',        
  HOLIDAY_REGION = 'IN',                 
  AUTO_ARIMA = TRUE,
  DATA_FREQUENCY = 'DAILY'
) AS
SELECT
  zone_id,
  TIMESTAMP(DATE(ts)) AS ts,
  SUM(visitor_count) AS visitor_count
FROM `equitour_analytics.fact_footfall`
WHERE business_id IS NULL          
GROUP BY zone_id, DATE(ts);

SELECT
  zone_id,
  forecast_timestamp,
  forecast_value,
  standard_error,
  confidence_level,
  prediction_interval_lower_bound,
  prediction_interval_upper_bound
FROM
  ML.FORECAST(
    MODEL `equitour_analytics.zone_demand_forecast_model`,
    STRUCT(14 AS horizon, 0.9 AS confidence_level)
  )
ORDER BY zone_id, forecast_timestamp;

CREATE OR REPLACE MODEL `equitour_analytics.business_demand_forecast_model`
OPTIONS (
  MODEL_TYPE = 'ARIMA_PLUS',
  TIME_SERIES_TIMESTAMP_COL = 'ts',
  TIME_SERIES_DATA_COL = 'visitor_count',
  TIME_SERIES_ID_COL = 'business_id',
  AUTO_ARIMA = TRUE,
  DATA_FREQUENCY = 'DAILY'
) AS
SELECT
  business_id,
  TIMESTAMP(DATE(ts)) AS ts,
  SUM(visitor_count) AS visitor_count
FROM `equitour_analytics.fact_footfall`
WHERE business_id IS NOT NULL
GROUP BY business_id, DATE(ts);
