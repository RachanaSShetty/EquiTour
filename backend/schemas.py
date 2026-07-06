
from pydantic import BaseModel, Field


class TouristQueryRequest(BaseModel):
    query: str = Field(..., min_length=1, examples=["I have a free afternoon and love handicrafts"])


class BusinessRecommendRequest(BaseModel):
    business_id: str


class GovQueryRequest(BaseModel):
    query: str = Field(..., min_length=1)


class MarkImplementedRequest(BaseModel):
    business_id: str
    recommendation_id: str | None = None
    action: str


class HealthResponse(BaseModel):
    status: str
    project: str
    dataset: str
