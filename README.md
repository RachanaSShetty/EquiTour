# EquiTour - AI Decision Intelligence Platform for Inclusive Tourism

EquiTour helps tourists discover authentic, less-crowded experiences, while giving local businesses and tourism officials the same real-time intelligence a big city would have. It analyzes visitor flow, business performance, and community sentiment across a destination to close the gap between a few busy landmarks and the equally worthwhile businesses just minutes away.
Explore it from three perspectives below - a tourist planning a visit, a local business owner, and a tourism officer - to see how the same underlying AI supports each of their decisions.

## What's in this project

```
equitour/
├── app/
│   └── equitour_prototype.html      # zero-setup interactive demo (Path A)
├── backend/                          # FastAPI service on Cloud Run (Path B)
│   ├── main.py                       # API endpoints
│   ├── bq_service.py                 # BigQuery query layer
│   ├── ai_service.py                 # Gemini reasoning layer
│   ├── schemas.py
│   ├── requirements.txt
│   ├── Dockerfile
│   └── .env.example
├── adk_agent/                        # multi-agent pipeline (Agent Development Kit)
│   ├── equitour_agent/
│   │   ├── agent.py                  # Forecasting → Anomaly → Recommendation → Reporting
│   │   ├── tools.py                  # BigQuery-backed tool functions
│   │   └── .env.example
│   └── requirements.txt
├── cloud_functions/
│   ├── ingest_reviews_and_alert.py   # Places API → Gemini sentiment → BigQuery → Pub/Sub
│   └── requirements.txt
├── sql/
│   ├── 01_schema.sql                 # full BigQuery DDL
│   ├── 02_forecast_model.sql         # BigQuery ML ARIMA_PLUS forecasting
│   └── 03_anomaly_and_scoring.sql    # anomaly detection + Economic Impact Score
├── data/
│   ├── generate_synthetic_data.py    # seeded synthetic data generator
│   └── *.csv                         # already-generated sample data
├── infra/
│   ├── deploy.sh                     # one-command GCP deployment
│   └── deploy_cloud_function.sh      # separate (needs a Maps API key)
└── scripts/
    └── test_backend.sh               # curl smoke tests for every endpoint
```
---


## Full GCP deployment, step by step

### Step 0 - Prerequisites

Install these once:

```bash
# Google Cloud CLI — https://cloud.google.com/sdk/docs/install
gcloud --version

# Python 3.12+
python3 --version

# (bq and gcloud functions/run commands below all come bundled with the gcloud CLI)
```

### Step 1 - Authenticate and set your project

```bash
gcloud auth login
gcloud auth application-default login    # lets local Python code use your credentials too
gcloud projects create equitour-hackathon --name="EquiTour"   
export PROJECT_ID=equitour-hackathon
export REGION=asia-south1        # or any region with BigQuery + Vertex AI availability
gcloud config set project "$PROJECT_ID"
gcloud billing projects link "$PROJECT_ID" --billing-account=YOUR_BILLING_ACCOUNT_ID
```

### Step 2 - Run the one-command deployment

This single script does everything: enables APIs, creates the BigQuery dataset and tables, generates and loads sample data, trains the forecasting model, creates the alerts Pub/Sub topic, deploys the FastAPI backend to Cloud Run, and grants the right IAM roles.

```bash
cd equitour
chmod +x infra/deploy.sh infra/deploy_cloud_function.sh scripts/test_backend.sh
./infra/deploy.sh
```


```
Done. Backend URL: https://equitour-backend-xxxxxxxx-el.a.run.app
```

### Step 3 - Verify it's actually working

```bash
export BACKEND_URL=https://equitour-backend-xxxxxxxx-el.a.run.app   # from Step 2's output
./scripts/test_backend.sh
```

You can also hit it directly:

```bash
curl "$BACKEND_URL/api/zones" | python3 -m json.tool
curl -X POST "$BACKEND_URL/api/gov/query" \
  -H "Content-Type: application/json" \
  -d '{"query": "which zone needs promotional support and why?"}'
```

Or open `${BACKEND_URL}/docs` in a browser — FastAPI auto-generates an interactive Swagger UI for every endpoint.

### Step 4 - Run the ADK multi-agent pipeline


```bash
cd adk_agent
pip install -r requirements.txt --break-system-packages   # or use a venv
cp equitour_agent/.env.example equitour_agent/.env
# edit equitour_agent/.env and set GOOGLE_CLOUD_PROJECT to your PROJECT_ID

# Interactive terminal chat:
adk run equitour_agent
# then type e.g.: target_type=zone target_id=anegundi

# Or the browser UI (recommended — shows each agent's step and state):
adk web
# open http://localhost:8000
```

To deploy it as its own Cloud Run service instead of running it locally:

```bash
cd adk_agent
gcloud run deploy equitour-agent --source . --region "$REGION" \
  --set-env-vars "GCP_PROJECT=${PROJECT_ID},BQ_DATASET=equitour_analytics,GOOGLE_GENAI_USE_VERTEXAI=true,GOOGLE_CLOUD_PROJECT=${PROJECT_ID},GOOGLE_CLOUD_LOCATION=${REGION}"
```

### Step 5 - (Optional) Deploy the review-ingestion Cloud Function


```bash
# Get a key: https://console.cloud.google.com/google/maps-apis/credentials
export MAPS_API_KEY=your-places-api-key
./infra/deploy_cloud_function.sh
```

This deploys the function, creates its trigger topic, and sets up a daily Cloud Scheduler job. Trigger it manually to test:

```bash
gcloud pubsub topics publish reviews-ingest-trigger --message='{"trigger":"manual"}'
gcloud functions logs read equitour-ingest-reviews --gen2 --region "$REGION" --limit 20
```

---


## Troubleshooting

- **`bq query` fails with "Dataset not found"** — the schema step (Step 2) didn't complete; re-run `bq query --use_legacy_sql=false < sql/01_schema.sql` manually and check for errors.
- **Forecast endpoints return 422** — the BigQuery ML model hasn't finished training yet, or `sql/02_forecast_model.sql` errored partway. Re-run it manually and watch for errors; `CREATE OR REPLACE MODEL` can take a few minutes.
- **AI endpoints return 502** — usually a permissions issue. Confirm the Cloud Run service account has `roles/aiplatform.user`, and that the Vertex AI API is enabled (`gcloud services list --enabled | grep aiplatform`).
- **`adk run` can't find `root_agent`** — you must run the command from inside `adk_agent/` (one level above the `equitour_agent/` package), not from inside `equitour_agent/` itself.
- **CORS errors calling the backend from a browser** — the backend already sets `allow_origins=["*"]` for the hackathon; if you still see CORS errors, check you're calling the `https://` Cloud Run URL, not `http://`.
