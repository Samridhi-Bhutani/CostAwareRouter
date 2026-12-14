from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, Field

from ..router.decide import MODES


class RouteRequestBody(BaseModel):
    query: str = Field(..., min_length=1, max_length=4000)
    attached_docs: List[str] = Field(default_factory=list, description="Document IDs or filenames from /api/documents")
    mode: str = Field("full", description=f"Live requests use full. Dry-run modes: {', '.join(MODES)}")
    complexity_threshold: Optional[float] = Field(None, ge=0, le=100)
    expected_route: Optional[str] = None
    dry_run: bool = Field(False, description="Return the routing decision only; no model is called and nothing is logged.")


class RetrieveBody(BaseModel):
    query: str = Field(..., min_length=1, max_length=4000)
    attached_docs: List[str] = Field(default_factory=list)
    include_external: bool = False
    top_k: Optional[int] = Field(None, ge=1, le=20)


class EmiBody(BaseModel):
    principal: str | float
    annual_rate_pct: str | float
    tenure_months: str | int | float


class SimpleInterestBody(EmiBody):
    pass


class CompoundInterestBody(EmiBody):
    periods_per_year: int = Field(..., description="1, 2, 4, 12 or 365 — required, no default")


class GuardrailCheckBody(BaseModel):
    query: str
    attached_docs: List[str] = Field(default_factory=list)


class EvalRunBody(BaseModel):
    baselines: List[str] = Field(default_factory=lambda: ["fixed_small", "fixed_large", "threshold",
                                                          "tools_rag_rules", "full"])
    dataset: str = "dev"
    repeats: int = Field(3, ge=1, le=5)
    routing_only: bool = Field(False, description="Measure routing decisions only (no model calls). Results are "
                                                  "labelled routing_only and contain no quality or latency metrics.")
    limit: Optional[int] = Field(None, ge=1)
