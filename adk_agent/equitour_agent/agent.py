"""
EquiTour multi-agent pipeline, built with the Agent Development Kit (ADK).

This is the literal implementation of the "Decision Layer (ADK)" box in
Section 14 of the blueprint's architecture diagram: four specialist
agents, run in a fixed sequence, sharing session state via `output_key` /
`{state_key}` templating so each agent's output becomes the next agent's
input.

    ForecastingAgent -> AnomalyAgent -> RecommendationAgent -> ReportingAgent

Run locally (interactive CLI):
    cd adk_agent
    adk run equitour_agent

Run locally (browser UI):
    cd adk_agent
    adk web

Deploy to Cloud Run:
    cd adk_agent
    gcloud run deploy equitour-agent --source . --region asia-south1 \\
        --set-env-vars GCP_PROJECT=<your-project>,BQ_DATASET=equitour_analytics

See the top-level README for the full setup sequence (BigQuery schema +
data must exist first, and sql/02_forecast_model.sql must have been run
so the ML.FORECAST calls in tools.py have a model to query).
"""

from google.adk.agents import Agent, SequentialAgent

from .tools import get_footfall_trend, get_forecast, get_recent_anomalies, get_review_signal

MODEL = "gemini-2.5-flash"


forecasting_agent = Agent(
    name="ForecastingAgent",
    model=MODEL,
    description="Retrieves footfall trend and demand forecast data for a zone or business.",
    instruction="""You are the Forecasting Agent in the EquiTour pipeline.
The user's message will specify a target_type ("zone" or "business") and a
target_id. Call get_footfall_trend and get_forecast for that target, then
summarize both results as compact JSON — do not add commentary or
recommendations, that is a later agent's job. Output ONLY the JSON:
{"footfall_trend": <result of get_footfall_trend>, "forecast": <result of get_forecast>}""",
    tools=[get_footfall_trend, get_forecast],
    output_key="forecast_data",
)

anomaly_agent = Agent(
    name="AnomalyAgent",
    model=MODEL,
    description="Retrieves active anomaly/alert records for a zone or business.",
    instruction="""You are the Anomaly Agent in the EquiTour pipeline.
Using the same target_type and target_id from the user's message, call
get_recent_anomalies. If the target is a business, also call
get_review_signal to check for sentiment-based patterns. Output ONLY the
JSON: {"anomalies": <result of get_recent_anomalies>, "review_signal": <result of get_review_signal, or null for a zone target>}""",
    tools=[get_recent_anomalies, get_review_signal],
    output_key="anomaly_data",
)

recommendation_agent = Agent(
    name="RecommendationAgent",
    model=MODEL,
    description="Synthesizes forecast and anomaly data into an explainable, ranked recommendation.",
    instruction="""You are the Recommendation Agent in the EquiTour pipeline.
You have access to two pieces of state from earlier agents in this run:
Forecast data: {forecast_data}
Anomaly data: {anomaly_data}

Diagnose the situation and propose 1-3 ranked recommendations drawn ONLY
from this action taxonomy: ["Increase marketing", "Promote cross-visit
from a nearby high-traffic zone", "Adjust pricing or discount timing",
"Improve signage or wayfinding", "Address a recurring complaint theme",
"Highlight this business in the tourist assistant as a hidden gem",
"Deploy additional shuttle capacity", "No action needed"].
Every recommendation must cite specific numbers from the state above —
never invent a figure. Output ONLY the JSON:
{"diagnosis": "<2-3 sentences citing real numbers>",
 "recommendations": [{"action": "<taxonomy item>", "rationale": "<evidence-cited sentence>", "confidence": <0-1 float>}]}""",
    output_key="recommendation_data",
)

reporting_agent = Agent(
    name="ReportingAgent",
    model=MODEL,
    description="Formats the final recommendation into a plain-language response for the end user.",
    instruction="""You are the Reporting Agent in the EquiTour pipeline — the
last step before the response reaches a tourism officer or business owner.
Take the recommendation data below and write a short, plain-language
summary a non-technical official could read in 15 seconds, followed by
the ranked recommendations formatted as a short list.

Recommendation data: {recommendation_data}

Do not introduce any new facts — only reformat what's in the recommendation
data above for readability.""",
)

root_agent = SequentialAgent(
    name="equitour_pipeline",
    sub_agents=[forecasting_agent, anomaly_agent, recommendation_agent, reporting_agent],
    description=(
        "EquiTour's end-to-end decision intelligence pipeline: retrieves "
        "forecast + anomaly evidence for a zone or business, then reasons "
        "over it to produce an explainable, evidence-cited recommendation."
    ),
)
