"""Pydantic models for structured LLM output + JSON Schema validation against the supplied contract."""
from functools import lru_cache
import json
from typing import Literal

from jsonschema import Draft202012Validator
from pydantic import BaseModel, Field

from .config import PREDICTION_SCHEMA_PATH

ModuleLiteral = Literal["finance", "inventory", "sales", "procurement", "hr_payroll", "other"]
VisibilityLiteral = Literal["direct", "technical_restricted", "manual"]
AudienceLiteral = Literal["client", "functional", "support", "developer"]


class SolvableByAI(BaseModel):
    value: bool
    confidence: float = Field(ge=0.0, le=1.0)
    reason: str = Field(max_length=400)


class Clarity(BaseModel):
    is_clear: bool
    missing_information: list[str] = Field(default_factory=list)
    suggested_rewrite: str | None = None


class Classification(BaseModel):
    module: ModuleLiteral


class SafeSolution(BaseModel):
    summary: str
    steps: list[str] = Field(default_factory=list)
    audience: AudienceLiteral = "client"


class TechnicalSolution(BaseModel):
    root_cause_hypothesis: str
    fix_steps: list[str] = Field(default_factory=list)
    affected_components: list[str] = Field(default_factory=list)


class Citation(BaseModel):
    source_type: Literal["ticket", "module_note"]
    id: str
    relevance: float = Field(ge=0.0, le=1.0, default=0.5)
    quote: str | None = Field(default=None, max_length=500)


class LLMAnalysisPayload(BaseModel):
    """Structured schema requested from Gemini API."""

    solvable_by_ai: SolvableByAI
    clarity: Clarity
    classification: Classification
    requires_technical_team: bool
    solution: SafeSolution | None = None
    technical_solution: TechnicalSolution | None = None
    citations: list[Citation] = Field(default_factory=list)
    similar_ticket_ids: list[str] = Field(default_factory=list)
    model_confidence: float = Field(ge=0.0, le=1.0, default=0.5)


class Telemetry(BaseModel):
    latency_ms: float = Field(ge=0.0)
    input_tokens: int = Field(ge=0)
    output_tokens: int = Field(ge=0)
    cost_usd: float = Field(ge=0.0)
    model: str


class PredictionRecord(BaseModel):
    ticket_id: str
    solvable_by_ai: SolvableByAI
    clarity: Clarity
    classification: Classification
    requires_technical_team: bool
    visibility: VisibilityLiteral
    solution: SafeSolution | None
    technical_solution: TechnicalSolution | None
    citations: list[Citation]
    similar_ticket_ids: list[str] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0)
    telemetry: Telemetry


@lru_cache(maxsize=1)
def _load_prediction_validator() -> Draft202012Validator:
    schema = json.loads(PREDICTION_SCHEMA_PATH.read_text(encoding="utf-8"))
    return Draft202012Validator(schema)


def validate_prediction_dict(prediction: dict) -> list[str]:
    """Validate a prediction dictionary against the original supplied JSON Schema."""
    validator = _load_prediction_validator()
    errors: list[str] = []
    for err in sorted(validator.iter_errors(prediction), key=lambda e: list(e.absolute_path)):
        path = ".".join(str(p) for p in err.absolute_path) or "$"
        errors.append(f"{path}: {err.message}")

    # Additional contract invariants from BUILD.md / schema descriptions
    if prediction.get("visibility") != "manual" and prediction.get("solution") is None:
        errors.append("solution: must be non-null when visibility is not 'manual'")
    clarity = prediction.get("clarity") or {}
    if clarity.get("is_clear") is False and not clarity.get("suggested_rewrite"):
        errors.append("clarity.suggested_rewrite: required (non-null) when is_clear is false")
    if not prediction.get("requires_technical_team") and prediction.get("technical_solution") is not None:
        errors.append("technical_solution: must be null when requires_technical_team is false")
    return errors


def assert_valid_prediction(prediction: dict) -> dict:
    errors = validate_prediction_dict(prediction)
    if errors:
        raise ValueError("Invalid prediction against prediction.schema.json: " + "; ".join(errors))
    return prediction
