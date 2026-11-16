from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints


class RecommendRequest(BaseModel):
    # strip_whitespace 让纯空格输入在 API 层就 422,不给业务层留假匹配口子
    query: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=200),
    ] = Field(description="自然语言需求描述")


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
