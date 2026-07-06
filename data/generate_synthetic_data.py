

import csv
import math
import random
from datetime import date, timedelta, datetime, timezone

random.seed(42)  # deterministic output — same demo data every run

OUT_DIR = "."
HISTORY_DAYS = 90
FORECAST_DAYS = 14
START_DATE = date.today() - timedelta(days=HISTORY_DAYS)
FESTIVAL_DAY_OFFSET = 68  # a festival lands ~10 weeks in, boosts core zone + spillover

ZONES = [
    {"zone_id": "core", "name": "Hampi Monuments Core",
     "description": "Virupaksha Temple & Vittala Temple circuit — the primary ticketed heritage zone",
     "centroid_lat": 15.3350, "centroid_lng": 76.4600, "safe_capacity": 3000,
     "is_core_zone": True, "baseline": 2100, "local_share_pct": 55},
    {"zone_id": "anegundi", "name": "Anegundi Artisan Cluster",
     "description": "Stone-carving and weaving village, ~5km from the core monument circuit",
     "centroid_lat": 15.3660, "centroid_lng": 76.4770, "safe_capacity": 1200,
     "is_core_zone": False, "baseline": 240, "local_share_pct": 96},
    {"zone_id": "kamalapur", "name": "Kamalapur Homestay Belt",
     "description": "Family-run homestays and home-kitchens near the ruins",
     "centroid_lat": 15.3390, "centroid_lng": 76.4790, "safe_capacity": 900,
     "is_core_zone": False, "baseline": 400, "local_share_pct": 90},
]

BUSINESSES = [
    {"business_id": "bz_guide_desk", "name": "Riverside Guide Desk", "category": "guide", "zone_id": "core",
     "rating": 4.4, "informal": False, "share_of_zone": 0.10},
    {"business_id": "bz_bazaar_eatery", "name": "Bazaar Street Eatery", "category": "restaurant", "zone_id": "core",
     "rating": 4.1, "informal": False, "share_of_zone": 0.14},
    {"business_id": "bz_souvenir_stall", "name": "Heritage Souvenir Stall", "category": "vendor", "zone_id": "core",
     "rating": 3.9, "informal": True, "share_of_zone": 0.08},
    {"business_id": "bz_stone_carving", "name": "Basavaraj Stone Carvings", "category": "artisan", "zone_id": "anegundi",
     "rating": 4.7, "informal": True, "share_of_zone": 0.22},
    {"business_id": "bz_weavers_coop", "name": "Anjanadri Weavers Co-op", "category": "artisan", "zone_id": "anegundi",
     "rating": 4.6, "informal": True, "share_of_zone": 0.20},
    {"business_id": "bz_pottery_house", "name": "Tungabhadra Pottery House", "category": "artisan", "zone_id": "anegundi",
     "rating": 4.5, "informal": True, "share_of_zone": 0.18},
    {"business_id": "bz_millet_kitchen", "name": "Anegundi Millet Kitchen", "category": "restaurant", "zone_id": "anegundi",
     "rating": 4.8, "informal": True, "share_of_zone": 0.16},
    {"business_id": "bz_sunita_homestay", "name": "Sunita's Heritage Homestay", "category": "homestay", "zone_id": "kamalapur",
     "rating": 4.5, "informal": True, "share_of_zone": 0.24},
    {"business_id": "bz_ruinsview_homestay", "name": "Ruins View Homestay", "category": "homestay", "zone_id": "kamalapur",
     "rating": 4.3, "informal": True, "share_of_zone": 0.20},
    {"business_id": "bz_thali_house", "name": "Kamalapur Thali House", "category": "restaurant", "zone_id": "kamalapur",
     "rating": 4.2, "informal": True, "share_of_zone": 0.15},
]

EVENTS = [
    {"event_id": "ev_festival", "name": "Hampi Utsav (Heritage Festival)", "zone_id": "core",
     "start_offset": FESTIVAL_DAY_OFFSET, "duration": 3, "expected_scale": "large"},
]


ANOMALY_BUSINESS = "bz_sunita_homestay"
ANOMALY_START_DAY = HISTORY_DAYS - 5
ANOMALY_FACTOR = 0.62


def weekly_factor(d: date) -> float:
    # weekend (Fri/Sat/Sun) lift, midweek trough
    return {0: 0.85, 1: 0.80, 2: 0.85, 3: 0.95, 4: 1.15, 5: 1.35, 6: 1.25}[d.weekday()]


def trend_factor(day_index: int) -> float:
    # mild upward season trend across the 90 days (approaching peak season)
    return 1.0 + 0.10 * (day_index / HISTORY_DAYS)


def event_boost(zone_id: str, day_index: int) -> float:
    boost = 1.0
    for ev in EVENTS:
        if ev["start_offset"] <= day_index < ev["start_offset"] + ev["duration"]:
            if zone_id == ev["zone_id"]:
                boost *= 1.8
            else:
                boost *= 1.15  # spillover to periphery zones
    return boost


def noise(scale: float = 0.08) -> float:
    return 1.0 + random.uniform(-scale, scale)


def write_csv(filename, fieldnames, rows):
    path = f"{OUT_DIR}/{filename}"
    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
    print(f"wrote {len(rows):>6} rows -> {path}")


