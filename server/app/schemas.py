from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints, model_validator

# 理由文案长度上限:后端切片 + Pydantic 响应校验双保险,前端再做展示兜底
REASON_MAX_LEN = 160

MatchMode = Literal["llm", "coarse", "coarse_fallback", "none"]
CardMatchSource = Literal["llm", "llm_semantic", "coarse", "coarse_fallback"]

TagItem = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=32)]


class RecommendRequest(BaseModel):
    # 支持自然语言、纯标签或二者联合匹配;两者同时为空时在 API 层返回 422
    query: Annotated[
        str,
        StringConstraints(strip_whitespace=True, max_length=200),
    ] = Field(default="", description="自然语言需求描述")
    tags: list[TagItem] = Field(
        default_factory=list,
        max_length=10,
        description="参观者勾选的需求标签(可多选)",
    )

    @model_validator(mode="after")
    def validate_query_or_tags(self) -> "RecommendRequest":
        self.tags = list(dict.fromkeys(self.tags))
        if not self.query and not self.tags:
            raise ValueError("请输入技术需求或至少选择一个需求标签")
        return self


class RecommendCard(BaseModel):
    rank: int
    tech_id: str
    name: str
    tags: list[str]
    summary: str
    reason: Annotated[str, StringConstraints(max_length=REASON_MAX_LEN + 1)]
    match_score: int = Field(ge=0, le=100, description="关键词与大模型联合匹配度(0-100)")
    booth_id: str
    booth_name: str
    department: str
    media_count: int = Field(default=0, ge=0)
    match_source: CardMatchSource = Field(default="coarse", description="该卡片的最终筛选来源")


class RecommendResponse(BaseModel):
    query: str
    message: str | None
    match_mode: MatchMode = Field(default="coarse", description="本轮匹配模式: llm / coarse / coarse_fallback / none")
    cards: list[RecommendCard]
