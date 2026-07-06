"""
Tool functions for the EquiTour ADK agents.

ADK wraps any plain Python function passed in an agent's `tools=[...]`
list as a callable tool automatically, using the function's name,
type hints, and docstring to build the schema the model sees — so these
just need to be ordinary, well-typed, well-documented functions that
return JSON-serializable dicts.
"""

import os
from google.cloud import bigquery

PROJECT_ID = os.environ.get("GCP_PROJECT", "equitour-hackathon")
DATASET = os.environ.get("BQ_DATASET", "equitour_analytics")

_client = None


def _bq() -> bigquery.Client:
    global _client
    if _client is None:
        _client = bigquery.Client(project=PROJECT_ID)
    return _client


def get_footfall_trend(target_type: str, target_id: str) -> dict:
    """Returns the 7-day-average footfall and week-over-week trend for a zone or business.

    Args:
        target_type: Either "zone" or "business".
        target_id: The zone_id or business_id to look up.

    Returns:
        A dict with last7_day_avg_visitors and week_over_week_trend_pct, or
        an error message if there isn't enough history yet.
    """
    id_col = "zone_id" if target_type == "zone" else "business_id"
    biz_filter = "AND business_id IS NULL" if target_type == "zone" else ""
    query = f"""
      SELECT DATE(ts) AS d, SUM(visitor_count) AS visitors
      FROM `{PROJECT_ID}.{DATASET}.fact_footfall`
      WHERE {id_col} = @target_id {biz_filter}
      GROUP BY d ORDER BY d DESC LIMIT 14
    """
    job_config = bigquery.QueryJobConfig(
        query_parameters=[bigquery.ScalarQueryParameter("target_id", "STRING", target_id)]
    )
    rows = list(_bq().query(query, job_config=job_config).result())
    if len(rows) < 14:
        return {"status": "error", "message": "not enough footfall history"}
    visitors = [r["visitors"] for r in reversed(rows)]  # oldest -> newest
    last7 = sum(visitors[-7:]) / 7
    prev7 = sum(visitors[:7]) / 7
    trend_pct = ((last7 - prev7) / prev7 * 100) if prev7 else 0.0
    return {
        "status": "success",
        "last7_day_avg_visitors": round(last7),
        "week_over_week_trend_pct": round(trend_pct, 1),
    }


def get_forecast(target_type: str, target_id: str, horizon_days: int = 7) -> dict:
    """Returns a demand forecast for a zone or business from the trained BigQuery ML model.

    Args:
        target_type: Either "zone" or "business".
        target_id: The zone_id or business_id to forecast.
        horizon_days: How many days ahead to forecast (default 7).

    Returns:
        A dict with a list of {date, forecast_value} points, or an error
        message if the model hasn't been trained yet
        (see sql/02_forecast_model.sql).
    """
    model_name = "zone_demand_forecast_model" if target_type == "zone" else "business_demand_forecast_model"
    id_col = "zone_id" if target_type == "zone" else "business_id"
    query = f"""
      SELECT forecast_timestamp, forecast_value
      FROM ML.FORECAST(MODEL `{PROJECT_ID}.{DATASET}.{model_name}`,
                        STRUCT(@horizon AS horizon, 0.9 AS confidence_level))
      WHERE {id_col} = @target_id
      ORDER BY forecast_timestamp
    """
    job_config = bigquery.QueryJobConfig(query_parameters=[
        bigquery.ScalarQueryParameter("horizon", "INT64", horizon_days),
        bigquery.ScalarQueryParameter("target_id", "STRING", target_id),
    ])
    try:
        rows = list(_bq().query(query, job_config=job_config).result())
    except Exception as e:
        return {"status": "error", "message": f"forecast model unavailable: {e}"}
    return {
        "status": "success",
        "points": [{"date": str(r["forecast_timestamp"]), "value": round(r["forecast_value"])} for r in rows],
    }


def get_recent_anomalies(target_type: str, target_id: str) -> dict:
    """Returns any active anomaly/alert records logged for a zone or business.

    Args:
        target_type: Either "zone" or "business".
        target_id: The zone_id or business_id to check.

    Returns:
        A dict with a list of active alerts (severity + description).
    """
    query = f"""
      SELECT severity, description, created_at
      FROM `{PROJECT_ID}.{DATASET}.fact_alerts`
      WHERE target_type = @target_type AND target_id = @target_id
      ORDER BY created_at DESC LIMIT 10
    """
    job_config = bigquery.QueryJobConfig(query_parameters=[
        bigquery.ScalarQueryParameter("target_type", "STRING", target_type),
        bigquery.ScalarQueryParameter("target_id", "STRING", target_id),
    ])
    rows = list(_bq().query(query, job_config=job_config).result())
    return {"status": "success", "alerts": [dict(r) for r in rows]}


def get_review_signal(business_id: str) -> dict:
    """Returns recent review ratings and topic tags for a business.

    Args:
        business_id: The business_id to look up.

    Returns:
        A dict with a list of recent reviews (rating, topics, sentiment).
    """
    query = f"""
      SELECT rating, sentiment_score, topic_tags, review_text
      FROM `{PROJECT_ID}.{DATASET}.fact_reviews`
      WHERE business_id = @business_id
      ORDER BY posted_at DESC LIMIT 10
    """
    job_config = bigquery.QueryJobConfig(
        query_parameters=[bigquery.ScalarQueryParameter("business_id", "STRING", business_id)]
    )
    rows = list(_bq().query(query, job_config=job_config).result())
    return {"status": "success", "reviews": [dict(r) for r in rows]}
