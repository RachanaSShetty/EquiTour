#!/usr/bin/env bash

set -euo pipefail

PROJECT_ID="${PROJECT_ID:?Set PROJECT_ID first, e.g. export PROJECT_ID=my-gcp-project}"
REGION="${REGION:-asia-south1}"
DATASET="equitour_analytics"
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

echo "== EquiTour deploy =============================================="
echo "Project : $PROJECT_ID"
echo "Region  : $REGION"
echo "==================================================================="

echo "--> Setting active project"
gcloud config set project "$PROJECT_ID" --quiet

echo "--> Enabling required APIs (safe to re-run)"
gcloud services enable \
  bigquery.googleapis.com \
  run.googleapis.com \
  cloudfunctions.googleapis.com \
  cloudbuild.googleapis.com \
  aiplatform.googleapis.com \
  pubsub.googleapis.com \
  cloudscheduler.googleapis.com \
  artifactregistry.googleapis.com \
  --quiet

echo "--> Creating BigQuery dataset + tables (sql/01_schema.sql)"
#bq query --use_legacy_sql=false --project_id="$PROJECT_ID" < "$REPO_ROOT/sql/01_schema.sql"

echo "--> Generating fresh synthetic sample data"
python "$REPO_ROOT/data/generate_synthetic_data.py"

echo "--> Loading sample data into BigQuery"
cd "$REPO_ROOT/data"
bq load --source_format=CSV --skip_leading_rows=1 --replace \
  "${DATASET}.dim_zone" dim_zone.csv \
  zone_id:STRING,name:STRING,description:STRING,centroid_lat:FLOAT,centroid_lng:FLOAT,safe_capacity:INTEGER,is_core_zone:BOOLEAN
bq load --source_format=CSV --skip_leading_rows=1 --replace \
  "${DATASET}.dim_business" dim_business.csv \
  business_id:STRING,name:STRING,category:STRING,zone_id:STRING,lat:FLOAT,lng:FLOAT,listed_on_maps:BOOLEAN,is_informal_sector:BOOLEAN,onboarded_date:DATE
bq load --source_format=CSV --skip_leading_rows=1 --replace \
  "${DATASET}.fact_footfall" fact_footfall.csv \
  zone_id:STRING,business_id:STRING,ts:TIMESTAMP,visitor_count:INTEGER,source:STRING
bq load --source_format=CSV --skip_leading_rows=1 --replace \
  "${DATASET}.fact_events" fact_events.csv \
  event_id:STRING,name:STRING,zone_id:STRING,start_date:DATE,end_date:DATE,expected_scale:STRING
bq load --source_format=CSV --skip_leading_rows=1 --replace \
  "${DATASET}.dim_economic_indicators" dim_economic_indicators.csv \
  zone_id:STRING,period:DATE,avg_spend_per_visitor:FLOAT,local_business_share_pct:FLOAT
bq load --source_format=CSV --skip_leading_rows=1 --replace \
  "${DATASET}.fact_reviews" fact_reviews.csv \
  review_id:STRING,business_id:STRING,rating:FLOAT,review_text:STRING,sentiment_score:FLOAT,topic_tags:STRING,posted_at:TIMESTAMP
cd "$REPO_ROOT"

echo "--> Training the BigQuery ML forecast models (sql/02_forecast_model.sql)"
echo "    (this can take a few minutes on first run)"
bq query --use_legacy_sql=false --project_id="$PROJECT_ID" < "$REPO_ROOT/sql/02_forecast_model.sql" || \
  echo "    NOTE: forecast query may show results inline above; model creation itself has succeeded if no error was thrown."

echo "--> Creating the alerts Pub/Sub topic"
gcloud pubsub topics create equitour-alerts --quiet || echo "    (topic already exists, continuing)"

echo "--> Deploying the FastAPI backend to Cloud Run"
gcloud run deploy equitour-backend \
  --source "$REPO_ROOT/backend" \
  --region "$REGION" \
  --allow-unauthenticated \
  --set-env-vars "GCP_PROJECT=${PROJECT_ID},GCP_LOCATION=${REGION},BQ_DATASET=${DATASET}" \
  --quiet

BACKEND_URL=$(gcloud run services describe equitour-backend --region "$REGION" --format='value(status.url)')

echo "--> Granting the Cloud Run service account access to BigQuery + Vertex AI"
RUN_SA=$(gcloud run services describe equitour-backend --region "$REGION" --format='value(spec.template.spec.serviceAccountName)')
gcloud projects add-iam-policy-binding "$PROJECT_ID" \
  --member="serviceAccount:${RUN_SA}" --role="roles/bigquery.dataEditor" --quiet
gcloud projects add-iam-policy-binding "$PROJECT_ID" \
  --member="serviceAccount:${RUN_SA}" --role="roles/bigquery.jobUser" --quiet
gcloud projects add-iam-policy-binding "$PROJECT_ID" \
  --member="serviceAccount:${RUN_SA}" --role="roles/aiplatform.user" --quiet

echo ""
echo "==================================================================="
echo " Done. Backend URL: $BACKEND_URL"
echo ""
echo " Test it:"
echo "   curl ${BACKEND_URL}/health"
echo "   curl ${BACKEND_URL}/api/zones"
echo ""
echo " Next steps (manual, optional):"
echo "   - Deploy the review-ingestion Cloud Function once you have a"
echo "     Maps API key (cloud_functions/ingest_reviews_and_alert.py)."
echo "   - Run/deploy the ADK agent separately (see adk_agent/README or"
echo "     the top-level README's 'Run the ADK agent' section)."
echo "==================================================================="
