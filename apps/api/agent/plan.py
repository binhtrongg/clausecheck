"""The search plan the planner returns: one structured answer, parsed at the edge."""

import logging
from typing import Literal, Self

from pydantic import BaseModel, Field, ValidationError, model_validator

logger = logging.getLogger(__name__)

Intent = Literal["legal_qa", "calc", "check_contract", "out_of_scope", "chitchat"]
RiskFlag = Literal["injection", "missing_info", "out_of_scope"]
CalcToolName = Literal["calc_severance", "calc_overtime", "calc_leave"]

# Over this many queries in a plan, the rest are dropped by the executor, not by the model.
HARD_MAX_QUERIES = 12


class PlannedQuery(BaseModel):
    tool: Literal["search_law", "get_article"]
    law_id: str = Field(description="Mã bộ luật, lấy từ danh sách được cung cấp")
    q: str | None = Field(default=None, description="Truy vấn cho search_law")
    article: int | None = Field(default=None, gt=0, description="Số điều cho get_article")

    @model_validator(mode="after")
    def _has_its_argument(self) -> Self:
        if self.tool == "search_law" and not (self.q and self.q.strip()):
            raise ValueError("search_law needs q")
        if self.tool == "get_article" and self.article is None:
            raise ValueError("get_article needs article")
        return self


class PlannedCalc(BaseModel):
    tool: CalcToolName
    # The calculator's own arguments as a JSON object; the tool validates them.
    arguments: str


class SearchPlan(BaseModel):
    intent: Intent
    risk_flags: list[RiskFlag] = Field(default_factory=list)
    queries: list[PlannedQuery] = Field(default_factory=list, max_length=HARD_MAX_QUERIES)
    calc: PlannedCalc | None = None
    needs_attachment: bool = False


def parse_plan(arguments: str) -> SearchPlan | None:
    """None when the model's arguments do not fit: the caller falls back to dense search."""
    try:
        return SearchPlan.model_validate_json(arguments)
    except ValidationError:
        logger.warning("planner output does not fit the plan schema")
        return None
