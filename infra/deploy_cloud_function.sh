#!/usr/bin/env bash

set -euo pipefail

PROJECT_ID="${PROJECT_ID:?Set PROJECT_ID first}"
REGION="${REGION:-asia-south1}"
MAPS_API_KEY="${MAPS_API_KEY:?Set MAPS_API_KEY first (Google Maps Platform > Places API key)}"
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

echo "--> Creating the Pub/Sub trigger topic (idempotent)"
gcloud pubsub topics create reviews-ingest-trigger --quiet || true

echo "--> Deploying ingest_reviews_and_alert as a 2nd-gen Cloud Function"
gcloud functions deploy equitour-ingest-reviews \
  --gen2 \
  --region "$REGION" \
  --runtime python312 \
  --source "$REPO_ROOT/cloud_functions" \
  --entry-point main \
  --trigger-topic reviews-ingest-trigger \
  --set-env-vars "GCP_PROJECT=${PROJECT_ID},GCP_LOCATION=${REGION},MAPS_API_KEY=${MAPS_API_KEY}" \
  --memory 512MB \
  --timeout 300s \
  --quiet

echo "--> Creating a daily Cloud Scheduler job to trigger it"
gcloud scheduler jobs create pubsub equitour-daily-review-ingest \
  --location "$REGION" \
  --schedule "0 3 * * *" \
  --topic reviews-ingest-trigger \
  --message-body '{"trigger":"scheduled"}' \
  --quiet || echo "  (job already exists, skipping)"

echo "Done. The function will run daily at 03:00. Trigger it manually with:"
echo "  gcloud pubsub topics publish reviews-ingest-trigger --message='{\"trigger\":\"manual\"}'"
