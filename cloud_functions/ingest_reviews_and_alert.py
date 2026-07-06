

import json
import os
from datetime import datetime, timezone

import functions_framework
from cloudevents.http import CloudEvent
from google.cloud import bigquery
from google.cloud import pubsub_v1
from google import genai
from google.genai import types as genai_types



PROJECT_ID = os.environ.get("GCP_PROJECT", "equitour-hackathon")
DATASET = "equitour_analytics"
ALERT_TOPIC = f"projects/{PROJECT_ID}/topics/equitour-alerts"
LOCATION = os.environ.get("GCP_LOCATION", "asia-south1")
GEMINI_MODEL = "gemini-2.5-flash"

bq_client = bigquery.Client(project=PROJECT_ID)
publisher = pubsub_v1.PublisherClient()
genai_client = genai.Client(vertexai=True, project=PROJECT_ID, location=LOCATION)

SENTIMENT_PROMPT = """You are a review-classification module for a tourism
decision-intelligence platform. Given a review's text, respond ONLY with
JSON in this exact shape, no other text:

{{"sentiment_score": <float from -1.0 (very negative) to 1.0 (very positive)>,
  "topic_tags": [<one or more of: "safety", "cleanliness", "value", "noise",
  "service", "authenticity", "crowding", "accessibility", "other">]}}

Review text: {review_text}
"""


def classify_review(review_text: str) -> dict:
    """Call Gemini (via the google-genai SDK) to classify sentiment + topics."""
    response = genai_client.models.generate_content(
        model=GEMINI_MODEL,
        contents=SENTIMENT_PROMPT.format(review_text=review_text),
        config=genai_types.GenerateContentConfig(temperature=0, max_output_tokens=200),
    )
    raw = response.text.strip().removeprefix("```json").removesuffix("```").strip()
    return json.loads(raw)


def fetch_new_reviews_for_business(business_id: str, place_id: str) -> list[dict]:
    raise NotImplementedError("Wire up Places API credentials to enable live ingestion")


def load_reviews_to_bigquery(rows: list[dict]) -> None:
    table_ref = f"{PROJECT_ID}.{DATASET}.fact_reviews"
    errors = bq_client.insert_rows_json(table_ref, rows)
    if errors:
        raise RuntimeError(f"BigQuery insert errors: {errors}")


def check_and_publish_sentiment_anomaly(business_id: str) -> None:
    
    query = f"""
      SELECT tag, COUNT(*) AS mentions, AVG(sentiment_score) AS avg_sentiment
      FROM `{PROJECT_ID}.{DATASET}.fact_reviews`, UNNEST(topic_tags) AS tag
      WHERE business_id = @business_id
        AND DATE(posted_at) >= DATE_SUB(CURRENT_DATE(), INTERVAL 7 DAY)
      GROUP BY tag
      HAVING COUNT(*) >= 3 AND AVG(sentiment_score) < -0.2
    """
    job = bq_client.query(
        query,
        job_config=bigquery.QueryJobConfig(
            query_parameters=[bigquery.ScalarQueryParameter("business_id", "STRING", business_id)]
        ),
    )
    for row in job.result():
        alert = {
            "alert_id": f"{business_id}-{row.tag}-{datetime.now(timezone.utc).isoformat()}",
            "type": "anomaly",
            "severity": "medium",
            "target_type": "business",
            "target_id": business_id,
            "description": (
                f"{row.mentions} reviews in the last 7 days mention '{row.tag}' "
                f"with average sentiment {row.avg_sentiment:.2f} — a recurring "
                f"pattern, not an isolated review."
            ),
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        publisher.publish(ALERT_TOPIC, json.dumps(alert).encode("utf-8"))


@functions_framework.cloud_event
def main(cloud_event: CloudEvent) -> str:
    
    businesses = bq_client.query(
        f"SELECT business_id, name FROM `{PROJECT_ID}.{DATASET}.dim_business` "
        f"WHERE listed_on_maps = TRUE"
    ).result()

    for biz in businesses:
        try:
            raw_reviews = fetch_new_reviews_for_business(biz.business_id, place_id=None)
        except NotImplementedError:
            continue  

        classified_rows = []
        for r in raw_reviews:
            classification = classify_review(r["text"])
            classified_rows.append({
                "review_id": r["review_id"],
                "business_id": biz.business_id,
                "rating": r.get("rating"),
                "review_text": r["text"],
                "sentiment_score": classification["sentiment_score"],
                "topic_tags": classification["topic_tags"],
                "posted_at": r["time"],
            })

        if classified_rows:
            load_reviews_to_bigquery(classified_rows)
            check_and_publish_sentiment_anomaly(biz.business_id)

    return "ok"
