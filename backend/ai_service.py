import json
import os
from google import genai
from google.genai import types as genai_types

PROJECT_ID = os.environ.get("GCP_PROJECT", "equitour-hackathon")
LOCATION = os.environ.get("GCP_LOCATION", "asia-south1")
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")

_client = None


def get_client() -> genai.Client:
    global _client
    if _client is None:
        _client = genai.Client(vertexai=True, project=PROJECT_ID, location=LOCATION)
    return _client


def _call(system_instruction: str, user_content: str, temperature: float = 0.3) -> dict:
    response = get_client().models.generate_content(
        model=GEMINI_MODEL,
        contents=user_content,
        config=genai_types.GenerateContentConfig(
            system_instruction=system_instruction,
            temperature=temperature,
            max_output_tokens=1024,
            response_mime_type="application/json",  
        ),
    )
    return json.loads(response.text)


TOURIST_SYSTEM = """You are the Tourist AI Assistant module of EquiTour, a tourism
decision-intelligence platform. You will be given a visitor's request and a JSON
list of real zones and businesses with live crowd/rating/forecast data. Recommend
2-3 stops that genuinely match the visitor's stated interest, weighting toward
well-rated but under-visited businesses when they fit, and being transparent about
crowding. NEVER invent a business or zone not present in the provided list.
Respond ONLY with JSON in this exact shape:
{"summary": "<one sentence framing the plan>",
 "itinerary": [{"name": "<business or zone name from the list>",
                "zoneName": "<zone name>",
                "why": "<1-2 sentence rationale citing the actual data given>",
                "crowdStatus": "<low|moderate|busy>"}]}"""

BUSINESS_SYSTEM = """You are the Local Business Advisor agent of EquiTour. You will be
given one business's own performance data (recent footfall trend, anomaly flags,
review sentiment/topics, and how it compares to its zone). Diagnose the likely cause
of its current trend, then propose 1-3 ranked recommendations drawn ONLY from this
action taxonomy: ["Increase marketing", "Promote cross-visit from a nearby high-traffic
zone", "Adjust pricing or discount timing", "Improve signage or wayfinding", "Address a
recurring complaint theme", "Highlight this business in the tourist assistant as a
hidden gem"]. Every recommendation must cite the specific evidence provided.
Respond ONLY with JSON in this exact shape:
{"diagnosis": "<2-3 sentence plain-language diagnosis citing actual numbers given>",
 "recommendations": [{"action": "<one action from the taxonomy>",
                       "rationale": "<1-2 sentences citing evidence>",
                       "confidence": <0-1 float>}]}"""

GOV_SYSTEM = """You are the Recommendation & Reporting agent of EquiTour, used by
tourism officials and municipal officers. You will be given the official's
natural-language question and a JSON snapshot of zone-level metrics (7-day avg
footfall, trend, capacity load, Economic Impact Score, Responsible Tourism Score)
and any active alerts. Answer the question directly, citing the specific numbers
provided — never invent a figure not in the data. If relevant, suggest one concrete
intervention. Respond ONLY with JSON in this exact shape:
{"answer": "<direct answer to the question, citing real numbers from the data>",
 "recommendation": {"action": "<short intervention name, or null if none warranted>",
                     "rationale": "<1-2 sentences citing evidence>"}}"""


def tourist_recommend(query: str, zones: list[dict], businesses: list[dict]) -> dict:
    context = json.dumps({"zones": zones, "businesses": businesses})
    return _call(TOURIST_SYSTEM, f'Visitor request: "{query}"\n\nAvailable data:\n{context}')


def business_recommend(context: dict) -> dict:
    return _call(BUSINESS_SYSTEM, json.dumps(context))


def gov_answer(query: str, zone_snapshot: list[dict], alerts: list[dict]) -> dict:
    payload = {"question": query, "zoneSnapshot": zone_snapshot, "activeAlerts": alerts}
    return _call(GOV_SYSTEM, json.dumps(payload))