def main():
    # dim_zone.csv
    zone_rows = [{
        "zone_id": z["zone_id"], "name": z["name"], "description": z["description"],
        "centroid_lat": z["centroid_lat"], "centroid_lng": z["centroid_lng"],
        "safe_capacity": z["safe_capacity"], "is_core_zone": z["is_core_zone"],
    } for z in ZONES]
    write_csv("dim_zone.csv", list(zone_rows[0].keys()), zone_rows)

    # dim_business.csv
    biz_rows = [{
        "business_id": b["business_id"], "name": b["name"], "category": b["category"],
        "zone_id": b["zone_id"], "lat": None, "lng": None,
        "listed_on_maps": b["category"] != "artisan",  # artisans are the "invisible" businesses
        "is_informal_sector": b["informal"],
        "onboarded_date": (date.today() - timedelta(days=random.randint(30, 400))).isoformat(),
    } for b in BUSINESSES]
    write_csv("dim_business.csv", list(biz_rows[0].keys()), biz_rows)

    # fact_footfall.csv  (zone-level rows + business-level rows, history + forecast placeholder window)
    footfall_rows = []
    zone_daily_totals = {z["zone_id"]: {} for z in ZONES}

    for day_index in range(HISTORY_DAYS):
        d = START_DATE + timedelta(days=day_index)
        for z in ZONES:
            base = z["baseline"] * weekly_factor(d) * trend_factor(day_index) * event_boost(z["zone_id"], day_index) * noise()
            visitors = max(5, round(base))
            zone_daily_totals[z["zone_id"]][d.isoformat()] = visitors
            footfall_rows.append({
                "zone_id": z["zone_id"], "business_id": "", "ts": f"{d.isoformat()}T12:00:00Z",
                "visitor_count": visitors, "source": "synthetic",
            })
            for b in BUSINESSES:
                if b["zone_id"] != z["zone_id"]:
                    continue
                biz_visitors = max(1, round(visitors * b["share_of_zone"] * noise(0.12)))
                if b["business_id"] == ANOMALY_BUSINESS and day_index >= ANOMALY_START_DAY:
                    biz_visitors = max(1, round(biz_visitors * ANOMALY_FACTOR))
                footfall_rows.append({
                    "zone_id": z["zone_id"], "business_id": b["business_id"], "ts": f"{d.isoformat()}T12:00:00Z",
                    "visitor_count": biz_visitors, "source": "synthetic",
                })
    write_csv("fact_footfall.csv", ["zone_id", "business_id", "ts", "visitor_count", "source"], footfall_rows)

    # fact_events.csv
    event_rows = []
    for ev in EVENTS:
        sd = START_DATE + timedelta(days=ev["start_offset"])
        ed = sd + timedelta(days=ev["duration"] - 1)
        event_rows.append({
            "event_id": ev["event_id"], "name": ev["name"], "zone_id": ev["zone_id"],
            "start_date": sd.isoformat(), "end_date": ed.isoformat(), "expected_scale": ev["expected_scale"],
        })
    write_csv("fact_events.csv", ["event_id", "name", "zone_id", "start_date", "end_date", "expected_scale"], event_rows)

    # dim_economic_indicators.csv  
    econ_rows = []
    for z in ZONES:
        econ_rows.append({
            "zone_id": z["zone_id"], "period": date.today().replace(day=1).isoformat(),
            "avg_spend_per_visitor": round(random.uniform(250, 900), 2) if z["is_core_zone"] else round(random.uniform(150, 500), 2),
            "local_business_share_pct": z["local_share_pct"],
        })
    write_csv("dim_economic_indicators.csv", ["zone_id", "period", "avg_spend_per_visitor", "local_business_share_pct"], econ_rows)

    # fact_reviews.csv 
    sample_reviews = {
        "bz_guide_desk": [(4, "Knowledgeable guide, well organized group.", ["service"])],
        "bz_bazaar_eatery": [(3, "Food was fine but very crowded and slow service.", ["crowding", "service"])],
        "bz_souvenir_stall": [(4, "Good variety, prices a bit high near the temple entrance.", ["value"])],
        "bz_stone_carving": [(5, "Incredible craftsmanship, wish more people knew about this place.", ["authenticity"])],
        "bz_weavers_coop": [(5, "Beautiful handwoven textiles, met the artisans themselves.", ["authenticity"])],
        "bz_pottery_house": [(4, "Lovely small workshop, easy to miss if you don't know to look.", ["authenticity"])],
        "bz_millet_kitchen": [(5, "Best meal of the trip, wish it wasn't so hard to find.", ["authenticity", "value"])],
        "bz_sunita_homestay": [
            (3, "Warm hosts but road noise from a nearby construction site was disruptive at night.", ["noise"]),
            (3, "Good breakfast, some late-night traffic noise outside the window.", ["noise"]),
        ],
        "bz_ruinsview_homestay": [(4, "Great view of the ruins from the terrace, quiet stay.", ["value"])],
        "bz_thali_house": [(4, "Generous portions, authentic local thali.", ["value", "authenticity"])],
    }
    review_rows = []
    rid = 0
    for biz_id, reviews in sample_reviews.items():
        for rating, text, tags in reviews:
            rid += 1
            posted = datetime.now(timezone.utc) - timedelta(days=random.randint(1, 20))
            sentiment = round((rating - 3) / 2, 2)  # crude proxy, real pipeline uses Gemini classification
            review_rows.append({
                "review_id": f"rv_{rid:03d}", "business_id": biz_id, "rating": rating,
                "review_text": text, "sentiment_score": sentiment,
                "topic_tags": "|".join(tags), "posted_at": posted.isoformat(),
            })
    write_csv("fact_reviews.csv", ["review_id", "business_id", "rating", "review_text", "sentiment_score", "topic_tags", "posted_at"], review_rows)

    print("\nDone. Load order for BigQuery: dim_zone, dim_business, fact_footfall, "
          "fact_events, dim_economic_indicators, fact_reviews.")


if __name__ == "__main__":
    main()
