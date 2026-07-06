#!/usr/bin/env bash
set -euo pipefail
BACKEND_URL="${BACKEND_URL:-http://localhost:8080}"

hr() { printf '\n== %s ' "$1"; printf '=%.0s' $(seq 1 $((60 - ${#1}))); printf '\n'; }

hr "health"
curl -s "${BACKEND_URL}/health" | python3 -m json.tool

hr "GET /api/zones"
curl -s "${BACKEND_URL}/api/zones" | python3 -m json.tool

hr "GET /api/businesses?zone_id=anegundi"
curl -s "${BACKEND_URL}/api/businesses?zone_id=anegundi" | python3 -m json.tool

hr "GET /api/business/bz_sunita_homestay"
curl -s "${BACKEND_URL}/api/business/bz_sunita_homestay" | python3 -m json.tool

hr "GET /api/alerts"
curl -s "${BACKEND_URL}/api/alerts" | python3 -m json.tool

hr "POST /api/tourist/recommend"
curl -s -X POST "${BACKEND_URL}/api/tourist/recommend" \
  -H "Content-Type: application/json" \
  -d '{"query": "I have a free afternoon and want to meet local artisans"}' | python3 -m json.tool

hr "POST /api/business/recommend"
curl -s -X POST "${BACKEND_URL}/api/business/recommend" \
  -H "Content-Type: application/json" \
  -d '{"business_id": "bz_sunita_homestay"}' | python3 -m json.tool

hr "POST /api/gov/query"
curl -s -X POST "${BACKEND_URL}/api/gov/query" \
  -H "Content-Type: application/json" \
  -d '{"query": "which zones need promotional support and why?"}' | python3 -m json.tool

echo ""
echo "Done. If any step above returned an error, check:"
echo "  1. Has the schema been created? (sql/01_schema.sql)"
echo "  2. Has data been loaded? (infra/deploy.sh does this)"
echo "  3. Has the forecast model been trained? (sql/02_forecast_model.sql)"
echo "  4. Does the Cloud Run service account have bigquery.dataEditor,"
echo "     bigquery.jobUser, and aiplatform.user roles?"
