import os
from google.cloud import bigquery

PROJECT_ID = os.environ.get("GCP_PROJECT", "equitour-hackathon")
DATASET = os.environ.get("BQ_DATASET", "equitour_analytics")

_client = None


def get_client() -> bigquery.Client:
    global _client
    if _client is None:
        _client = bigquery.Client(project=PROJECT_ID)
    return _client


def _table(name: str) -> str:
    return f"`{PROJECT_ID}.{DATASET}.{name}`"


def list_zones() -> list[dict]:
    query = f"SELECT * FROM {_table('dim_zone')} ORDER BY zone_id"
    return [dict(row) for row in get_client().query(query).result()]


def list_businesses(zone_id: str | None = None) -> list[dict]:
    query = f"SELECT * FROM {_table('dim_business')}"
    params = []
    if zone_id:
        query += " WHERE zone_id = @zone_id"
        params.append(bigquery.ScalarQueryParameter("zone_id", "STRING", zone_id))
    query += " ORDER BY business_id"
    job_config = bigquery.QueryJobConfig(query_parameters=params)
    return [dict(row) for row in get_client().query(query, job_config=job_config).result()]


def zone_metrics(zone_id: str) -> dict:
    query = f"""
      WITH daily AS (
        SELECT DATE(ts) AS d, SUM(visitor_count) AS visitors
        FROM {_table('fact_footfall')}
        WHERE zone_id = @zone_id AND business_id IS NULL
        GROUP BY d
        ORDER BY d DESC
        LIMIT 21
      )
      SELECT * FROM daily ORDER BY d ASC
    """
    job_config = bigquery.QueryJobConfig(
        query_parameters=[bigquery.ScalarQueryParameter("zone_id", "STRING", zone_id)]
    )
    rows = list(get_client().query(query, job_config=job_config).result())
    visitors = [r["visitors"] for r in rows]
    if len(visitors) < 14:
        raise ValueError(f"Not enough footfall history for zone {zone_id} to compute metrics")

    last7 = sum(visitors[-7:]) / 7
    prev7 = sum(visitors[-14:-7]) / 7
    trend_pct = ((last7 - prev7) / prev7 * 100) if prev7 else 0.0

    zone_row = next(z for z in list_zones() if z["zone_id"] == zone_id)
    capacity_pct = (last7 / zone_row["safe_capacity"]) * 100 if zone_row["safe_capacity"] else 0.0

    return {
        "zone_id": zone_id,
        "last7DayAvgVisitors": round(last7),
        "weekOverWeekTrendPct": round(trend_pct, 1),
        "capacityPct": round(capacity_pct, 1),
        "safeCapacity": zone_row["safe_capacity"],
    }


def business_metrics(business_id: str) -> dict:
    query = f"""
      WITH daily AS (
        SELECT DATE(ts) AS d, SUM(visitor_count) AS visitors
        FROM {_table('fact_footfall')}
        WHERE business_id = @business_id
        GROUP BY d
        ORDER BY d DESC
        LIMIT 21
      )
      SELECT * FROM daily ORDER BY d ASC
    """
    job_config = bigquery.QueryJobConfig(
        query_parameters=[bigquery.ScalarQueryParameter("business_id", "STRING", business_id)]
    )
    rows = list(get_client().query(query, job_config=job_config).result())
    visitors = [r["visitors"] for r in rows]
    if len(visitors) < 14:
        raise ValueError(f"Not enough footfall history for business {business_id}")

    last7 = sum(visitors[-7:]) / 7
    prev7 = sum(visitors[-14:-7]) / 7
    trend_pct = ((last7 - prev7) / prev7 * 100) if prev7 else 0.0

    return {
        "business_id": business_id,
        "last7DayAvgVisitors": round(last7),
        "weekOverWeekTrendPct": round(trend_pct, 1),
    }


def get_forecast(target_type: str, target_id: str, horizon_days: int = 7) -> list[dict]:
    model_name = "zone_demand_forecast_model" if target_type == "zone" else "business_demand_forecast_model"
    id_column = "zone_id" if target_type == "zone" else "business_id"
    query = f"""
      SELECT forecast_timestamp, forecast_value, prediction_interval_lower_bound,
             prediction_interval_upper_bound
      FROM ML.FORECAST(MODEL {_table(model_name)}, STRUCT(@horizon AS horizon, 0.9 AS confidence_level))
      WHERE {id_column} = @target_id
      ORDER BY forecast_timestamp
    """
    job_config = bigquery.QueryJobConfig(query_parameters=[
        bigquery.ScalarQueryParameter("horizon", "INT64", horizon_days),
        bigquery.ScalarQueryParameter("target_id", "STRING", target_id),
    ])
    return [dict(row) for row in get_client().query(query, job_config=job_config).result()]


def get_recent_reviews(business_id: str, limit: int = 10) -> list[dict]:
    query = f"""
      SELECT rating, review_text, sentiment_score, topic_tags, posted_at
      FROM {_table('fact_reviews')}
      WHERE business_id = @business_id
      ORDER BY posted_at DESC
      LIMIT @limit
    """
    job_config = bigquery.QueryJobConfig(query_parameters=[
        bigquery.ScalarQueryParameter("business_id", "STRING", business_id),
        bigquery.ScalarQueryParameter("limit", "INT64", limit),
    ])
    return [dict(row) for row in get_client().query(query, job_config=job_config).result()]


def get_active_alerts(limit: int = 20) -> list[dict]:
    query = f"""
      SELECT alert_id, type, severity, target_type, target_id, description, created_at
      FROM {_table('fact_alerts')}
      ORDER BY created_at DESC
      LIMIT @limit
    """
    job_config = bigquery.QueryJobConfig(query_parameters=[
        bigquery.ScalarQueryParameter("limit", "INT64", limit)
    ])
    return [dict(row) for row in get_client().query(query, job_config=job_config).result()]


def log_recommendation(rec: dict) -> None:
    table_ref = f"{PROJECT_ID}.{DATASET}.fact_recommendations"
    errors = get_client().insert_rows_json(table_ref, [rec])
    if errors:
        raise RuntimeError(f"Failed to log recommendation: {errors}")


def log_intervention(intervention: dict) -> None:
    table_ref = f"{PROJECT_ID}.{DATASET}.fact_interventions"
    errors = get_client().insert_rows_json(table_ref, [intervention])
    if errors:
        raise RuntimeError(f"Failed to log intervention: {errors}")
