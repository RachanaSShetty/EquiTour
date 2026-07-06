import os
import uuid
import pathlib
from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

import bq_service
import ai_service
from schemas import (
    TouristQueryRequest,
    BusinessRecommendRequest,
    GovQueryRequest,
    MarkImplementedRequest,
    HealthResponse,
)

STATIC_DIR = pathlib.Path(__file__).parent / "static"

app = FastAPI(
    title="EquiTour API",
    description="Decision intelligence API for inclusive tourism — see the companion blueprint document.",
    version="1.0.0",
)


app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@app.get("/")
def serve_frontend():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/health", response_model=HealthResponse)
def health():
    return HealthResponse(status="ok", project=bq_service.PROJECT_ID, dataset=bq_service.DATASET)


@app.get("/api/zones")
def get_zones():
    """All zones with their live-computed metrics - powers the government dashboard's zone table."""
    zones = bq_service.list_zones()
    out = []
    for z in zones:
        try:
            metrics = bq_service.zone_metrics(z["zone_id"])
        except ValueError as e:
            raise HTTPException(status_code=422, detail=str(e))
        out.append({**z, **metrics})
    return out


@app.get("/api/businesses")
def get_businesses(zone_id: str | None = None):
    return bq_service.list_businesses(zone_id)


@app.get("/api/business/{business_id}")
def get_business_detail(business_id: str):
    businesses = bq_service.list_businesses()
    match = next((b for b in businesses if b["business_id"] == business_id), None)
    if not match:
        raise HTTPException(status_code=404, detail="business not found")
    try:
        metrics = bq_service.business_metrics(business_id)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    reviews = bq_service.get_recent_reviews(business_id)
    return {**match, **metrics, "reviews": reviews}


@app.get("/api/zone/{zone_id}/forecast")
def get_zone_forecast(zone_id: str, horizon_days: int = 7):
    try:
        return bq_service.get_forecast("zone", zone_id, horizon_days)
    except Exception as e:
        raise HTTPException(status_code=422, detail=f"forecast unavailable: {e}")


@app.get("/api/business/{business_id}/forecast")
def get_business_forecast(business_id: str, horizon_days: int = 7):
    try:
        return bq_service.get_forecast("business", business_id, horizon_days)
    except Exception as e:
        raise HTTPException(status_code=422, detail=f"forecast unavailable: {e}")


@app.get("/api/alerts")
def get_alerts():
    return bq_service.get_active_alerts()


@app.post("/api/tourist/recommend")
def tourist_recommend(req: TouristQueryRequest):
    """Natural-language itinerary planning (Section 6/7 of the blueprint)."""
    zones = bq_service.list_zones()
    zone_summaries = []
    for z in zones:
        metrics = bq_service.zone_metrics(z["zone_id"])
        zone_summaries.append({"name": z["name"], "tagline": z.get("description", ""), **metrics})

    businesses = bq_service.list_businesses()
    biz_summaries = [
        {"name": b["name"], "category": b["category"], "zoneId": b["zone_id"],
         "listedOnMaps": b["listed_on_maps"]}
        for b in businesses
    ]
    try:
        return ai_service.tourist_recommend(req.query, zone_summaries, biz_summaries)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"AI reasoning failed: {e}")


@app.post("/api/business/recommend")
def business_recommend(req: BusinessRecommendRequest):
    """Diagnosis + recommendations for one business (Section 8 of the blueprint)."""
    try:
        biz_metrics = bq_service.business_metrics(req.business_id)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    reviews = bq_service.get_recent_reviews(req.business_id)

    context = {
        "business_id": req.business_id,
        **biz_metrics,
        "reviewTopics": [
            {"rating": r["rating"], "topics": r["topic_tags"], "text": r["review_text"]}
            for r in reviews
        ],
    }
    try:
        result = ai_service.business_recommend(context)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"AI reasoning failed: {e}")

    for rec in result.get("recommendations", []):
        bq_service.log_recommendation({
            "recommendation_id": str(uuid.uuid4()),
            "target_type": "business",
            "target_id": req.business_id,
            "recommendation_text": rec["action"],
            "rationale": rec["rationale"],
            "supporting_evidence": [],
            "confidence": rec.get("confidence", 0.5),
            "expected_impact": "",
            "status": "suggested",
            "created_at": datetime.now(timezone.utc).isoformat(),
        })
    return result


@app.post("/api/business/mark-implemented")
def mark_implemented(req: MarkImplementedRequest):
    try:
        metric_before = bq_service.business_metrics(req.business_id)["last7DayAvgVisitors"]
    except ValueError:
        metric_before = None
    bq_service.log_intervention({
        "intervention_id": str(uuid.uuid4()),
        "recommendation_id": req.recommendation_id,
        "target_type": "business",
        "target_id": req.business_id,
        "action_taken": req.action,
        "implemented_at": datetime.now(timezone.utc).isoformat(),
        "metric_before": metric_before,
        "metric_after": None,
        "measured_at": None,
    })
    return {"status": "logged"}


@app.post("/api/gov/query")
def gov_query(req: GovQueryRequest):
    zones = bq_service.list_zones()
    zone_snapshot = [{"zone": z["name"], **bq_service.zone_metrics(z["zone_id"])} for z in zones]
    alerts = bq_service.get_active_alerts()
    try:
        return ai_service.gov_answer(req.query, zone_snapshot, alerts)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"AI reasoning failed: {e}")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=int(os.environ.get("PORT", 8080)))
