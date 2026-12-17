
import re
from datetime import datetime, timezone
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


# ---------- Shared schema configuration ----------

class StrictSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---------- Input validation ----------

SECRET_PATTERNS = [
    r"sk-[A-Za-z0-9_-]{20,}",          # OpenAI-style keys
    r"AKIA[0-9A-Z]{16}",               # AWS access keys
    r"(?i)(api[_-]?key|secret|password|token)\s*[:=]\s*\S+",
]

PII_PATTERNS = {
    "email address": r"[\w.+-]+@[\w-]+\.[\w.-]+",
    "phone number": r"(?<!\d)(\+?\d[\d\s().-]{8,}\d)(?!\d)",
}


class IdeaInput(StrictSchema):
    title: str = Field(min_length=3, max_length=100)
    description: str = Field(min_length=50, max_length=3000)
    target_customer: str = Field(min_length=3, max_length=300)
    geography: str = Field(default="Global", max_length=100)

    @field_validator("title", "description", "target_customer", "geography")
    @classmethod
    def normalize_and_screen(cls, v: str) -> str:
        v = re.sub(r"\s+", " ", v).strip()

        for pat in SECRET_PATTERNS:
            if re.search(pat, v):
                raise ValueError(
                    "Input appears to contain credentials. Please remove them."
                )

        for label, pat in PII_PATTERNS.items():
            if re.search(pat, v):
                raise ValueError(
                    f"Input appears to contain a {label}. Please remove personal data."
                )

        return v


# ---------- Shared building blocks ----------

class Source(StrictSchema):
    url: str
    title: str = ""
    retrieved_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )


class Confidence(str, Enum):
    low = "low"
    medium = "medium"
    high = "high"


# ---------- Agent outputs ----------

class MarketReport(StrictSchema):
    tam_usd: float = Field(ge=0)
    sam_usd: float = Field(ge=0)
    som_usd: float = Field(ge=0)
    assumptions: list[str] = Field(min_length=1)
    trends: list[str] = Field(min_length=1)
    sources: list[Source] = Field(default_factory=list)
    confidence: Confidence

    @model_validator(mode="after")
    def funnel_is_consistent(self):
        if not (self.tam_usd >= self.sam_usd >= self.som_usd):
            raise ValueError("Market sizes must satisfy TAM >= SAM >= SOM")
        return self


class Competitor(StrictSchema):
    name: str
    url: str
    pricing: str = "unknown"
    positioning: str
    source: Source | None = None


class CompetitionReport(StrictSchema):
    competitors: list[Competitor]
    gaps: list[str]
    moat: str


class Maturity(str, Enum):
    mature = "mature"
    emerging = "emerging"
    experimental = "experimental"


class TechReport(StrictSchema):
    components: list[str] = Field(min_length=1)
    maturity: Maturity
    mvp_weeks: int = Field(ge=1, le=104)
    risks: list[str] = Field(min_length=1, max_length=5)


class BusinessReport(StrictSchema):
    pricing_options: list[str] = Field(min_length=1)
    ltv: float = Field(ge=0)
    ltv_cac_ratio: float = Field(ge=0)
    payback_months: float = Field(ge=0)
    breakeven_customers: int = Field(ge=0)
    notes: str = ""


# ---------- Final verdict ----------

class Recommendation(str, Enum):
    go = "go"
    pivot = "pivot"
    no_go = "no-go"


class VerdictScores(StrictSchema):
    market: int = Field(ge=1, le=10)
    competition: int = Field(ge=1, le=10)
    technical: int = Field(ge=1, le=10)
    business: int = Field(ge=1, le=10)


class Verdict(StrictSchema):
    scores: VerdictScores
    recommendation: Recommendation
    rationale: str
    assumptions_to_validate: list[str] = Field(min_length=1)
    missing_sections: list[str] = Field(default_factory=list)


# ---------- Run state (used by flow, API and DB) ----------

class RunStatus(str, Enum):
    running = "running"
    awaiting_approval = "awaiting_approval"
    approved = "approved"
    rejected = "rejected"
    failed = "failed"
