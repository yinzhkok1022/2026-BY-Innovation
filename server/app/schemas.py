from pydantic import BaseModel, Field


class RecommendRequest(BaseModel):
    query: str = Field(min_length=1, max_length=200, description="自然语言需求描述")


class RecommendCard(BaseModel):
    rank: int
    tech_id: str
    name: str
    tags: list[str]
    summary: str
    reason: str
    booth_id: str
    booth_name: str
    department: str


class RecommendResponse(BaseModel):
    query: str
    message: str | None
    cards: list[RecommendCard]
