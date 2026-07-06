
CREATE SCHEMA IF NOT EXISTS `equitour_analytics`
OPTIONS (location = 'asia-south1');

-- ---------------------------------------------------------------------
-- dim_zone : the geographic unit interventions and scores are tracked at
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `equitour_analytics.dim_zone` (
  zone_id           STRING NOT NULL,
  name              STRING NOT NULL,
  description       STRING,
  centroid_lat       FLOAT64,
  centroid_lng       FLOAT64,
  safe_capacity     INT64,          -- estimated max safe concurrent visitors
  is_core_zone      BOOL            -- TRUE = high-visibility landmark zone, FALSE = periphery
)
CLUSTER BY zone_id;

-- ---------------------------------------------------------------------
-- dim_business
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `equitour_analytics.dim_business` (
  business_id       STRING NOT NULL,
  name              STRING NOT NULL,
  category          STRING,          -- artisan | restaurant | homestay | vendor | guide
  zone_id           STRING,
  lat               FLOAT64,
  lng               FLOAT64,
  listed_on_maps    BOOL,
  is_informal_sector BOOL,           -- TRUE = unregistered / informal livelihood
  onboarded_date    DATE
)
CLUSTER BY zone_id, business_id;

-- ---------------------------------------------------------------------
-- fact_footfall : core time series driving forecasting + anomaly models
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `equitour_analytics.fact_footfall` (
  zone_id           STRING NOT NULL,
  business_id       STRING,          -- nullable: zone-level rows have NULL business_id
  ts                TIMESTAMP NOT NULL,
  visitor_count     INT64 NOT NULL,
  source            STRING           -- ticketing | mobility_proxy | self_reported | synthetic
)
PARTITION BY DATE(ts)
CLUSTER BY zone_id, business_id;

-- ---------------------------------------------------------------------
-- fact_reviews
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `equitour_analytics.fact_reviews` (
  review_id         STRING NOT NULL,
  business_id       STRING NOT NULL,
  rating            FLOAT64,
  review_text       STRING,
  sentiment_score   FLOAT64,         -- -1..1, populated by Gemini classification job
  topic_tags        ARRAY<STRING>,
  posted_at         TIMESTAMP
)
PARTITION BY DATE(posted_at)
CLUSTER BY business_id;

-- ---------------------------------------------------------------------
-- fact_events
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `equitour_analytics.fact_events` (
  event_id          STRING NOT NULL,
  name              STRING,
  zone_id           STRING,
  start_date        DATE,
  end_date          DATE,
  expected_scale    STRING           -- small | medium | large
);

-- ---------------------------------------------------------------------
-- fact_weather
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `equitour_analytics.fact_weather` (
  zone_id           STRING,
  date              DATE,
  temp_c            FLOAT64,
  precip_mm         FLOAT64,
  condition         STRING
)
PARTITION BY date
CLUSTER BY zone_id;

-- ---------------------------------------------------------------------
-- dim_economic_indicators
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `equitour_analytics.dim_economic_indicators` (
  zone_id                  STRING,
  period                   DATE,
  avg_spend_per_visitor    FLOAT64,
  local_business_share_pct FLOAT64
);

-- ---------------------------------------------------------------------
-- fact_recommendations : output of the Recommendation Agent (Section 8)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `equitour_analytics.fact_recommendations` (
  recommendation_id   STRING NOT NULL,
  target_type         STRING,        -- business | zone
  target_id           STRING,
  recommendation_text STRING,
  rationale           STRING,
  supporting_evidence  ARRAY<STRING>,
  confidence          FLOAT64,
  expected_impact     STRING,
  status              STRING,        -- suggested | accepted | dismissed | implemented
  created_at          TIMESTAMP
)
PARTITION BY DATE(created_at);

-- ---------------------------------------------------------------------
-- fact_alerts : output of the Anomaly Agent (Section 10)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `equitour_analytics.fact_alerts` (
  alert_id     STRING NOT NULL,
  type         STRING,               -- anomaly | emergency | recommendation
  severity     STRING,               -- low | medium | high | critical
  target_type  STRING,               -- zone | business
  target_id    STRING,
  description  STRING,
  evidence     STRING,
  created_at   TIMESTAMP
)
PARTITION BY DATE(created_at);

-- ---------------------------------------------------------------------
-- fact_community_feedback
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `equitour_analytics.fact_community_feedback` (
  feedback_id  STRING NOT NULL,
  zone_id      STRING,
  category     STRING,
  feedback_text STRING,
  status       STRING,               -- open | routed | resolved
  submitted_at TIMESTAMP
)
PARTITION BY DATE(submitted_at)
CLUSTER BY zone_id;

-- ---------------------------------------------------------------------
-- fact_interventions 
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `equitour_analytics.fact_interventions` (
  intervention_id      STRING NOT NULL,
  recommendation_id    STRING,        -- FK to fact_recommendations, nullable if manual
  target_type          STRING,
  target_id            STRING,
  action_taken         STRING,
  implemented_at        TIMESTAMP,
  metric_before         FLOAT64,       -- e.g. 7-day avg footfall before
  metric_after          FLOAT64,       -- e.g. 7-day avg footfall after (populated later)
  measured_at            TIMESTAMP
)
PARTITION BY DATE(implemented_at);
